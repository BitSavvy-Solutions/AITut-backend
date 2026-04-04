# aitut_api/auth.py

import azure.functions as func
import sys, os, json, logging, secrets, uuid
from datetime import datetime, timezone, timedelta
import requests as http_requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), ".")))
from db import get_collection

TOKEN_PREFIX = "ethiverse_sk_"
TOKEN_EXPIRY_DAYS = 7


# ----------------------------------------------------------------
# INTERNAL HELPERS
# ----------------------------------------------------------------

def generate_api_token() -> str:
    """Generates a cryptographically secure, unpredictable API token string."""
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def verify_google_token(id_token: str) -> dict | None:
    """
    Sends the raw Google ID token to Google's tokeninfo endpoint for verification.
    This is the secure approach because the signature check happens on Google's
    servers, not in our code. We also check the audience claim to make sure
    the token was intended for our app specifically.

    Returns the decoded token payload dict, or None if verification fails.
    """
    try:
        response = http_requests.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": id_token},
            timeout=5
        )

        if response.status_code != 200:
            logging.warning(f"Google tokeninfo returned {response.status_code}: {response.text}")
            return None

        data = response.json()

        # Verify the token was issued FOR our specific Google Client ID.
        # Without this check, a token from a completely different Google app
        # could be used to log into ours.
        expected_client_id = os.getenv("GOOGLE_CLIENT_ID")
        if expected_client_id and data.get("aud") != expected_client_id:
            logging.warning(f"Token audience mismatch. Expected {expected_client_id}, got {data.get('aud')}")
            return None

        # Double-check expiry (Google already does this, but it doesn't hurt)
        exp = int(data.get("exp", 0))
        if exp < datetime.now(timezone.utc).timestamp():
            logging.warning("Google token has expired.")
            return None

        return data

    except http_requests.Timeout:
        logging.error("Google tokeninfo request timed out after 5 seconds.")
        return None
    except Exception as e:
        logging.error(f"Unexpected error during Google token verification: {e}")
        return None


def get_or_create_user(users_collection, google_data: dict) -> dict:
    """
    Looks up the user by their Google subject ID (the stable unique identifier
    Google assigns to every Google account). If not found, tries email as a
    fallback for users who previously signed up via a different method.
    If still not found, creates a brand new user document.

    Returns the user document as a plain dict (no MongoDB _id).
    """
    google_user_id = google_data.get("sub")
    email = google_data.get("email", "")
    name = google_data.get("name", "")
    picture = google_data.get("picture", "")
    now = datetime.now(timezone.utc)

    # Primary lookup by stable Google user ID
    user = users_collection.find_one({"googleUserId": google_user_id}, {"_id": 0})

    # Secondary lookup by email (handles existing accounts from other auth methods)
    if not user and email:
        user = users_collection.find_one({"email": email}, {"_id": 0})

    if user:
        # Refresh login-related fields on every sign-in
        users_collection.update_one(
            {"userId": user["userId"]},
            {
                "$set": {
                    "googleUserId": google_user_id,
                    "profilePictureUrl": picture,
                    "lastLogin": now.isoformat(),
                    "profile.lastActive": now
                }
            }
        )
        return user

    # No existing user found, create one
    new_user_id = str(uuid.uuid4())
    new_user = {
        "userId": new_user_id,
        "email": email,
        "joinDate": now.isoformat(),
        "preferredLanguage": "en",
        "role": ["student"],
        "profile": {
            "name": name,
            "lastActive": now.isoformat()
        },
        "googleUserId": google_user_id,
        "authProvider": "google",
        "profilePictureUrl": picture,
        "lastLogin": now.isoformat(),
        "microsoftUserId": None
    }
    users_collection.insert_one(new_user)
    new_user.pop("_id", None)

    logging.info(f"New user created: {new_user_id} ({email})")
    return new_user


