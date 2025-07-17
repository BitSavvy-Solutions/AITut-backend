import azure.functions as func
import sys, os, json, logging, uuid
from datetime import datetime, timezone

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from db import get_collection

app = func.FunctionApp()

def handle_get_modules(collection, courseId=None, moduleId=None):
    try:
        if moduleId:
            module = collection.find_one(
                { "moduleId": moduleId }, 
                { "_id": 0 }
            )

            if not module:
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
                    "data": module
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        query = {"courseId": courseId} if courseId else {}
        modules = list(collection.find(query, {"_id": 0}))
        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "data": modules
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
        data = req.get_json()
        module_id = data.get("moduleId")

        if not module_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing moduleId"
                }),
                status_code=400
            )

        data["updated_at"] = datetime.now(timezone.utc).isoformat()

        result = collection.update_one(
            { "moduleId": module_id },
            { "$set": data }
        )

        if result.matched_count == 0:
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
                "message": "Module updated"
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
        module_id = req.params.get("moduleId")

        if not module_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing moduleId"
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

        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Module created",
                "moduleId": data["moduleId"]
            }),
            status_code=201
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
    courseId = req.params.get("courseId")
    moduleId = req.params.get("moduleId")

    if method == "GET":
        return handle_get_modules(collection, courseId, moduleId)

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