import azure.functions as func
import sys, os, json, logging, uuid
from datetime import datetime, timezone

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from db import get_collection

app = func.FunctionApp()

def handle_get_modules(collection, courseId=None, moduleId=None):
    try:
        # Support getting a single module by ID from either a route or query param
        if moduleId:
            query = {"moduleId": moduleId}
        elif courseId:
            query = {"courseId": courseId}
        else:
            query = {}

        modules = list(collection.find(query, {"_id": 0}))

        if moduleId and not modules:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": f"Module with ID '{moduleId}' not found"
                }),
                status_code=404,
                mimetype="application/json"
            )

        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "data": modules[0] if moduleId and modules else modules
            }),
            status_code=200,
            mimetype="application/json"
        )
    except Exception as e:
        logging.error(str(e))
        return func.HttpResponse(
            json.dumps({
                "success": False, 
                "error": "Failed to fetch modules"
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_put_module(collection, req):
    try:
        # --- FIX: Get the module ID from the route parameter. ---
        module_id = req.route_params.get("id")
        if not module_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing moduleId in the request URL (e.g., /api/modules/{id})."
                }),
                status_code=400
            )

        data = req.get_json()
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        
        # Don't allow the ID to be updated from the body
        if 'moduleId' in data:
            del data['moduleId']

        update_result = collection.update_one(
            { "moduleId": module_id },
            { "$set": data }
        )

        if update_result.matched_count == 0:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Module not found"
                }),
                            status_code=404,
                mimetype="application/json"
            )

        # Fetch the updated document to return it
        updated_module = collection.find_one({"moduleId": module_id}, {"_id": 0})
        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Module updated",
                "data": updated_module
            }),
            status_code=200
        )
    except Exception as e:
        logging.error(str(e))
        return func.HttpResponse(
            json.dumps({
                "success": False, 
                "error": "Failed to update module"
            }),
            status_code=500
        )

def handle_delete_module(collection, req):
    try:
        # --- FIX: Get the module ID from the route parameter. ---
        module_id = req.route_params.get("id")
        if not module_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing moduleId in the request URL (e.g., /api/modules/{id})."
                }),
                status_code=400
            )

        result = collection.delete_one({ "moduleId": module_id })

        if result.deleted_count == 0:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Module not found"
                }),
                status_code=404
            )

        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Module deleted"
            }),
            status_code=200
        )
    except Exception as e:
        logging.error(str(e))
        return func.HttpResponse(
            json.dumps({
                "success": False, 
                "error": "Failed to delete module"
            }),
            status_code=500
        )

def handle_post_module(collection, req):
    try:
        data = req.get_json()
        data["moduleId"] = str(uuid.uuid4())
        required_fields = ["courseId", "title"]
        if not all(field in data for field in required_fields):
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing required fields"
                }),
                status_code=400
            )

        data["created_at"] = data["updated_at"] = datetime.now(timezone.utc).isoformat()
        collection.insert_one(data)
        # Remove the internal MongoDB _id before sending it back
        if "_id" in data:
            data.pop("_id")

        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Module created",
                "data": data
            }),
            status_code=201,
            mimetype="application/json"
        )
    except Exception as e:
        logging.error(str(e))
        return func.HttpResponse(
            json.dumps({
                "success": False, 
                "error": "Failed to create module"
            }),
            status_code=500
        )

def modules_api(req: func.HttpRequest) -> func.HttpResponse:
    collection = get_collection("COURSE_DB_NAME", "MODULE_COLLECTION_NAME")
    if collection is None:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database connection failed"
            }),
            status_code=500,
            mimetype="application/json"
        )

    method = req.method.upper()

    # Check for IDs from either route or query params
    moduleId_from_route = req.route_params.get("id")
    moduleId_from_query = req.params.get("moduleId")
    courseId_from_query = req.params.get("courseId")


    if method == "GET":
        return handle_get_modules(collection, courseId_from_query, moduleId_from_route or moduleId_from_query)

    elif method == "POST":
        return handle_post_module(collection, req)
    
    elif method == "PUT":
        return handle_put_module(collection, req)
    
    elif method == "DELETE":
        return handle_delete_module(collection, req)

    return func.HttpResponse(
        json.dumps({
            "success": False, 
            "error": "Method not allowed"
        }),
        status_code=405,
        mimetype="application/json"
    )