import azure.functions as func
import sys, os, json, datetime, logging, uuid, re
from datetime import datetime, timezone

# 1. Add local relative path (for local dev)
local_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "."))
if local_path not in sys.path:
    sys.path.append(local_path)

# 2. Add Azure deployment path (for live Azure)
azure_path = "/home/site/wwwroot"
if azure_path not in sys.path:
    sys.path.append(azure_path)

from db import get_collection

app = func.FunctionApp()

"""
API User management
----
This Azure function API provides comprehensive user management functionality
with MongoDB integration. It supports OAuth authentication (Microsoft and Google)
and handles full CRUD operations for user accounts.
"""
def handle_get_users(collection, user_id=None, email=None): # MODIFIED: Add email parameter
    """Handle GET requests"""
    try:
        # Build the query based on provided parameters
        query = {}
        if user_id:
            query = {"userId": user_id}
        elif email:
            query = {"email": email}
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Neither user_id nor email provided",
                    "message": "Either user id or email must be provided"
                }), 
                status_code=500, 
                mimetype="application/json"
            )
        
        user = collection.find_one(query)
        if not user:
            error_key = "ID" if user_id else "email"
            error_val = user_id if user_id else email
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "User not found",
                    "message": f"User with {error_key} {error_val} not found"
                }),
                status_code=404,
                mimetype="application/json"
            )
        
        # Pop internal ID and robustly format dates
        user.pop('_id', None)
        if 'joinDate' in user and isinstance(user['joinDate'], datetime):
            user['joinDate'] = user['joinDate'].isoformat()
        if 'profile' in user and 'lastActive' in user['profile'] and isinstance(user['profile']['lastActive'], datetime):
            user['profile']['lastActive'] = user['profile']['lastActive'].isoformat()

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "data": user
            }),
            status_code=200,
            mimetype="application/json"
        )
        
    except Exception as e:
        logging.error(f"GET operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database operation failed",
                "message": "An unexpected error occurred. Please try again later."
            }), 
            status_code=500, 
            mimetype="application/json"
        )

