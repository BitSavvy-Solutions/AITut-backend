import azure.functions as func
import sys, os, json, logging, uuid, hashlib
from datetime import datetime, timezone

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from db import get_collection

app = func.FunctionApp()

def handle_get_progress(collection, req):
    """Handle GET requests for progress data with flexible query parameters"""
    try:
        # Get query parameters
        progress_id = req.params.get("progressId")
        user_id = req.params.get("userId")
        course_id = req.params.get("courseId")
        material_id = req.params.get("materialId")
        
        # Build query based on provided parameters
        query = {}
        
        # Priority 1: Get by progressId
        if progress_id:
            query["progressId"] = progress_id
            progress_item = collection.find_one(query, {"_id": 0})
            
            if not progress_item:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Progress record not found",
                        "message": f"Progress with ID {progress_id} not found"
                    }),
                    status_code=404,
                    mimetype="application/json"
                )
                
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "data": progress_item
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        # Priority 2: Get by userId + materialId (specific progress record)
        elif user_id and material_id:
            query["userId"] = user_id
            query["materialId"] = material_id
            progress_item = collection.find_one(query, {"_id": 0})
            
            if not progress_item:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Progress record not found",
                        "message": f"Progress record for user {user_id} and material {material_id} not found"
                    }),
                    status_code=404,
                    mimetype="application/json"
                )
                
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "data": progress_item
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        # Priority 3: Get all progress records for userId + courseId
        elif user_id and course_id:
            query["userId"] = user_id
            query["courseId"] = course_id
            progress_items = list(collection.find(query, {"_id": 0}))
            
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "data": progress_items,
                    "count": len(progress_items)
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        # Invalid query parameters
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Invalid query parameters",
                    "message": "Provide one of: progressId, (userId + materialId), or (userId + courseId)"
                }),
                status_code=400,
                mimetype="application/json"
            )
         
    except Exception as e:
        logging.error(f"GET operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Failed to fetch progress data",
                "message": str(e)
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_post_progress(collection, req):
    """Handle POST requests to create new progress records"""
    try:
        data = req.get_json()
        
        # Validate required fields as per requirements
        required_fields = ["userId", "courseId", "materialId", "commitSha", "materialHash"]
        missing_fields = [field for field in required_fields if field not in data]
        
        if missing_fields:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Missing required fields",
                    "message": f"Missing required fields: {', '.join(missing_fields)}"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        # Check if progress record already exists for this user + material
        existing = collection.find_one({
            "userId": data["userId"],
            "materialId": data["materialId"]
        })
        
        if existing:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Progress record already exists",
                    "message": f"Progress record for user {data['userId']} and material {data['materialId']} already exists"
                }),
                status_code=409,
                mimetype="application/json"
            )
            
        # Generate unique progress ID
        data["progressId"] = str(uuid.uuid4())
        
        # Set initial status and progress
        data["status"] = "in_progress"
        data["percentComplete"] = 0
        
        # Initialize timeSpentSeconds if not provided
        if "timeSpentSeconds" not in data:
            data["timeSpentSeconds"] = 0
        
        # Set timestamps
        current_time = datetime.now(timezone.utc).isoformat()
        data["startedAt"] = current_time
        data["lastAccessedAt"] = current_time
        
        # completedAt should not be set initially
        # It will be set when status becomes 'completed'
        
        # Insert into database
        collection.insert_one(data)
        
        # Remove MongoDB _id field for response
        if "_id" in data:
            data.pop("_id", None)
        
        return func.HttpResponse(
            json.dumps({
                "success": True,
                "message": "Progress record created",
                "data": data
            }),
            status_code=201,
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
    except Exception as e:
        logging.error(f"POST operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Failed to create progress record",
                "message": str(e)
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_put_progress(collection, progress_id, req):
    """Handle PUT requests to update existing progress records"""
    try:
        if not progress_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Missing progress ID",
                    "message": "Progress ID is required for update"
                }),
                status_code=400,
                mimetype="application/json"
            )
            
        data = req.get_json()
        
        # Check if record exists
        existing = collection.find_one({"progressId": progress_id})
        if not existing:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Progress record not found",
                    "message": f"Progress with ID {progress_id} not found"
                }),
                status_code=404,
                mimetype="application/json"
            )
        
        # Build update document with only allowed fields
        allowed_fields = ["status", "percentComplete", "timeSpentSeconds"]
        update_data = {}
        
        for field in allowed_fields:
            if field in data:
                update_data[field] = data[field]
        
        # Always update lastAccessedAt on every PUT
        update_data["lastAccessedAt"] = datetime.now(timezone.utc).isoformat()
        
        # If status is being set to 'completed' and completedAt doesn't exist, set it
        if update_data.get("status") == "completed" and "completedAt" not in existing:
            update_data["completedAt"] = update_data["lastAccessedAt"]
        
        # If percentComplete is 100 and status isn't already completed, mark as completed
        if update_data.get("percentComplete") == 100 and existing.get("status") != "completed":
            update_data["status"] = "completed"
            if "completedAt" not in existing:
                update_data["completedAt"] = update_data["lastAccessedAt"]
        
        # Update the record
        result = collection.update_one(
            {"progressId": progress_id},
            {"$set": update_data}
        )
        
        if result.modified_count > 0 or result.matched_count > 0:
            # Get updated record
            updated = collection.find_one({"progressId": progress_id}, {"_id": 0})
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "message": "Progress record updated",
                    "data": updated
                }),
                status_code=200,
                mimetype="application/json"
            )
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Update failed",
                    "message": "Progress record could not be updated"
                }),
                status_code=500,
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
    except Exception as e:
        logging.error(f"PUT operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Failed to update progress record",
                "message": str(e)
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_delete_progress(collection, progress_id):
    """Handle DELETE requests to remove progress records"""
    try:
        if not progress_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Missing progress ID",
                    "message": "Progress ID is required for deletion"
                }),
                status_code=400,
                mimetype="application/json"
            )
            
        # Check if record exists
        existing = collection.find_one({"progressId": progress_id})
        if not existing:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Progress record not found",
                    "message": f"Progress with ID {progress_id} not found"
                }),
                status_code=404,
                mimetype="application/json"
            )
            
        # Delete the record
        result = collection.delete_one({"progressId": progress_id})
        
        if result.deleted_count > 0:
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "message": f"Progress record {progress_id} deleted successfully"
                }),
                status_code=200,
                mimetype="application/json"
            )
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Delete operation failed",
                    "message": "Progress record could not be deleted"
                }),
                status_code=500,
                mimetype="application/json"
            )
            
    except Exception as e:
        logging.error(f"DELETE operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Failed to delete progress record",
                "message": str(e)
            }),
            status_code=500,
            mimetype="application/json"
        )

