import os
import logging
import requests
import azure.functions as func

# Import the shared utility functions
from utils import get_github_installation_token, get_blob_content_json

def content_v2_api(req: func.HttpRequest) -> func.HttpResponse:
    """
    Fetches the raw markdown content for a specific material file.
    Acts as a secure proxy to the GitHub API.
    """
    logging.info("Content v2 API triggered.")
    
    # 1. Get required query parameters
    course_id = req.params.get("courseId")
    file_path = req.params.get("path")
    
    if not all([course_id, file_path]):
        return func.HttpResponse(
            "Missing 'courseId' or 'path' query parameters.",
            status_code=400
        )
        
    # 2. Get the latest commit SHA for this course from our cache
    # This ensures we fetch content from the version we've synced.
    latest_pointer_blob = f"manifests/{course_id}/latest.json"
    latest_data = get_blob_content_json(latest_pointer_blob)
    
    if not latest_data or "latestCommitSha" not in latest_data:
        return func.HttpResponse(f"Course '{course_id}' not found or not synced.", status_code=404)
        
    commit_sha = latest_data["latestCommitSha"]
    
    # 3. Fetch the file content from GitHub API
    try:
        token = get_github_installation_token()
        repo_owner = os.getenv("GITHUB_REPO_OWNER")
        repo_name = course_id # Assuming courseId is the repo name
        
        headers = {
            "Authorization": f"token {token}",
            "Accept": "application/vnd.github.v3.raw" # Important: gets raw content
        }
        
        # Construct the GitHub API URL
        url = f"https://api.github.com/repos/{repo_owner}/{repo_name}/contents/{file_path}?ref={commit_sha}"
        
        response = requests.get(url, headers=headers)
        response.raise_for_status() # Raises an HTTPError for bad responses (4xx or 5xx)
        
        # Return the raw markdown content
        return func.HttpResponse(
            body=response.text,
            status_code=200,
            mimetype="text/markdown; charset=utf-8" # Set correct content type
        )

    except requests.exceptions.HTTPError as e:
        if e.response.status_code == 404:
            logging.error(f"GitHub content not found: {url}")
            return func.HttpResponse("Content file not found.", status_code=404)
        else:
            logging.error(f"GitHub API request failed: {e}")
            return func.HttpResponse("Failed to fetch content from source.", status_code=502) # 502 Bad Gateway is appropriate
            
    except Exception as e:
        logging.error(f"An unexpected error occurred in content_v2_api: {e}")
        return func.HttpResponse("An internal server error occurred.", status_code=500)