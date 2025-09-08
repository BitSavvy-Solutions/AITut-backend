import azure.functions as func
import sys, os, json, logging, uuid
from datetime import datetime, timezone

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from db import get_collection

app = func.FunctionApp()

def handle_get_chapters(collection, moduleId=None, chapterId=None):
    try:
        # Support getting a single chapter by ID from either a route or query param
        if chapterId:
            query = {"chapterId": chapterId}
        elif moduleId:
            query = {"moduleId": moduleId}
        else:
            query = {}

        chapters = list(collection.find(query, {"_id": 0}))

        if chapterId and not chapters:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": f"Chapter with ID '{chapterId}' not found"
                }),
                status_code=404,
                mimetype="application/json"
            )

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "data": chapters[0] if chapterId and chapters else chapters
            }),
            status_code=200,
            mimetype="application/json"
        )
    except Exception as e:
        logging.error(str(e))
        return func.HttpResponse(
            json.dumps({
                "success": False, 
                "error": "Failed to fetch chapters"
            }),
            status_code=500,
            mimetype="application/json"
        )
    
def handle_put_chapter(collection, req):
    try:
        # --- FIX: Get the chapter ID from the route parameter. ---
        chapter_id = req.route_params.get("id")
        if not chapter_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing chapterId in the request URL (e.g., /api/chapters/{id})."
                }),
                status_code=400
            )

        data = req.get_json()
        data["updated_at"] = datetime.now(timezone.utc).isoformat()
        
        # Don't allow the ID to be updated from the body
        if 'chapterId' in data:
            del data['chapterId']
            
        update_result  = collection.update_one(
            {"chapterId": chapter_id},
            {"$set": data}
        )

        if update_result.matched_count == 0:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Chapter not found"
                }),
                status_code=404,
                mimetype="application/json"
            )

        # Fetch the updated document to return it
        updated_chapter = collection.find_one({"chapterId": chapter_id}, {"_id": 0})
        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Chapter updated",
                "data": updated_chapter               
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

def handle_delete_chapter(collection, req):
    try:
        # --- FIX: Get the chapter ID from the route parameter. ---
        chapter_id = req.route_params.get("id")
        if not chapter_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing chapterId in the request URL (e.g., /api/chapters/{id})."
                }),
                status_code=400
            )

        result = collection.delete_one({"chapterId": chapter_id})
        if result.deleted_count == 0:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Chapter not found"
                }),
                status_code=404
            )

        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Chapter deleted"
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

def handle_post_chapter(collection, req):
    try:
        data = req.get_json()
        data["chapterId"] = str(uuid.uuid4())
        required_fields = ["moduleId", "title"]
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
                "message": "Chapter created",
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
                "error": "Failed to create chapter"
            }),
            status_code=500
        )

def chapters_api(req: func.HttpRequest) -> func.HttpResponse:
    collection = get_collection("COURSE_DB_NAME", "CHAPTER_COLLECTION_NAME")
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
    moduleId_from_query = req.params.get("moduleId")
    chapterId_from_query = req.params.get("chapterId")
    chapterId_from_route = req.route_params.get("id")

    if method == "GET":
        return handle_get_chapters(collection, moduleId_from_query, chapterId_from_route or chapterId_from_query)

    elif method == "POST":
        return handle_post_chapter(collection, req)

    elif method == "PUT":
        return handle_put_chapter(collection, req)

    elif method == "DELETE":
        return handle_delete_chapter(collection, req)

    return func.HttpResponse(
        json.dumps({
            "success": False, 
            "error": "Method not allowed"
        }),
        status_code=405,
        mimetype="application/json"
    )