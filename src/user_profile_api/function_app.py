import azure.functions as func
import os, json, datetime, logging
from pymongo import MongoClient
from datetime import datetime, timezone

app = func.FunctionApp()

# initialize MongoDB client - reuse accross function calls
def get_database():
    try:
        logging.info("Starting get_database function") #remove

        connection_string = os.getenv("MONGODB_URI")
        database_name = os.getenv("DATABASE_NAME") #remove
        
        if not connection_string:
            logging.error("MONGODB_URI environment variable not set")
            return None
        
        #remove
        if not database_name:
            logging.error("DATABASE_NAME environment variable not set")
            return None

        logging.info("Creating MongoDB client...") #remove
        client = MongoClient(connection_string)

        logging.info("Getting database...") #remove
        db = client[os.getenv("DATABASE_NAME")]

        logging.info("Database connection successful")  #remove
        return db
    except Exception as e:
        logging.error(f"Database connection failed: {str(e)}")
        logging.error(f"Exception type: {type(e).__name__}")  #remove
        return None
    
@app.function_name(name="create_user")
@app.route(route="users", methods=["POST"], auth_level=func.AuthLevel.ANONYMOUS)

def create_user(req: func.HttpRequest) -> func.HttpResponse:
    logging.info('Python HTTP trigger function processed a request.')

    # Get database connection
    db = get_database()
    if db is None:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database connection failed",
                "message": "Unable to connect to database."
            }),
            status_code=500,
            mimetype="application/json"
        )
    
    collection = db[os.getenv("COLLECTION_NAME")]

    # get user data from request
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
                "message": "Request body must be valid"
            }),
            status_code=400,
            mimetype="application/json"
        )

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
        # Check if user already exists
        existing_user = collection.find_one({"userId": email})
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
            "userId": email,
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
                "message": "User created successfully",
                "userId": email,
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
                "message": "An expected error occured. Please try again later."
            }), 
            status_code=500, 
            mimetype="application/json"
        )