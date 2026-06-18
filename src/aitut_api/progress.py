import azure.functions as func
import sys, os, json, logging, uuid
from datetime import datetime, timezone
from bson.json_util import dumps

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from db import get_collection

def handle_get_progress(collection, req):
    """Handle GET requests for progress data with flexible query parameters"""
    try:
        # Get query parameters
        progress_id = req.params.get("progressId")
        user_id = req.params.get("userId")
        course_id = req.params.get("courseId")
        material_id = req.params.get("materialId")
        latest_only = req.params.get("latestOnly", "false").lower() == "true"
        
        # Build query based on provided parameters
        query = {}
        
        # Priority 1: Get by progressId (specific entry)
        if progress_id:
            query["progressId"] = progress_id
            progress_item = collection.find_one(query, {"_id": 0})
            
            if not progress_item:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Progress entry not found",
                        "message": f"Progress entry with ID {progress_id} not found"
                    }),
                    status_code=404,
                    mimetype="application/json"
                )
                
            return func.HttpResponse(
                dumps({
                    "success": True,
                    "data": progress_item
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        # Priority 2: Get entries by userId + materialId (all entries for a material)
        elif user_id and material_id:
            query["userId"] = user_id
            query["materialId"] = material_id
            
            # Sort by createdAt descending (newest first)
            progress_items = list(collection.find(query, {"_id": 0}).sort("createdAt", -1))
            
            if not progress_items:
                return func.HttpResponse(
                    json.dumps({
                        "success": True,
                        "data": [],
                        "count": 0,
                        "message": f"No progress entries found for user {user_id} and material {material_id}"
                    }),
                    status_code=200,
                    mimetype="application/json"
                )
            
            # If latestOnly flag is set, return only the most recent entry
            if latest_only:
                return func.HttpResponse(
                    dumps({
                        "success": True,
                        "data": progress_items[0],
                        "message": "Latest progress entry"
                    }),
                    status_code=200,
                    mimetype="application/json"
                )
            
            # Calculate total time spent across all entries
            total_time_spent = sum(item.get("timeSpentSeconds", 0) for item in progress_items)
            
            # Check if material is completed (any entry marked as complete)
            is_material_completed = any(item.get("isCompleted", False) for item in progress_items)
                
            return func.HttpResponse(
                dumps({
                    "success": True,
                    "data": progress_items,
                    "count": len(progress_items),
                    "totalTimeSpentSeconds": total_time_spent,
                    "isMaterialCompleted": is_material_completed
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        # Priority 3: Get all progress entries for userId + courseId
        elif user_id and course_id:
            query["userId"] = user_id
            query["courseId"] = course_id
            
            # Sort by createdAt descending (newest first)
            progress_items = list(collection.find(query, {"_id": 0}).sort("createdAt", -1))
            
            return func.HttpResponse(
                dumps({
                    "success": True,
                    "data": progress_items,
                    "count": len(progress_items)
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        # Priority 4: Get all entries for a user (optional, might be useful)
        elif user_id:
            query["userId"] = user_id
            
            # Sort by createdAt descending (newest first)
            progress_items = list(collection.find(query, {"_id": 0}).sort("createdAt", -1))
            
            return func.HttpResponse(
                dumps({
                    "success": True,
                    "data": progress_items,
                    "count": len(progress_items)
                }),
                status_code=200,
                mimetype="application/json"
            )
        
        # ==========================================
        # Priority 5: Get all entries for a course (For Mentor Dashboard)
        # ==========================================
        elif course_id:
            query["courseId"] = course_id
            
            # Sort by createdAt descending (newest first)
            progress_items = list(collection.find(query, {"_id": 0}).sort("createdAt", -1))
            
            return func.HttpResponse(
                dumps({
                    "success": True,
                    "data": progress_items,
                    "count": len(progress_items)
                }),
                status_code=200,
                mimetype="application/json"
            )

        # Invalid query parameters
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Invalid query parameters",
                    "message": "Provide one of: progressId, (userId + materialId), (userId + courseId), or userId"
                }),
                status_code=400,
                mimetype="application/json"
            )
         
    except Exception as e:
        logging.error(f"GET operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Failed to fetch progress data",
                "message": str(e)
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_post_progress(collection, req):
    """Handle POST requests to create new progress entries (journal-style)"""
    try:
        data = req.get_json()
        
        # Validate required fields
        required_fields = ["userId", "courseId", "materialId", "commitSha", "materialHash", 
                          "timeSpentSeconds", "updateText"]
        missing_fields = [field for field in required_fields if field not in data]
        
        if missing_fields:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Missing required fields",
                    "message": f"Missing required fields: {', '.join(missing_fields)}"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        # Validate data types
        if not isinstance(data.get("timeSpentSeconds"), (int, float)):
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Invalid data type",
                    "message": "timeSpentSeconds must be a number"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        if not isinstance(data.get("updateText"), str):
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Invalid data type",
                    "message": "updateText must be a string"
                }),
                status_code=400,
                mimetype="application/json"
            )
            
        # Generate unique progress ID for this entry
        data["progressId"] = str(uuid.uuid4())
        
        # Set isCompleted flag (defaults to false if not provided)
        data["isCompleted"] = data.get("isCompleted", False)
        
        # Validate isCompleted is boolean
        if not isinstance(data["isCompleted"], bool):
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Invalid data type",
                    "message": "isCompleted must be a boolean (true/false)"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        # ==========================================
        # NEW: CUSTOM CREATED_AT & DEDUPLICATION
        # ==========================================
        
        # 1. Handle custom createdAt (from n8n) or default to now
        if "createdAt" in data:
            try:
                # Parse ISO string from n8n (e.g., "2023-10-27T10:00:00Z")
                parsed_date = datetime.fromisoformat(data["createdAt"].replace('Z', '+00:00'))
                data["createdAt"] = parsed_date
            except ValueError:
                return func.HttpResponse(
                    json.dumps({
                        "success": False, 
                        "error": "Invalid date format", 
                        "message": "createdAt must be ISO 8601 format"
                    }),
                    status_code=400, mimetype="application/json"
                )
        else:
            data["createdAt"] = datetime.now(timezone.utc)

        # 2. Deduplication Check
        # If an entry with the exact same user, material, and timestamp exists, skip it.
         # 2. Deduplication Check
        existing_entry = collection.find_one({
            "userId": data["userId"],
            "materialId": data["materialId"],
            "createdAt": data["createdAt"]
        })
        
        if existing_entry:
            existing_entry.pop("_id", None)
            return func.HttpResponse(
                dumps({
                    "success": False,
                    "error": "Duplicate Entry",
                    "message": "Progress entry rejected: Another message exists for this material at the exact same creation time.",
                    "data": existing_entry
                }),
                status_code=409, # 409 Conflict
                mimetype="application/json"
            )
        # ==========================================

        # Insert into database
        collection.insert_one(data)
        
        # Remove MongoDB _id field for response
        if "_id" in data:
            data.pop("_id", None)
        
        return func.HttpResponse(
            dumps({
                "success": True,
                "message": "Progress entry created",
                "data": data
            }),
            status_code=201,
            mimetype="application/json"
        )
        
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
    except Exception as e:
        logging.error(f"POST operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Failed to create progress entry",
                "message": str(e)
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_put_progress(collection, progress_id, req):
    """Handle PUT requests to update existing progress entries"""
    try:
        if not progress_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Missing progress ID",
                    "message": "Progress ID is required for update"
                }),
                status_code=400,
                mimetype="application/json"
            )
            
        data = req.get_json()
        
        # Check if record exists
        existing = collection.find_one({"progressId": progress_id})
        if not existing:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Progress entry not found",
                    "message": f"Progress entry with ID {progress_id} not found"
                }),
                status_code=404,
                mimetype="application/json"
            )
        
        # Build update document with only allowed fields
        # Users can update: timeSpentSeconds, updateText, isCompleted
        allowed_fields = ["timeSpentSeconds", "updateText", "isCompleted"]
        update_data = {}
        
        for field in allowed_fields:
            if field in data:
                update_data[field] = data[field]
        
        if not update_data:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "No valid fields to update",
                    "message": f"Provide at least one of: {', '.join(allowed_fields)}"
                }),
                status_code=400,
                mimetype="application/json"
            )
        
        # Add updatedAt timestamp
        update_data["updatedAt"] = datetime.now(timezone.utc)
        
        # Update the record
        result = collection.update_one(
            {"progressId": progress_id},
            {"$set": update_data}
        )
        
        if result.modified_count > 0 or result.matched_count > 0:
            # Get updated record
            updated = collection.find_one({"progressId": progress_id}, {"_id": 0})
            return func.HttpResponse(
                dumps({
                    "success": True,
                    "message": "Progress entry updated",
                    "data": updated
                }),
                status_code=200,
                mimetype="application/json"
            )
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Update failed",
                    "message": "Progress entry could not be updated"
                }),
                status_code=500,
                mimetype="application/json"
            )
            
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
    except Exception as e:
        logging.error(f"PUT operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Failed to update progress entry",
                "message": str(e)
            }),
            status_code=500,
            mimetype="application/json"
        )

