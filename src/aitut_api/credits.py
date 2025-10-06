import azure.functions as func
import sys, os, json, logging
from datetime import datetime, timezone

# Add parent directory to path to import db utility
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), ".")))
from db import get_collection

app = func.FunctionApp()

def handle_get_credits(collection, user_id: str):
    """
    Handles GET /credits/{userId} to fetch a user's credit balance.
    """
    try:
        if not user_id:
            return func.HttpResponse(
                json.dumps({"success": False, "error": "User ID is required in the route."}),
                status_code=400,
                mimetype="application/json"
            )

        logging.info(f"Fetching credit record for userId: {user_id}")
        
        # Find the user's credit record
        credit_record = collection.find_one({"userId": user_id}, {"_id": 0})

        if not credit_record:
            # If a user exists but has never had a transaction, they won't have a credit record.
            # In this case, their balance is effectively 0.
            logging.warning(f"No credit record found for userId: {user_id}. Returning default balance of 0.")
            default_response = {
                "userId": user_id,
                "balance": 0.0,
                "creditAccountId": None,
                "message": "User has no credit history."
            }
            return func.HttpResponse(
                json.dumps({"success": True, "data": default_response}),
                status_code=200,
                mimetype="application/json"
            )

        return func.HttpResponse(
            json.dumps({"success": True, "data": credit_record}),
            status_code=200,
            mimetype="application/json"
        )

    except Exception as e:
        logging.error(f"GET credits operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Failed to fetch credit information."}),
            status_code=500,
            mimetype="application/json"
        )

def credits_api(req: func.HttpRequest) -> func.HttpResponse:
    """Main entry point for the Credits API."""
    logging.info('Credits API function processed a request.')

    # Use the USER_DB and the USER_CREDITS collection
    collection = get_collection("USER_DB_NAME", "USER_CREDITS_COLLECTION_NAME")
    if collection is None:
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Database connection failed"}),
            status_code=500,
            mimetype="application/json"
        )
    
    method = req.method.upper()
    user_id = req.route_params.get("userId")

    if method == "GET":
        return handle_get_credits(collection, user_id)
    else:
        return func.HttpResponse(
            json.dumps({"success": False, "error": f"Method {method} not allowed"}),
            status_code=405,
            mimetype="application/json"
        )