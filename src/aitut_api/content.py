import azure.functions as func
import sys, os, json, logging, uuid
from datetime import datetime, timezone
# Import both BlobServiceClient and ContentSettings
from azure.storage.blob import BlobServiceClient, ContentSettings

# Add parent directory to path to import db
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from db import get_collection

# Fetch environment variables for Azure Storage
AZURE_STORAGE_CONNECTION_STRING = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
AZURE_STORAGE_CONTAINER_NAME = os.getenv("AZURE_STORAGE_CONTAINER_NAME")

def content_api(req: func.HttpRequest) -> func.HttpResponse:
    """
    Handles uploading markdown content for a material.
    This scalable version uses a separate 'materialVersions' collection.
    """
    logging.info('Content API function processed a request.')

    # --- 1. Validation and Initialization ---
    material_id = req.route_params.get("materialId")
    if not material_id:
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Material ID is required in the route: /api/content/{materialId}"}),
            status_code=400,
            mimetype="application/json"
        )

    try:
        markdown_content = req.get_body()
        if not markdown_content:
            return func.HttpResponse(
                json.dumps({"success": False, "error": "Request body with markdown content is required."}),
                status_code=400,
                mimetype="application/json"
            )
    except Exception:
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Could not read request body."}),
            status_code=400,
            mimetype="application/json"
        )

    if not all([AZURE_STORAGE_CONNECTION_STRING, AZURE_STORAGE_CONTAINER_NAME]):
        logging.error("Azure Storage environment variables are not set.")
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Server is not configured for file uploads."}),
            status_code=500,
            mimetype="application/json"
        )

    # --- 2. Database and Material Validation ---
    materials_collection = get_collection("COURSE_DB_NAME", "MATERIAL_COLLECTION_NAME")
    versions_collection = get_collection("COURSE_DB_NAME", "MATERIAL_VERSIONS_COLLECTION_NAME")

    if materials_collection is None or versions_collection is None:
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Database connection failed."}),
            status_code=500,
            mimetype="application/json"
        )

    material = materials_collection.find_one({"materialId": material_id})
    if not material:
        return func.HttpResponse(
            json.dumps({"success": False, "error": f"Material with ID '{material_id}' not found."}),
            status_code=404,
            mimetype="application/json"
        )

    # --- 3. Versioning and Blob Upload ---
    try:
        # Determine the new version number from the parent material document
        new_version_number = material.get("latestVersion", 0) + 1

        # Define a structured blob name: materials/{materialId}/v{version}.md
        blob_name = f"materials/{material_id}/v{new_version_number}.md"

        # Create the BlobServiceClient
        blob_service_client = BlobServiceClient.from_connection_string(AZURE_STORAGE_CONNECTION_STRING)
        blob_client = blob_service_client.get_blob_client(container=AZURE_STORAGE_CONTAINER_NAME, blob=blob_name)
        
        # --- THIS IS THE FIX ---
        # Create a ContentSettings object instead of a dictionary
        blob_content_settings = ContentSettings(content_type='text/markdown')

        # Upload the markdown content and set the content type
        blob_client.upload_blob(
            markdown_content, 
            overwrite=True, 
            content_settings=blob_content_settings # Pass the object here
        )
        
        public_url = blob_client.url

    except Exception as e:
        logging.error(f"Blob upload failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Failed to upload content to storage."}),
            status_code=500,
            mimetype="application/json"
        )

    # --- 4. Update Databases (Two-Step Process) ---
    try:
        # Step 4.1: Create and insert the new version document
        new_version_doc = {
            "versionId": str(uuid.uuid4()),
            "materialId": material_id,
            "version": new_version_number,
            "url": public_url,
            "createdAt": datetime.now(timezone.utc).isoformat()
        }
        versions_collection.insert_one(new_version_doc)

        # Step 4.2: Update the parent material to point to the new latest version
        update_result = materials_collection.update_one(
            {"materialId": material_id},
            {
                "$set": {
                    "contentUrl": public_url,
                    "latestVersion": new_version_number,
                    "updatedAt": datetime.now(timezone.utc).isoformat()
                }
            }
        )

        if update_result.modified_count == 0:
            logging.error(f"Failed to update parent material document for materialId: {material_id}")
            return func.HttpResponse(
                json.dumps({"success": False, "error": "Failed to update the primary material record."}),
                status_code=500,
                mimetype="application/json"
            )

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "message": "Content uploaded and material versioned successfully.",
                "materialId": material_id,
                "newVersion": new_version_number,
                "contentUrl": public_url
            }),
            status_code=201, # 201 Created
            mimetype="application/json"
        )
    except Exception as e:
        logging.error(f"Database update failed after blob upload: {str(e)}")
        return func.HttpResponse(
            json.dumps({"success": False, "error": "Content uploaded, but failed to update the database records."}),
            status_code=500,
            mimetype="application/json"
        )