def progress_api(req: func.HttpRequest) -> func.HttpResponse:
    """Main entry point for the progress API"""
    logging.info('Progress API function processed a request.')
    
    # Get database collection
    collection = get_collection("COURSE_DB_NAME", "PROGRESS_COLLECTION_NAME")
    if collection is None:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database connection failed",
                "message": "Unable to connect to progress collection"
            }),
            status_code=500,
            mimetype="application/json"
        )
        
    method = req.method.upper()
    progress_id = req.route_params.get("id")
    
    # Route to appropriate handler
    if method == "GET":
        # For GET with route param, add to query params
        if progress_id:
            # Override any query param with route param
            return handle_get_progress(collection, req)
        else:
            return handle_get_progress(collection, req)
        
    elif method == "POST":
        if progress_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Invalid request",
                    "message": "POST should not include progress ID in route"
                }),
                status_code=400,
                mimetype="application/json"
            )
        try:
            req_body = req.get_json()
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
        return handle_post_progress(collection, req)
        
    elif method == "PUT":
        try:
            req_body = req.get_json()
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
        return handle_put_progress(collection, progress_id, req)
        
    elif method == "DELETE":
        return handle_delete_progress(collection, progress_id)
        
    # Unsupported method
    return func.HttpResponse(
        json.dumps({
            "success": False,
            "error": "Method not allowed",
            "message": f"HTTP method {method} is not supported"
        }),
        status_code=405,
        mimetype="application/json"
    )