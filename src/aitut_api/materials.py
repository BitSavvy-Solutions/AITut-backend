import azure.functions as func
import sys, os, json, logging, uuid
from datetime import datetime, timezone

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from db import get_collection

app = func.FunctionApp()

def handle_get_materials(collection, chapterId=None, materialId=None):
    try:
        query = {}
        if materialId:
            query = {"materialId": materialId}
        elif chapterId:
            query = {"chapterId": chapterId}

        materials = list(collection.find(query, {"_id": 0}))

        if materialId and not materials:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": f"Material with ID '{materialId}' not found"
                }),
                status_code=404,
                mimetype="application/json"
            )

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "data": materials[0] if materialId else materials,
                "count": None if materialId else len(materials)
            }),
            status_code=200,
            mimetype="application/json"
        )

    except Exception as e:
        logging.error(f"GET operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Failed to fetch material(s)"
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_post_material(collection, req):
    try:
        data = req.get_json()
        data["materialId"] = str(uuid.uuid4())
        required_fields = ["chapterId", "type", "title"]

        if not all(field in data for field in required_fields):
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing required fields"
                }),
                status_code=400
            )

        data["upload_date"] = datetime.now(timezone.utc).isoformat()
        collection.insert_one(data)

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "message": "Material created",
                "materialId": data["materialId"]
            }),
            status_code=201
        )
    except Exception as e:
        logging.error(str(e))
        return func.HttpResponse(
            json.dumps({
                "success": False, 
                "error": "Failed to create material"
            }),
            status_code=500
        )

def handle_put_material(collection, req):
    try:
        data = req.get_json()
        material_id = data.get("materialId")
        if not material_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing materialId"
                }),
                status_code=400
            )

        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        result = collection.update_one({"materialId": material_id}, {"$set": data})

        if result.matched_count == 0:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Material not found"
                }),
                status_code=404
            )

        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Material updated"
            }),
            status_code=200
        )
    except Exception as e:
        logging.error(str(e))
        return func.HttpResponse(
            json.dumps({
                "success": False, 
                "error": "Update failed"
            }),
            status_code=500
        )

def handle_delete_material(collection, req):
    try:
        material_id = req.params.get("materialId")
        if not material_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing materialId"
                }),
                status_code=400
            )

        result = collection.delete_one({"materialId": material_id})
        if result.deleted_count == 0:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Material not found"
                }),
                status_code=404
            )

        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Material deleted"
            }),
            status_code=200
        )
    except Exception as e:
        logging.error(str(e))
        return func.HttpResponse(
            json.dumps({
                "success": False, 
                "error": "Delete failed"
            }),
            status_code=500
        )

def materials_api(req: func.HttpRequest) -> func.HttpResponse:
    collection = get_collection("COURSE_DB_NAME", "MATERIAL_COLLECTION_NAME")
    if collection is None:
        return func.HttpResponse(
            json.dumps({
                "success": False, 
                "error": "Database connection failed"
            }),
            status_code=500
        )

    method = req.method.upper()
    chapterId = req.params.get("chapterId")
    materialId = req.params.get("materialId")

    if method == "GET":
        return handle_get_materials(collection, chapterId, materialId)
    elif method == "POST":
        return handle_post_material(collection, req)
    elif method == "PUT":
        return handle_put_material(collection, req)
    elif method == "DELETE":
        return handle_delete_material(collection, req)

    return func.HttpResponse(
        json.dumps({
            "success": False, 
            "error": "Method not allowed"
        }),
        status_code=405
    )