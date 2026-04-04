# aitut_api/auth.py

import azure.functions as func
import sys, os, json, logging, secrets, uuid
from datetime import datetime, timezone, timedelta
from enum import Enum
import requests as http_requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), ".")))
from db import get_collection

TOKEN_PREFIX = "ethikey_"
TOKEN_EXPIRY_DAYS = 7

# ----------------------------------------------------------------
# ENUMS & CONSTANTS
# ----------------------------------------------------------------

class TokenScope(str, Enum):
    """Defines the permissions/tiers available for API tokens."""
    AIDA_BASIC = "aida:basic"      # Free models only
    AIDA_PREMIUM = "aida:premium"  # Paid models (Claude, GPT-4, etc.)

# ----------------------------------------------------------------
# INTERNAL HELPERS
# ----------------------------------------------------------------

def generate_api_token() -> str:
    """Generates a cryptographically secure, unpredictable API token string."""
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def verify_google_token(id_token: str) -> dict | None:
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
        expected_client_id = os.getenv("GOOGLE_CLIENT_ID")
        
        if expected_client_id and data.get("aud") != expected_client_id:
            logging.warning(f"Token audience mismatch. Expected {expected_client_id}, got {data.get('aud')}")
            return None

        exp = int(data.get("exp", 0))
        if exp < datetime.now(timezone.utc).timestamp():
            logging.warning("Google token has expired.")
            return None

        return data
    except Exception as e:
        logging.error(f"Error during Google token verification: {e}")
        return None


def get_or_create_user(users_collection, google_data: dict) -> dict:
    google_user_id = google_data.get("sub")
    email = google_data.get("email", "")
    name = google_data.get("name", "")
    picture = google_data.get("picture", "")
    now = datetime.now(timezone.utc)

    user = users_collection.find_one({"googleUserId": google_user_id}, {"_id": 0})
    if not user and email:
        user = users_collection.find_one({"email": email}, {"_id": 0})

    if user:
        users_collection.update_one(
            {"userId": user["userId"]},
            {"$set": {"googleUserId": google_user_id, "profilePictureUrl": picture, "lastLogin": now.isoformat()}}
        )
        return user

    new_user_id = str(uuid.uuid4())
    new_user = {
        "userId": new_user_id,
        "email": email,
        "joinDate": now.isoformat(),
        "preferredLanguage": "en",
        "role": ["student"],
        "profile": {"name": name, "lastActive": now.isoformat()},
        "googleUserId": google_user_id,
        "authProvider": "google",
        "profilePictureUrl": picture,
        "lastLogin": now.isoformat()
    }
    users_collection.insert_one(new_user)
    new_user.pop("_id", None)
    return new_user


def get_initial_token_scopes(credits_collection, user_id: str) -> list:
    """
    Evaluates user account to return a list of allowed scopes.
    Defaults to AIDA_PREMIUM for new users.
    """
    scopes = []
    # try:
    #     credit_record = credits_collection.find_one({"userId": user_id}, {"balance": 1, "_id": 0})
        
    #     # If no credit record exists, assume new user -> Premium
    #     if not credit_record or credit_record.get("balance", 0.0) > 0:
    #         scopes.append(TokenScope.AIDA_PREMIUM.value)
    #     else:
    #         scopes.append(TokenScope.AIDA_BASIC.value)
            
    # except Exception as e:
    #     logging.warning(f"Could not read credits for {user_id}: {e}. Defaulting to premium.")
    #     scopes.append(TokenScope.AIDA_PREMIUM.value)
        
    return scopes


def create_api_token(tokens_collection, user_id: str, scopes: list) -> dict:
    token_string = generate_api_token()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=TOKEN_EXPIRY_DAYS)

    token_doc = {
        "tokenId": token_string,
        "userId": user_id,
        "scopes": scopes,
        "isActive": True,
        "createdAt": now.isoformat(),
        "expiresAt": expires_at.isoformat(),
        "lastUsedAt": now.isoformat()
    }

    tokens_collection.insert_one(token_doc)
    token_doc.pop("_id", None)
    return token_doc


def validate_request_token(req: func.HttpRequest, tokens_collection) -> dict | None:
    try:
        auth_header = req.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "): return None
        token_string = auth_header[len("Bearer "):]

        if not token_string.startswith(TOKEN_PREFIX): return None

        token_doc = tokens_collection.find_one({"tokenId": token_string}, {"_id": 0})
        if not token_doc or not token_doc.get("isActive", False): return None

        expires_at_str = token_doc.get("expiresAt", "")
        if expires_at_str:
            expires_at = datetime.fromisoformat(expires_at_str.replace("Z", "+00:00"))
            if datetime.now(timezone.utc) > expires_at:
                tokens_collection.update_one({"tokenId": token_string}, {"$set": {"isActive": False}})
                return None
        return token_doc
    except Exception as e:
        logging.error(f"Token validation error: {e}")
        return None


# ----------------------------------------------------------------
# REQUEST HANDLERS
# ----------------------------------------------------------------

def handle_google_login(req, users_collection, tokens_collection, credits_collection):
    try:
        body = req.get_json()
        id_token = body.get("idToken")
        if not id_token:
            return func.HttpResponse(json.dumps({"success": False, "error": "Missing idToken"}), status_code=400)

        google_data = verify_google_token(id_token)
        if not google_data:
            return func.HttpResponse(json.dumps({"success": False, "error": "Invalid token"}), status_code=401)

        user = get_or_create_user(users_collection, google_data)
        user_id = user["userId"]
        scopes = get_initial_token_scopes(credits_collection, user_id)
        token_doc = create_api_token(tokens_collection, user_id, scopes)

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "token": token_doc["tokenId"],
                "expiresAt": token_doc["expiresAt"],
                "scopes": scopes,
                "user": {"userId": user_id, "email": user.get("email"), "name": user.get("profile", {}).get("name")}
            }),
            status_code=200, mimetype="application/json"
        )
    except Exception as e:
        logging.error(f"Login failed: {e}")
        return func.HttpResponse(json.dumps({"success": False, "error": "Auth failed"}), status_code=500)


def handle_logout(req, tokens_collection):
    try:
        auth_header = req.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "): return func.HttpResponse("Unauthorized", status_code=401)
        token_string = auth_header[len("Bearer "):]

        result = tokens_collection.update_one(
            {"tokenId": token_string, "isActive": True},
            {"$set": {"isActive": False, "deactivatedAt": datetime.now(timezone.utc).isoformat()}}
        )

        if result.matched_count == 0:
            return func.HttpResponse("Token not found", status_code=404)

        return func.HttpResponse(json.dumps({"success": True}), status_code=200)
    except Exception as e:
        return func.HttpResponse(json.dumps({"success": False, "error": str(e)}), status_code=500)


def auth_api(req: func.HttpRequest) -> func.HttpResponse:
    users_collection = get_collection("USER_DB_NAME", "USER_COLLECTION_NAME")
    tokens_collection = get_collection("USER_DB_NAME", "API_TOKENS_COLLECTION_NAME")
    credits_collection = get_collection("USER_DB_NAME", "USER_CREDITS_COLLECTION_NAME")

    if any(c is None for c in [users_collection, tokens_collection, credits_collection]):
        return func.HttpResponse("DB Error", status_code=500)

    action = req.route_params.get("action", "")
    if req.method.upper() == "POST" and action == "google":
        return handle_google_login(req, users_collection, tokens_collection, credits_collection)
    elif req.method.upper() == "POST" and action == "logout":
        return handle_logout(req, tokens_collection)

    return func.HttpResponse("Not Found", status_code=404)