def get_initial_token_status(credits_collection, user_id: str) -> str:
    """
    Reads the user's credit balance exactly once at login time to set the
    initial token status. After this, the status field is updated
    asynchronously by the queue worker after each AI call.

    This is the only synchronous credit read in the entire authentication flow.
    """
    try:
        credit_record = credits_collection.find_one(
            {"userId": user_id},
            {"balance": 1, "_id": 0}
        )
        if not credit_record:
            return "free"
        return "full" if credit_record.get("balance", 0.0) > 0 else "free"
    except Exception as e:
        logging.warning(f"Could not read credits for {user_id}: {e}. Defaulting to 'free'.")
        return "free"


def create_api_token(tokens_collection, user_id: str, status: str) -> dict:
    """
    Generates a new API token document and writes it to the api_tokens collection.
    Each call produces a new unique token, allowing a user to have multiple
    active sessions across different websites simultaneously (each site stores
    its own token in its own localStorage scope).

    The status field encodes the user's permission tier so every future request
    only needs one point read on this document instead of two reads
    (token + user credits).
    """
    token_string = generate_api_token()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=TOKEN_EXPIRY_DAYS)

    token_doc = {
        "tokenId": token_string,
        "userId": user_id,
        "status": status,       # "full" | "free" | "blocked"
        "isActive": True,
        "createdAt": now.isoformat(),
        "expiresAt": expires_at.isoformat(),
        "lastUsedAt": now.isoformat()
    }

    tokens_collection.insert_one(token_doc)
    token_doc.pop("_id", None)
    return token_doc


def validate_request_token(req: func.HttpRequest, tokens_collection) -> dict | None:
    """
    Reads the Authorization header from any incoming request, finds the token
    in the database, and returns the full token document if valid.

    This function is designed to be imported and called by other Azure Functions
    (like the AI chat endpoint) to authenticate requests before processing them.

    Usage in another function:
        from auth import validate_request_token
        tokens_collection = get_collection("USER_DB_NAME", "API_TOKENS_COLLECTION_NAME")
        token_doc = validate_request_token(req, tokens_collection)
        if not token_doc:
            return func.HttpResponse("Unauthorized", status_code=401)
        user_id = token_doc["userId"]
        status = token_doc["status"]  # "full" | "free" | "blocked"

    Returns:
        The token document dict if the token is valid, active, and not expired.
        None in all failure cases (missing header, bad format, not found, expired).
    """
    try:
        auth_header = req.headers.get("Authorization", "")

        if not auth_header.startswith("Bearer "):
            return None

        token_string = auth_header[len("Bearer "):]

        if not token_string.startswith(TOKEN_PREFIX):
            return None

        token_doc = tokens_collection.find_one(
            {"tokenId": token_string},
            {"_id": 0}
        )

        if not token_doc:
            return None

        if not token_doc.get("isActive", False):
            return None

        # Check expiry
        expires_at_str = token_doc.get("expiresAt", "")
        if expires_at_str:
            expires_at = datetime.fromisoformat(expires_at_str.replace("Z", "+00:00"))
            if datetime.now(timezone.utc) > expires_at:
                # Clean up the expired token so it doesn't sit in the collection forever
                tokens_collection.update_one(
                    {"tokenId": token_string},
                    {"$set": {"isActive": False}}
                )
                logging.info(f"Expired token deactivated: {token_string[:20]}...")
                return None

        return token_doc

    except Exception as e:
        logging.error(f"Token validation error: {e}")
        return None


# ----------------------------------------------------------------
# REQUEST HANDLERS
# ----------------------------------------------------------------

