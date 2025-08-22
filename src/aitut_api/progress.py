import azure.functions as func
import sys, os, json, logging, uuid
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
        resource_type = req.params.get("resourceType")
        resource_id = req.params.get("resourceId")
        course_id = req.params.get("courseId")
        module_id = req.params.get("moduleId")
        
        # Build query based on provided parameters
        query = {}
        if progress_id:
            query["progressId"] = progress_id
        if user_id:
            query["userId"] = user_id
        if resource_type:
            query["resourceType"] = resource_type
        if resource_id:
            query["resourceId"] = resource_id
        if course_id:
            query["courseId"] = course_id
        if module_id:
            query["moduleId"] = module_id
            
        # Execute query
        if progress_id and not query:
            # If no valid parameters, return all progress (with pagination)
            limit = int(req.params.get("limit", 50))
            skip = int(req.params.get("skip", 0))
            progress_items = list(collection.find({}, {"_id": 0}).skip(skip).limit(limit))
            total_count = collection.count_documents({})
            
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "data": progress_items,
                    "count": len(progress_items),
                    "total": total_count,
                    "skip": skip,
                    "limit": limit
                }),
                status_code=200,
                mimetype="application/json"
            )
        else:
            # Return filtered results
            progress_items = list(collection.find(query, {"_id": 0}))
            
            # If specific progress ID was requested but not found
            if progress_id and not progress_items:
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
                    "data": progress_items[0] if progress_id else progress_items,
                    "count": None if progress_id else len(progress_items)
                }),
                status_code=200,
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
        
        # Validate required fields
        required_fields = ["userId", "resourceType", "resourceId", "courseId"]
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
            
        # Generate unique progress ID
        data["progressId"] = str(uuid.uuid4())
        
        # Set timestamps
        current_time = datetime.now(timezone.utc).isoformat()
        data["lastUpdated"] = current_time
        
        if "startedAt" not in data:
            data["startedAt"] = current_time
            
        # If marked as completed and no completedAt timestamp, add it
        if data.get("percentComplete") == 100 or data.get("status") == "completed":
            if "completedAt" not in data:
                data["completedAt"] = current_time
        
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
            
        # Update lastUpdated timestamp
        data["lastUpdated"] = datetime.now(timezone.utc).isoformat()
        
        # If newly completed, add completedAt timestamp
        if (data.get("percentComplete") == 100 or data.get("status") == "completed") and "completedAt" not in data:
            # Only add completedAt if not previously completed
            if existing.get("percentComplete") != 100 and existing.get("status") != "completed":
                data["completedAt"] = data["lastUpdated"]
                
        # Update the record
        result = collection.update_one(
            {"progressId": progress_id},
            {"$set": data}
        )
        
        if result.modified_count > 0:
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
                    "success": True,
                    "message": "No changes made - data was already up to date"
                }),
                status_code=200,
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
        return handle_get_progress(collection, req)
        
    elif method == "POST":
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