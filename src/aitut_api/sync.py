import os
import json
import logging
import requests
import time
import jwt
import datetime
# Import both BlobServiceClient and ContentSettings
from azure.storage.blob import BlobServiceClient, ContentSettings 
import azure.functions as func
from utils import get_github_installation_token

# --- Environment Variables ---
GITHUB_APP_ID = os.getenv("GITHUB_APP_ID")
GITHUB_INSTALLATION_ID = os.getenv("GITHUB_INSTALLATION_ID")
GITHUB_PRIVATE_KEY = os.getenv("GITHUB_PRIVATE_KEY")
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
AZURE_STORAGE_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME")
GITHUB_REPO_OWNER = os.getenv("GITHUB_REPO_OWNER")


def get_github_api_headers():
    """Returns headers for GitHub API requests using an App installation token."""
    token = get_github_installation_token()
    return {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3.raw"
    }

# ... the rest of the functions (get_file_content, upload_to_blob, sync_api) remain exactly the same ...
# They will now automatically use the App-based headers via the get_github_api_headers() function.

def get_file_content(session, repo_full_name, path, commit_sha):
    """Fetches text content of a file from GitHub."""
    url = f"https://api.github.com/repos/{repo_full_name}/contents/{path}?ref={commit_sha}"
    try:
        # This function is now powered by the GitHub App token
        response = session.get(url, headers=get_github_api_headers())
        response.raise_for_status()
        return response.text
    except Exception as e:
        logging.error(f"Failed to fetch content for {path} at {commit_sha}: {e}")
        return None


def upload_to_blob(blob_name, data):
    """Uploads data to Azure Blob Storage."""
    try:
        blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
        blob_client = blob_service_client.get_blob_client(container=AZURE_STORAGE_CONTAINER_NAME, blob=blob_name)
        
        # --- THIS IS THE FIX ---
        # Create a ContentSettings object instead of a dictionary
        blob_content_settings = ContentSettings(content_type='application/json')

        # Upload the data and pass the ContentSettings object
        blob_client.upload_blob(
            json.dumps(data, indent=2), 
            overwrite=True, 
            content_settings=blob_content_settings # Pass the object here
        )
        
        logging.info(f"Successfully uploaded to blob: {blob_name}")
    except Exception as e:
        logging.error(f"Failed to upload blob {blob_name}: {e}")
        raise


def sync_api(req: func.HttpRequest) -> func.HttpResponse:
    """
    Triggered by a GitHub webhook to sync course content.
    Builds a course manifest and uploads it to Azure Blob Storage.
    """
    logging.info("Sync function triggered by webhook.")
    course_id = req.route_params.get("courseId")
    if not course_id:
        return func.HttpResponse("Missing courseId in route.", status_code=400)

    try:
        data = req.get_json()
        commit_sha = data.get("after")
        if not commit_sha:
            return func.HttpResponse("Webhook payload missing 'after' commit SHA.", status_code=400)
    except ValueError:
        return func.HttpResponse("Invalid JSON in request body.", status_code=400)

    repo_name = course_id # Assuming repo name matches courseId
    repo_full_name = f"{GITHUB_REPO_OWNER}/{repo_name}"
    
    with requests.Session() as session:
        # 1. Fetch course.json (the root metadata file)
        course_json_content = get_file_content(session, repo_full_name, "course.json", commit_sha)
        if not course_json_content:
            return func.HttpResponse(f"Could not fetch course.json from {repo_full_name}", status_code=500)
        
        manifest = json.loads(course_json_content)
        manifest["courseId"] = course_id
        manifest["commitSha"] = commit_sha

        # 2. Iterate through chapters defined in course.json to fetch their metadata
        for i, chapter_ref in enumerate(manifest.get("chapters", [])):
            chapter_path = chapter_ref.get("path")
            if not chapter_path:
                continue

            # Fetch chapter.json
            chapter_json_path = f"{chapter_path}/chapter.json"
            chapter_json_content = get_file_content(session, repo_full_name, chapter_json_path, commit_sha)
            if not chapter_json_content:
                logging.warning(f"Could not find {chapter_json_path}")
                continue
            
            chapter_data = json.loads(chapter_json_content)
            
            # Merge the detailed chapter data into the manifest
            manifest["chapters"][i].update(chapter_data)

    # 3. Upload the final manifest to Blob Storage
    try:
        # Upload the version-specific manifest
        manifest_blob_name = f"manifests/{course_id}/{commit_sha}.json"
        upload_to_blob(manifest_blob_name, manifest)
        
        # Update the 'latest' pointer
        latest_pointer_blob_name = f"manifests/{course_id}/latest.json"
        upload_to_blob(latest_pointer_blob_name, {"latestCommitSha": commit_sha, "lastUpdated": datetime.datetime.utcnow().isoformat()})

    except Exception as e:
        logging.error(f"Sync process failed during blob upload: {e}")
        return func.HttpResponse("Internal server error during sync.", status_code=500)

    return func.HttpResponse(f"Sync successful for {course_id} at commit {commit_sha[:7]}.", status_code=200)