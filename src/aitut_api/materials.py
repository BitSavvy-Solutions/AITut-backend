import azure.functions as func
import sys, os, json, logging, uuid
from datetime import datetime, timezone

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from db import get_collection

app = func.FunctionApp()

def handle_get_materials(collection, chapterId=None, materialId=None):
    try:
        query = {}
        # Support getting a single material by ID from either a route or query param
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
                "data": materials[0] if materialId and materials else materials,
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

        # Remove the internal MongoDB _id before sending it back
        if "_id" in data:
            data.pop("_id")

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "message": "Material created",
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
                "error": "Failed to create material"
            }),
            status_code=500
        )

def handle_put_material(collection, req):
    try:
        # --- FIX: Get the material ID from the route parameter. ---
        material_id = req.route_params.get("id")
        if not material_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing materialId in the request URL (e.g., /api/materials/{id})."
                }),
                status_code=400
            )

        data = req.get_json()
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        
        # Don't allow the ID to be updated from the body
        if 'materialId' in data:
            del data['materialId']
            update_result = collection.update_one({"materialId": material_id}, {"$set": data})

        if update_result.matched_count == 0:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Material not found"
                }),
                status_code=404,
                mimetype="application/json"
            )

        # Fetch the updated document to return it
        updated_material = collection.find_one({"materialId": material_id}, {"_id": 0})
        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Material updated",
                "data": updated_material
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
        # --- FIX: Get the material ID from the route parameter. ---
        material_id = req.route_params.get("id")
        if not material_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing materialId in the request URL (e.g., /api/materials/{id})."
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
    
    # Check for IDs from either route or query params
    materialId_from_route = req.route_params.get("id")
    materialId_from_query = req.params.get("materialId")
    chapterId_from_query = req.params.get("chapterId")

    if method == "GET":
        return handle_get_materials(collection, chapterId_from_query, materialId_from_route or materialId_from_query)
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
        status_code=405,
        mimetype="application/json"
    )