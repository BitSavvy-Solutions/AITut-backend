import azure.functions as func
import sys, os, json, datetime, logging, uuid
from datetime import datetime, timezone

# 1. Add local relative path (for local dev)
local_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "."))
if local_path not in sys.path:
    sys.path.append(local_path)

# 2. Add Azure deployment path (for live Azure)
azure_path = "/home/site/wwwroot"
if azure_path not in sys.path:
    sys.path.append(azure_path)

from db import get_collection

app = func.FunctionApp()

"""
Course Management Azure Function API
------------------------------------

This module defines an Azure Function HTTP trigger to manage courses in a MongoDB-backed system.
It supports the following operations:

- GET /courses              → List all courses
- GET /courses/{id}         → Retrieve a single course (with joined modules and chapters)
- POST /courses             → Create a new course
- PUT /courses/{id}         → Update an existing course
- DELETE /courses/{id}      → Delete a course and cascade delete its related modules and chapters

The MongoDB structure assumes:
- A "courses" collection
- A "modules" collection with `courseId` referencing a course's `_id`
- A "chapters" collection with `moduleId` referencing module `moduleId`

Each handler function is modularized for clarity and maintainability.

Environment variables required:
- COURSE_DB_NAME
- COURSE_COLLECTION_NAME
"""

def handle_get_courses(collection, course_id=None):
    """Handles both GET /courses and GET /courses/{id}"""
    IS_DEV = os.getenv("ENV", "").lower() == "development"

    try:
        if course_id:
            logging.info(f"Fetching single course with id {course_id}")
            course = collection.find_one(
                { "courseId": course_id },
                { "_id": 0 }
            )

            if not course:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": f"Course with ID '{course_id}' not found"
                    }),
                    status_code=404,
                    mimetype="application/json"
                )
        
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "data": course
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        else:
            logging.info("Fetching all courses")
            courses = list(collection.find({}, { "_id": 0 }))
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "data": courses,
                    "count": len(courses)
                }, indent=2 if IS_DEV else None),
                status_code=200,
                mimetype="application/json"
            )

    except Exception as e:
        logging.error(f"GET operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Failed to fetch course(s)"
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_put_course(collection, course_id, req):
    try:
        data = req.get_json()
        if not data:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "No update data provided"
                }),
                status_code=400
            )

        data["updated_at"] = datetime.now(timezone.utc).isoformat()
          # Don't allow the ID to be updated from the body
        if 'courseId' in data:
            del data['courseId']

        update_result = collection.update_one(
            {"courseId": course_id},
            {"$set": data}
        )
        if update_result.matched_count == 0:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Course not found"
                }),
                status_code=404,
                mimetype="application/json"
            )

        # Fetch the updated document to return it
        updated_course = collection.find_one({"courseId": course_id}, {"_id": 0})
        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Course updated",
                "data": updated_course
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

def handle_delete_course(collection, course_id):
    try:
        db = collection.database
        modules = db.modules.find({"courseId": course_id})
        module_ids = [m["moduleId"] for m in modules]

        db.chapters.delete_many({"moduleId": {"$in": module_ids}})
        db.modules.delete_many({"courseId": course_id})
        result = collection.delete_one({"courseId": course_id})

        if result.deleted_count == 0:
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Course not found"
                }),
                status_code=404
            )
        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Course and related data deleted"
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

def handle_post_course(collection, req):
    try:
        data = req.get_json()
        required_fields = ["title", "description"]
        if not all(field in data for field in required_fields):
            return func.HttpResponse(
                json.dumps({
                    "success": False, 
                    "error": "Missing required fields"
                }),
                status_code=400
            )

        data["courseId"] = str(uuid.uuid4())
        data["created_at"] = data["updated_at"] = datetime.now(timezone.utc).isoformat()
        
        collection.insert_one(data)
        # Remove the internal MongoDB _id before sending it back
        if "_id" in data:
            data.pop("_id")

        return func.HttpResponse(
            json.dumps({
                "success": True, 
                "message": "Course created",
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
                "error": "Failed to create course"
            }),
            status_code=500
        )

def courses_api(req: func.HttpRequest) -> func.HttpResponse:
    logging.info('Python HTTP trigger function processed a request.')

    collection = get_collection("COURSE_DB_NAME", "COURSE_COLLECTION_NAME")
    if collection is None:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database connection failed",
                "message": "Unable to connect to course collection (via get_collection)"
            }),
            status_code=500,
            mimetype="application/json"
        )

    method = req.method.upper()
    course_id = req.route_params.get("id")

    # ROUTE TRACING
    if method == "GET":
        logging.info(f"[ROUTE HIT] GET /courses{'/' + course_id if course_id else ''}")
        return handle_get_courses(collection, course_id)

    elif method == "POST":
        logging.info("[ROUTE HIT] POST /courses")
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
        return handle_post_course(collection, req)

    elif method == "PUT":
        logging.info(f"[ROUTE HIT] PUT /courses/{course_id}")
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
        return handle_put_course(collection, course_id, req)

    elif method == "DELETE":
        logging.info(f"[ROUTE HIT] DELETE /courses/{course_id}")
        return handle_delete_course(collection, course_id)

    # Unsupported HTTP Method
    logging.warning(f"[ROUTE HIT] Unsupported method: {method}")
    return func.HttpResponse(
        json.dumps({
            "success": False,
            "error": "Method not allowed",
            "message": f"HTTP method {method} is not supported"
        }),
        status_code=405,
        mimetype="application/json"
    )