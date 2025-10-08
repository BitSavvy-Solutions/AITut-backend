import os
import json
import logging
import azure.functions as func
from azure.storage.blob import BlobServiceClient
from azure.core.exceptions import ResourceNotFoundError
from utils import get_blob_content_json

# --- Environment Variables ---
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
AZURE_STORAGE_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME", "aitut")

def get_blob_content(blob_name):
    """Downloads and parses a JSON blob from Azure Blob Storage."""
    try:
        blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
        blob_client = blob_service_client.get_blob_client(container=AZURE_STORAGE_CONTAINER_NAME, blob=blob_name)
        
        downloader = blob_client.download_blob(max_concurrency=1, encoding='UTF-8')
        blob_text = downloader.readall()
        return json.loads(blob_text)
    except ResourceNotFoundError:
        logging.warning(f"Blob not found: {blob_name}")
        return None
    except Exception as e:
        logging.error(f"Failed to read blob {blob_name}: {e}")
        return None

def handle_get_all_courses():
    """
    Handles GET /v2/courses by dynamically discovering courses in Blob Storage.
    This version avoids using the 'delimiter' argument to work around SDK issues.
    """
    all_courses_data = []
    
    try:
        blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
        container_client = blob_service_client.get_container_client(AZURE_STORAGE_CONTAINER_NAME)

        # --- THE WORKAROUND LOGIC STARTS HERE ---

        # 1. Get a set of unique course IDs by listing all blobs and parsing their names.
        course_ids = set()
        blobs_iterator = container_client.list_blobs(name_starts_with='manifests/')
        
        for blob in blobs_iterator:
            # blob.name will be like: 'manifests/AITut-CB-FullStackCourse/latest.json'
            # We want to extract 'AITut-CB-FullStackCourse'
            parts = blob.name.split('/')
            if len(parts) > 1:
                course_ids.add(parts[1])

        logging.info(f"Discovered course IDs: {list(course_ids)}")

        # 2. Now, iterate through the unique course IDs we found.
        for course_id in sorted(list(course_ids)): # sorting for consistent order
            latest_pointer_blob = f"manifests/{course_id}/latest.json"
            latest_data = get_blob_content_json(latest_pointer_blob)
            
            if latest_data:
                latest_commit_sha = latest_data.get("latestCommitSha")
                if not latest_commit_sha:
                    logging.warning(f"Sync data for {course_id} is incomplete. Skipping.")
                    continue
                
                manifest_blob = f"manifests/{course_id}/{latest_commit_sha}.json"
                manifest = get_blob_content_json(manifest_blob)
                
                if manifest:
                    all_courses_data.append({
                        "courseId": manifest.get("courseId"),
                        "repoName": course_id,
                        "title": manifest.get("title"),
                        "description": manifest.get("description"),
                        "version": manifest.get("version"),
                        "lastUpdated": latest_data.get("lastUpdated")
                    })
    
    except Exception as e:
        # This will now catch any other potential errors
        logging.error(f"Failed to list or process courses from blob storage: {e}", exc_info=True)
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Could not retrieve course list."}),
            status_code=500,
            mimetype="application/json"
        )

    return func.HttpResponse(
        json.dumps({"success": True, "data": all_courses_data, "count": len(all_courses_data)}),
        status_code=200,
        mimetype="application/json"
    )





def courses_v2_api(req: func.HttpRequest) -> func.HttpResponse:
    """
    Main entry for the Courses v2 API.
    Routes requests to handlers for getting all courses or a single course.
    """
    logging.info("Courses v2 API triggered.")
    
    course_id = req.route_params.get("courseId")
    
    if course_id:
        # Request for a single course, e.g., /v2/courses/course-full-stack
        return handle_get_single_course(course_id)
    else:
        # Request for all courses, e.g., /v2/courses
        return handle_get_all_courses()
    



def handle_get_single_course(course_id):
    """
    Handles GET /v2/courses/{courseId}.
    Fetches the latest manifest for a specific course.
    """
    if not course_id:
        return func.HttpResponse("Course ID is required.", status_code=400)

    # 1. Find the latest commit SHA from the 'latest.json' pointer
    latest_pointer_blob = f"manifests/{course_id}/latest.json"
    latest_data = get_blob_content(latest_pointer_blob)
    
    if not latest_data:
        return func.HttpResponse(
            json.dumps({"success": False, "error": f"Course with ID '{course_id}' not found or not synced."}),
            status_code=404,
            mimetype="application/json"
        )
    
    latest_commit_sha = latest_data.get("latestCommitSha")
    if not latest_commit_sha:
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Sync data is incomplete for this course."}),
            status_code=500,
            mimetype="application/json"
        )

    # 2. Fetch the full manifest for that specific version
    manifest_blob = f"manifests/{course_id}/{latest_commit_sha}.json"
    manifest_data = get_blob_content(manifest_blob)

    if not manifest_data:
        return func.HttpResponse(
            json.dumps({"success": False, "error": f"Could not find manifest for version {latest_commit_sha}."}),
            status_code=404,
            mimetype="application/json"
        )

    # TODO in a future step: Merge user progress data here

    return func.HttpResponse(
        json.dumps({"success": True, "data": manifest_data}),
        status_code=200,
        mimetype="application/json"
    )