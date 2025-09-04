import azure.functions as func
import sys, os, json, logging, uuid
from datetime import datetime, timezone

# Add parent directory to path to import db
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from db import get_collection

app = func.FunctionApp()

def handle_get_karmalog(collection, req):
    """Handles GET requests for karmalog entries with flexible querying."""
    try:
        # Build query from params
        query = {}
        karmalog_id = req.route_params.get("id")
        
        if karmalog_id:
            query["karmalogId"] = karmalog_id
        else:
            # Flexible filtering via query parameters
            user_id = req.params.get("userId")
            target_id = req.params.get("targetId")
            target_type = req.params.get("targetType")
            
            if user_id:
                query["userId"] = user_id
            if target_id:
                query["targetId"] = target_id
            if target_type:
                query["targetType"] = target_type

        logs = list(collection.find(query, {"_id": 0}))

        if karmalog_id and not logs:
            return func.HttpResponse(
                json.dumps({"success": False, "error": f"Karmalog with ID '{karmalog_id}' not found"}),
                status_code=404, mimetype="application/json"
            )

        # Return single object if ID was specified, otherwise return list
        response_data = logs[0] if karmalog_id and logs else logs
        
        return func.HttpResponse(
            json.dumps({"success": True, "data": response_data, "count": len(response_data) if isinstance(response_data, list) else None}),
            status_code=200, mimetype="application/json"
        )
    except Exception as e:
        logging.error(f"GET karmalog operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Failed to fetch karmalog entries"}),
            status_code=500, mimetype="application/json"
        )

def handle_post_karmalog(collection, req):
    """Handles POST requests to create a new karmalog entry."""
    try:
        data = req.get_json()
        
        required_fields = ["userId", "targetId", "targetType", "timeSpentMinutes"]
        missing_fields = [field for field in required_fields if field not in data]
        if missing_fields:
            return func.HttpResponse(
                json.dumps({"success": False, "error": f"Missing required fields: {', '.join(missing_fields)}"}),
                status_code=400, mimetype="application/json"
            )
            
        # Type validation for timeSpentMinutes
        if not isinstance(data["timeSpentMinutes"], int) or data["timeSpentMinutes"] <= 0:
             return func.HttpResponse(
                json.dumps({"success": False, "error": "Invalid timeSpentMinutes. Must be a positive integer."}),
                status_code=400, mimetype="application/json"
            )

        # Construct the new document
        new_log = {
            "karmalogId": str(uuid.uuid4()),
            "userId": data["userId"],
            "targetId": data["targetId"],
            "targetType": data["targetType"],
            "timeSpentMinutes": data["timeSpentMinutes"],
            "comment": data.get("comment", ""), # Optional comment
            "entryDate": datetime.now(timezone.utc).isoformat()
        }

        collection.insert_one(new_log)
        new_log.pop("_id", None) # Remove MongoDB's internal ID before returning

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "message": "Karmalog entry created successfully.",
                "data": new_log
            }),
            status_code=201, mimetype="application/json"
        )
    except ValueError:
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Invalid JSON in request body."}),
            status_code=400, mimetype="application/json"
        )
    except Exception as e:
        logging.error(f"POST karmalog operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Failed to create karmalog entry."}),
            status_code=500, mimetype="application/json"
        )

def karmalog_api(req: func.HttpRequest) -> func.HttpResponse:
    """Main entry point for the Karmalog API."""
    logging.info('Karmalog API function processed a request.')

    # Using the USER DB for karmalogs, as it's user-centric data.
    collection = get_collection("USER_DB_NAME", "KARMALOG_COLLECTION_NAME")
    if collection is None:
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Database connection failed"}),
            status_code=500, mimetype="application/json"
        )
        
    method = req.method.upper()

    if method == "GET":
        return handle_get_karmalog(collection, req)
    elif method == "POST":
        return handle_post_karmalog(collection, req)
    else:
        return func.HttpResponse(
            json.dumps({"success": False, "error": f"Method {method} not allowed"}),
            status_code=405, mimetype="application/json"
        )