def handle_put_user(collection, user_id, req_body):
    """Handle PUT requests - update user"""
    try:
        if not user_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Missing user ID",
                    "message": "User ID is required for update operation"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        # Check if user exists
        existing_user = collection.find_one({"userId": user_id})
        if not existing_user:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "User not found",
                    "message": f"User with ID {user_id} not found"
                }),
                status_code=404,
                mimetype="application/json"
            )
        
        # Prepare update data (only include fields that are provided)
        update_data = {}
        
        if "email" in req_body:
            if "@" not in req_body["email"] or "." not in req_body["email"]:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Invalid email format",
                        "message": "Please provide a valid email address"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )
            
            # addtnl check: if another user has the same email
            email_check = collection.find_one({
                "email": req_body["email"],
                "userId": {"$ne": user_id}
            })
            if email_check:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Email already exists",
                        "message": "A user with this email already exists"
                    }),
                    status_code=409,
                    mimetype="application/json"
                )
            update_data["email"] = req_body["email"]
        
        if "preferredLanguage" in req_body:
            update_data["preferredLanguage"] = req_body["preferredLanguage"]
        
        if "name" in req_body:
            # validate name field
            name = req_body["name"]
            if not name or not name.strip():
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Invalid name",
                        "message": "Name cannot be empty"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )
            
            # check for min length
            name = name.strip()
            if len(name) < 2:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Invalid name",
                        "message": "Name must be at least 2 characters long"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )
            
            # Check if name contains only valid characters for names
            # Allow letters, spaces, hyphens, apostrophes, and periods
            if not re.match(r"^[a-zA-ZÀ-ÿ\s\-'.]+$", name):
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Invalid name",
                        "message": "Name can only contain letters, spaces, hyphens, apostrophes, and periods"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )
                        
            update_data["profile.name"] = req_body["name"]
        
        if "microsoftUserId" in req_body:
            update_data["microsoftUserId"] = req_body["microsoftUserId"]
        
        if "googleUserId" in req_body:
            update_data["googleUserId"] = req_body["googleUserId"]
        
        if "authProvider" in req_body:
            update_data["authProvider"] = req_body["authProvider"]
        
        if "profilePictureUrl" in req_body:
            update_data["profilePictureUrl"] = req_body["profilePictureUrl"]
        
        if "lastLogin" in req_body:
            update_data["lastLogin"] = req_body["lastLogin"]
        
        # Always update lastActive
        update_data["profile.lastActive"] = datetime.now(timezone.utc)
        
        if not update_data:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "No valid fields to update",
                    "message": "Please provide at least one valid field to update"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        # Update user
        result = collection.update_one(
            {"userId": user_id},
            {"$set": update_data}
        )
        
        if result.modified_count > 0:
            # Get updated user
            updated_user = collection.find_one({"userId": user_id})
            updated_user.pop('_id', None)
            if 'joinDate' in updated_user and isinstance(updated_user['joinDate'], datetime):
                updated_user['joinDate'] = updated_user['joinDate'].isoformat()
            if 'profile' in updated_user and 'lastActive' in updated_user['profile'] and isinstance(updated_user['profile']['lastActive'], datetime):
                updated_user['profile']['lastActive'] = updated_user['profile']['lastActive'].isoformat()
            
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "message": "User updated successfully",
                    "data": updated_user
                }),
                status_code=200,
                mimetype="application/json"
            )
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "message": "No changes made - data was already up to date"
                }),
                status_code=200,
                mimetype="application/json"
            )
            
    except Exception as e:
        logging.error(f"PUT operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database operation failed",
                "message": "An unexpected error occurred. Please try again later."
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_delete_user(collection, user_id):
    """Handle DELETE requests - delete user"""
    try:
        if not user_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Missing user ID",
                    "message": "User ID is required for delete operation"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        # Check if user exists
        existing_user = collection.find_one({"userId": user_id})
        if not existing_user:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "User not found",
                    "message": f"User with ID {user_id} not found"
                }),
                status_code=404,
                mimetype="application/json"
            )
        
        # Delete user
        result = collection.delete_one({"userId": user_id})
        
        if result.deleted_count > 0:
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "message": f"User {user_id} deleted successfully"
                }),
                status_code=200,
                mimetype="application/json"
            )
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Delete operation failed",
                    "message": "User could not be deleted"
                }),
                status_code=500,
                mimetype="application/json"
            )
            
    except Exception as e:
        logging.error(f"DELETE operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database operation failed",
                "message": "An unexpected error occurred. Please try again later."
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_post_user(collection, req_body):
    """Handle POST requests - create user (moved from main function)"""
    # required fields
    email = req_body.get("email")
    language = req_body.get("preferredLanguage")
    name = req_body.get("name")

    # check for missing required fields
    if not (email and language and name):
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Missing required fields",
                "message": "Missing required fields: email, preferredLanguage, name"
            }),
            status_code=400,
            mimetype="application/json"
        )

    # Email validation
    if "@" not in email or "." not in email:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Invalid email format",
                "message": "Please provide a valid email address"
            }),
            status_code=400,
            mimetype="application/json"
        )
    # OAuth fields
    microsoft_user_id = req_body.get("microsoftUserId")
    google_user_id = req_body.get("googleUserId")
    auth_provider = req_body.get("authProvider")
    profile_picture_url = req_body.get("profilePictureUrl")
    last_login = req_body.get("lastLogin")
    
    try:
        # Generate UUID for new user
        new_user_id = str(uuid.uuid4())

        # Check if user already exists by email
        existing_user = collection.find_one({"email": email})
        if existing_user:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "User already exists",
                    "message": "A user with this email already exists"
                }), 
                status_code=409,
                mimetype="application/json"
            )

        # user model with OAuth fields
        user_doc = {
            "userId": new_user_id,    # changed all value instance of email to uuid variable
            "email": email,
            "joinDate": datetime.now(timezone.utc),
            "preferredLanguage": language,
            "role": ["student", "mentor"],
            "profile": {
                "name": name,
                "lastActive": datetime.now(timezone.utc)
            },

            # only include if provided
            "microsoftUserId": microsoft_user_id,  # Microsoft OAuth user ID
            "googleUserId": google_user_id,     # Google OAuth user ID  
            "authProvider": auth_provider,     # "microsoft" | "google" | "both"
            "profilePictureUrl": profile_picture_url, # Profile picture from OAuth provider
            "lastLogin": last_login       # Track user activity
        }

        # insert user
        collection.insert_one(user_doc)
        
        return func.HttpResponse(
            json.dumps({
                "success": True,
                "message": "User created successfully",
                "userId": new_user_id,
                "email": email,
                "name": name,
                "preferredLanguage": language,
                "role": ["student", "mentor"],
                "joinDate": user_doc["joinDate"].isoformat()
            }), 
            status_code=201, 
            mimetype="application/json"
        )
    
    except Exception as e:
        logging.error(f"Database operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database operation failed",
                "message": "An unexpected error occurred. Please try again later."
            }), 
            status_code=500, 
            mimetype="application/json"
        )
    
        
def users_api(req: func.HttpRequest) -> func.HttpResponse:
    """
    Handles user-related API requests (GET, POST, PUT, DELETE).

    Routes incoming HTTP requests to the appropriate handler function 
    based on the HTTP method and optional user ID parameter.
    """
    logging.info('Python HTTP trigger function processed a request.')

    # Get database connection
    collection = get_collection("USER_DB_NAME", "USER_COLLECTION_NAME")
    if collection is None:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database connection failed",
                "message": "Unable to connect to user collection."
            }),
            status_code=500,
            mimetype="application/json"
        )

    method = req.method.upper()
    user_id = req.route_params.get('id')
    email_from_query = req.params.get('email') # MODIFIED: Get email param

    # Route to appropriate handler based on HTTP method
    if method == "GET":
        return handle_get_users(collection, user_id, email_from_query) # MODIFIED: Pass email param
    elif method == "POST":
        # Get request body for POST
        try:
            req_body = req.get_json()
            if not req_body:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Empty request body",
                        "message": "Request body cannot be empty"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )
            
        except ValueError:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Invalid JSON",
                    "message": "Request body must be valid JSON"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        return handle_post_user(collection, req_body)
    elif method == "PUT":
        # Get request body for PUT
        try:
            req_body = req.get_json()
            if not req_body:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Empty request body",
                        "message": "Request body cannot be empty for update operation"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )
            
        except ValueError:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Invalid JSON",
                    "message": "Request body must be valid JSON"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        return handle_put_user(collection, user_id, req_body)
    elif method == "DELETE":
        return handle_delete_user(collection, user_id)
    else:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Method not allowed",
                "message": f"HTTP method {method} is not supported"
            }),
            status_code=405,
            mimetype="application/json"
        )