def handle_google_login(req, users_collection, tokens_collection, credits_collection):
    """
    POST /auth/google

    Accepts the raw Google ID token from the frontend (the value from the
    Google Sign-In button's credential response). Verifies it, finds or
    creates the user, checks their credit balance, and returns a fresh
    API token with an expiry timestamp.

    Frontend should save the returned token and expiresAt to localStorage.
    """
    try:
        body = req.get_json()
        id_token = body.get("idToken")

        if not id_token:
            return func.HttpResponse(
                json.dumps({"success": False, "error": "Missing idToken in request body."}),
                status_code=400,
                mimetype="application/json"
            )

        # Step 1: Verify the token with Google's servers
        google_data = verify_google_token(id_token)
        if not google_data:
            return func.HttpResponse(
                json.dumps({"success": False, "error": "Invalid or expired Google token."}),
                status_code=401,
                mimetype="application/json"
            )

        # Step 2: Find or create the user in our database
        user = get_or_create_user(users_collection, google_data)
        user_id = user["userId"]

        # Step 3: Read credit status once to set the token's initial status field
        status = get_initial_token_status(credits_collection, user_id)

        # Step 4: Create and store the new API token
        token_doc = create_api_token(tokens_collection, user_id, status)

        logging.info(f"Login successful for user {user_id}. Token status: '{status}'.")

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "token": token_doc["tokenId"],
                "expiresAt": token_doc["expiresAt"],
                "status": status,
                "user": {
                    "userId": user_id,
                    "email": user.get("email"),
                    "name": user.get("profile", {}).get("name"),
                    "profilePictureUrl": user.get("profilePictureUrl")
                }
            }),
            status_code=200,
            mimetype="application/json"
        )

    except ValueError:
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Request body must be valid JSON."}),
            status_code=400,
            mimetype="application/json"
        )
    except Exception as e:
        logging.error(f"Google login handler failed: {e}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Authentication failed. Please try again."}),
            status_code=500,
            mimetype="application/json"
        )


def handle_logout(req, tokens_collection):
    """
    POST /auth/logout

    Deactivates the specific token sent in the Authorization header.
    Only that one token is deactivated. Other active tokens the user may
    have on other websites remain untouched.
    """
    try:
        auth_header = req.headers.get("Authorization", "")

        if not auth_header.startswith("Bearer "):
            return func.HttpResponse(
                json.dumps({"success": False, "error": "Missing or malformed Authorization header. Expected: Bearer <token>"}),
                status_code=401,
                mimetype="application/json"
            )

        token_string = auth_header[len("Bearer "):]

        if not token_string.startswith(TOKEN_PREFIX):
            return func.HttpResponse(
                json.dumps({"success": False, "error": "Invalid token format."}),
                status_code=401,
                mimetype="application/json"
            )

        result = tokens_collection.update_one(
            {"tokenId": token_string, "isActive": True},
            {
                "$set": {
                    "isActive": False,
                    "deactivatedAt": datetime.now(timezone.utc).isoformat()
                }
            }
        )

        if result.matched_count == 0:
            return func.HttpResponse(
                json.dumps({"success": False, "error": "Token not found or already logged out."}),
                status_code=404,
                mimetype="application/json"
            )

        logging.info(f"Token deactivated on logout: {token_string[:20]}...")

        return func.HttpResponse(
            json.dumps({"success": True, "message": "Logged out successfully."}),
            status_code=200,
            mimetype="application/json"
        )

    except Exception as e:
        logging.error(f"Logout handler failed: {e}")
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Logout failed. Please try again."}),
            status_code=500,
            mimetype="application/json"
        )


# ----------------------------------------------------------------
# MASTER ENTRYPOINT
# ----------------------------------------------------------------

def auth_api(req: func.HttpRequest) -> func.HttpResponse:
    """
    Routes auth requests:
        POST /auth/google   -> handle_google_login
        POST /auth/logout   -> handle_logout
    """
    logging.info("Auth API function processed a request.")

    users_collection = get_collection("USER_DB_NAME", "USER_COLLECTION_NAME")
    tokens_collection = get_collection("USER_DB_NAME", "API_TOKENS_COLLECTION_NAME")
    credits_collection = get_collection("USER_DB_NAME", "USER_CREDITS_COLLECTION_NAME")

    if any(c is None for c in [users_collection, tokens_collection, credits_collection]):
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Database connection failed."}),
            status_code=500,
            mimetype="application/json"
        )

    method = req.method.upper()
    action = req.route_params.get("action", "")

    if method == "POST" and action == "google":
        return handle_google_login(req, users_collection, tokens_collection, credits_collection)

    elif method == "POST" and action == "logout":
        return handle_logout(req, tokens_collection)

    else:
        return func.HttpResponse(
            json.dumps({"success": False, "error": f"Route {method} /auth/{action} is not supported."}),
            status_code=404,
            mimetype="application/json"
        )