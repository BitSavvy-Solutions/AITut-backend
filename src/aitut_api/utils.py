import os
import time
import json
import logging
import requests
import jwt
from azure.storage.blob import BlobServiceClient
from azure.core.exceptions import ResourceNotFoundError

# --- GitHub Authentication ---

def get_github_installation_token():
    """
    Generates a JWT and exchanges it for a temporary installation access token.
    Caches the token in memory to avoid regenerating it for every single call.
    """
    # Simple in-memory cache for the token
    if not hasattr(get_github_installation_token, "cache") or \
       get_github_installation_token.cache.get("expires_at", 0) < time.time():
        
        logging.info("Generating new GitHub installation token.")
        
        GITHUB_APP_ID = os.getenv("GITHUB_APP_ID")
        GITHUB_PRIVATE_KEY = os.getenv("GITHUB_PRIVATE_KEY")
        GITHUB_INSTALLATION_ID = os.getenv("GITHUB_INSTALLATION_ID")

        if not all([GITHUB_APP_ID, GITHUB_PRIVATE_KEY, GITHUB_INSTALLATION_ID]):
            raise ValueError("GitHub App environment variables are not fully configured.")

        payload = {
            "iat": int(time.time()),
            "exp": int(time.time()) + 600, # 10 minutes
            "iss": GITHUB_APP_ID
        }
        
        encoded_jwt = jwt.encode(payload, GITHUB_PRIVATE_KEY, algorithm="RS256")

        headers = {
            "Authorization": f"Bearer {encoded_jwt}",
            "Accept": "application/vnd.github.v3+json"
        }
        token_url = f"https://api.github.com/app/installations/{GITHUB_INSTALLATION_ID}/access_tokens"
        
        response = requests.post(token_url, headers=headers)
        response.raise_for_status()
        token_data = response.json()
        
        # Cache the token and its expiration time (GitHub tokens expire in 1 hour)
        get_github_installation_token.cache = {
            "token": token_data["token"],
            "expires_at": time.time() + 3540 # 59 minutes
        }

    return get_github_installation_token.cache["token"]

# --- Blob Storage Utilities ---

def get_blob_content_json(blob_name):
    """Downloads and parses a JSON blob."""
    try:
        connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
        container_name = os.getenv("AZURE_STORAGE_CONTAINER_NAME")
        blob_service_client = BlobServiceClient.from_connection_string(connection_string)
        blob_client = blob_service_client.get_blob_client(container=container_name, blob=blob_name)
        
        downloader = blob_client.download_blob(max_concurrency=1, encoding='UTF-8')
        blob_text = downloader.readall()
        return json.loads(blob_text)
    except ResourceNotFoundError:
        logging.warning(f"Blob not found: {blob_name}")
        return None
    except Exception as e:
        logging.error(f"Failed to read blob {blob_name}: {e}")
        return None
    



def get_blob_content(blob_name):
    """Downloads and parses a JSON blob from Azure Blob Storage."""
    try:
        blob_service_client = BlobServiceClient.from_connection_string(os.getenv("AZURE_STORAGE_CONNECTION_STRING"))
        blob_client = blob_service_client.get_blob_client(container=os.getenv("AZURE_STORAGE_CONTAINER_NAME"), blob=blob_name)
        
        downloader = blob_client.download_blob(max_concurrency=1, encoding='UTF-8')
        blob_text = downloader.readall()
        return json.loads(blob_text)
    except ResourceNotFoundError:
        logging.warning(f"Blob not found: {blob_name}")
        return None
    except Exception as e:
        logging.error(f"Failed to read blob {blob_name}: {e}")
        return None