def handle_delete_progress(collection, progress_id):
    """Handle DELETE requests to remove progress entries"""
    try:
        if not progress_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Missing progress ID",
                    "message": "Progress ID is required for deletion"
                }),
                status_code=400,
                mimetype="application/json"
            )
            
        # Check if record exists
        existing = collection.find_one({"progressId": progress_id})
        if not existing:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Progress entry not found",
                    "message": f"Progress entry with ID {progress_id} not found"
                }),
                status_code=404,
                mimetype="application/json"
            )
            
        # Delete the record
        result = collection.delete_one({"progressId": progress_id})
        
        if result.deleted_count > 0:
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "message": f"Progress entry {progress_id} deleted successfully"
                }),
                status_code=200,
                mimetype="application/json"
            )
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Delete operation failed",
                    "message": "Progress entry could not be deleted"
                }),
                status_code=500,
                mimetype="application/json"
            )
            
    except Exception as e:
        logging.error(f"DELETE operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Failed to delete progress entry",
                "message": str(e)
            }),
            status_code=500,
            mimetype="application/json"
        )


def handle_slack_sync(collection, req):
    """Handles bulk progress syncing from Slack via n8n"""
    try:
        data = req.get_json()
        email = data.get("email")
        course_id = data.get("courseId")
        message_ts = data.get("messageTs") # Slack timestamp, e.g., "1738234567.123456"
        updates = data.get("updates", [])

        if not all([email, course_id, message_ts, updates]):
            return func.HttpResponse(json.dumps({"error": "Missing required fields"}), status_code=400)

        # 1. Get User ID from Users table
        user_coll = get_collection("USER_DB_NAME", "USER_COLLECTION_NAME")
        user = user_coll.find_one({"email": email})
        if not user:
            return func.HttpResponse(json.dumps({"error": f"User {email} not found"}), status_code=404)
        
        user_id = user["userId"]

        # 2. Convert Slack timestamp to UTC datetime
        slack_dt = datetime.fromtimestamp(float(message_ts), tz=timezone.utc)

        # 3. Get Commit SHA and Material Hashes from Azure Blob Storage
        latest_ptr = get_blob_content_json(f"manifests/{course_id}/latest.json")
        commit_sha = latest_ptr.get("latestCommitSha") if latest_ptr else "unknown_commit"
        
        manifest = get_blob_content_json(f"manifests/{course_id}/{commit_sha}.json")
        hash_map = {}
        if manifest:
            for ch in manifest.get("chapters", []):
                for mat in ch.get("materials", []):
                    # Map materialId to its hash
                    hash_map[mat["materialId"]] = mat.get("hash", "slack_sync_hash")

        # 4. Process Updates and Dedupe
        inserted_count = 0
        for upd in updates:
            mat_id = upd["materialId"]
            
            # DEDUPE CHECK: Does this exact update already exist?
            existing = collection.find_one({
                "userId": user_id,
                "materialId": mat_id,
                "createdAt": slack_dt
            })
            
            if existing:
                continue # Skip duplicate

            # Combine text if there are multiple matches for the same material
            combined_text = "\n".join([u["updateText"] for u in upd["allMatches"]])

            new_entry = {
                "progressId": str(uuid.uuid4()),
                "userId": user_id,
                "courseId": course_id,
                "chapterId": upd["materialDetails"]["chapterId"],
                "materialId": mat_id,
                "commitSha": commit_sha,
                "materialHash": hash_map.get(mat_id, "slack_sync_hash"),
                "timeSpentSeconds": 1800, # Default 30 mins
                "updateText": combined_text,
                "isCompleted": False, # Set to false as requested
                "createdAt": slack_dt, # Set to Slack message time as requested
                "source": "slack"
            }
            collection.insert_one(new_entry)
            inserted_count += 1

        return func.HttpResponse(
            json.dumps({"success": True, "inserted": inserted_count, "message": "Sync complete"}),
            status_code=200,
            mimetype="application/json"
        )

    except Exception as e:
        logging.error(f"Slack sync failed: {str(e)}")
        return func.HttpResponse(json.dumps({"error": str(e)}), status_code=500)

def progress_api(req: func.HttpRequest) -> func.HttpResponse:
    """Main entry point for the progress API"""
    logging.info('Progress API function processed a request.')
    
    # Get database collection
    collection = get_collection("COURSE_DB_NAME", "PROGRESS_COLLECTION_NAME")
    if collection is None:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database connection failed",
                "message": "Unable to connect to progress collection"
            }),
            status_code=500,
            mimetype="application/json"
        )
        
    method = req.method.upper()
    progress_id = req.route_params.get("id")
    
    # Route to appropriate handler
    if method == "GET":
        return handle_get_progress(collection, req)
        
    elif method == "POST":
        if progress_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Invalid request",
                    "message": "POST should not include progress ID in route"
                }),
                status_code=400,
                mimetype="application/json"
            )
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
        return handle_post_progress(collection, req)
        
    elif method == "PUT":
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
        return handle_put_progress(collection, progress_id, req)
        
    elif method == "DELETE":
        return handle_delete_progress(collection, progress_id)
        
    # Unsupported method
    return func.HttpResponse(
        json.dumps({
            "success": False,
            "error": "Method not allowed",
            "message": f"HTTP method {method} is not supported"
        }),
        status_code=405,
        mimetype="application/json"
    )