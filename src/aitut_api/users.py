import azure.functions as func
import sys, os, json, datetime, logging, uuid, re
from datetime import datetime, timezone, timedelta
import pymongo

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

_cached_user_count = None
_last_count_fetch = None
CACHE_TTL_SECONDS = 300  # Cache the count for 5 minutes

# ------------------------------------------------------------
# 🔥 GLOBAL JSON SERIALIZER (SAFE)
# ------------------------------------------------------------
def json_serializer(obj):
    if isinstance(obj, datetime):
        return obj.isoformat()
    try:
        return str(obj)
    except:
        return None


# ------------------------------------------------------------
# 📊 STATS CALCULATION HELPER
# ------------------------------------------------------------
def calculate_user_stats(progress_list):
    if not progress_list:
        # Default labels for empty state (Last 7 days ending today)
        now = datetime.now(timezone.utc)
        empty_labels = [(now - timedelta(days=i)).strftime("%a") for i in range(6, -1, -1)]
        return {
            "streak": 0,
            "weeklyActivity": [0] * 7,
            "weeklyLabels": empty_labels, # Send labels to frontend
            "totalMinutes": 0,
            "lastActive": None
        }

    activity_dates = set()
    rolling_week_activity = [0] * 7 
    total_seconds = 0
    
    now_utc = datetime.now(timezone.utc)
    today_date = now_utc.date()
    start_date = today_date - timedelta(days=6)

    # Generate labels for the return object (e.g., ["Thu", "Fri", ... "Wed"])
    week_labels = []
    for i in range(7):
        d = start_date + timedelta(days=i)
        week_labels.append(d.strftime("%a"))

    last_active_dt = None

    for p in progress_list:
        created_at = p.get("createdAt")
        if isinstance(created_at, str):
            try:
                dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
            except:
                continue
        elif isinstance(created_at, datetime):
            dt = created_at
        else:
            continue

        if last_active_dt is None or dt > last_active_dt:
            last_active_dt = dt

        date_obj = dt.date()
        activity_dates.add(date_obj)
        
        seconds = p.get("timeSpentSeconds", 0)
        total_seconds += seconds

        if start_date <= date_obj <= today_date:
            day_index = (date_obj - start_date).days
            if 0 <= day_index <= 6:
                rolling_week_activity[day_index] += round(seconds / 60)

    # Streak Logic (Standard)
    sorted_dates = sorted(list(activity_dates), reverse=True)
    streak = 0
    if sorted_dates:
        latest_date = sorted_dates[0]
        if latest_date == today_date:
            streak = 1
            check_date = today_date - timedelta(days=1)
        elif latest_date == (today_date - timedelta(days=1)):
            streak = 1
            check_date = today_date - timedelta(days=2)
        else:
            streak = 0 
            check_date = None

        if streak > 0:
            for d in sorted_dates:
                if d == latest_date: continue 
                if d == check_date:
                    streak += 1
                    check_date = check_date - timedelta(days=1)
                else:
                    break

    return {
        "streak": streak,
        "weeklyActivity": rolling_week_activity,
        "weeklyLabels": week_labels, # <--- NEW FIELD
        "totalMinutes": round(total_seconds / 60),
        "lastActive": last_active_dt
    }

# ------------------------------------------------------------
# 🆕 CIRCLE LOGIC (runs ONLY when ?circleId=... is present)
# ------------------------------------------------------------
def handle_circle_users(collection, req):
    """Handles fetching users by circleId with REAL calculated stats."""

    circle_id = req.params.get("circleId")
    if not circle_id:
        return None  # not a circle request

    include_latest_progress = req.params.get("includeLatestProgress", "false").lower() == "true"
    include_mentors = req.params.get("includeMentors", "false").lower() == "true"

    members_coll_name = os.getenv("CIRCLE_MEMBERS_COLLECTION_NAME", "circleMembers")
    db = collection.database
    members_coll = db[members_coll_name]

    # Query circle members
    member_query = {"circleId": circle_id}
    if not include_mentors:
        member_query["role"] = {"$ne": "mentor"}

    members_list = list(members_coll.find(member_query))

    if not members_list:
        return func.HttpResponse(
            json.dumps({"success": True, "data": [], "count": 0}, default=json_serializer),
            status_code=200,
            mimetype="application/json"
        )

    target_user_ids = [m["userId"] for m in members_list]
    user_roles = {m["userId"]: m.get("role", "member") for m in members_list}

    # Fetch user objects
    users = list(collection.find(
        {"userId": {"$in": target_user_ids}}, 
        {
            "_id": 0, 
            "userId": 1, 
            "profile": 1, 
            "profilePictureUrl": 1, 
            "streak": 1,
            "lastLogin": 1
        }
    ))

    # Add progress if requested
    if include_latest_progress:
        progress_db = get_collection("COURSE_DB_NAME", "PROGRESS_COLLECTION_NAME").database
        progress_coll_name = os.getenv("PROGRESS_COLLECTION_NAME", "progress")
        progress_coll = progress_db[progress_coll_name]

        # 🚀 OPTIMIZATION: Fetch ALL progress for these users in one query
        # We need history to calculate streaks, not just the latest entry
        all_progress = list(progress_coll.find(
            {"userId": {"$in": target_user_ids}},
            {
                "_id": 0, 
                "userId": 1, 
                "createdAt": 1, 
                "timeSpentSeconds": 1, 
                "percentComplete": 1,
                "isCompleted": 1, 
                # Keep titles for the "Current Lesson" display
                "chapterId": 1, 
                "materialId": 1, 
                "materialTitle": 1, 
                "lessonTitle": 1,
                "courseId": 1
            }
        ))
        # Group progress by userId
        progress_by_user = {}
        for p in all_progress:
            uid = p["userId"]
            if uid not in progress_by_user:
                progress_by_user[uid] = []
            progress_by_user[uid].append(p)

        for user in users:
            uid = user.get("userId")
            user["circleRole"] = user_roles.get(uid)

            user_history = progress_by_user.get(uid, [])
            
            # 1. Calculate Real Stats (Streak, Weekly Activity)
            stats = calculate_user_stats(user_history)
            user["streak"] = stats["streak"]
            user["weeklyActivity"] = stats["weeklyActivity"] 
            user["weeklyLabels"] = stats["weeklyLabels"]
            user["totalStudyMinutes"] = stats["totalMinutes"]
            
            # Create a list of unique material IDs this specific user has finished
            # ✅ NEW FIXED CODE
            completed_ids = set()
            for p in user_history:
                # Check if materialId exists AND if it is marked as completed
                if p.get("materialId") and (
                    p.get("isCompleted") is True or 
                    p.get("percentComplete", 0) >= 100
                ):
                    completed_ids.add(p["materialId"])

            user["completedMaterialIds"] = list(completed_ids)
            

            # 2. Determine Latest Progress Entry (for "Current Lesson" display)
            if user_history:
                # Sort by createdAt desc
                user_history.sort(key=lambda x: x.get("createdAt", ""), reverse=True)
                latest_entry = user_history[0]
                user["latestProgress"] = latest_entry
                
                # Ensure lastActive reflects the actual latest progress time
                if stats["lastActive"]:
                    user["profile"]["lastActive"] = stats["lastActive"]
            else:
                user["latestProgress"] = {}

    return func.HttpResponse(
        json.dumps({
            "success": True,
            "data": users,
            "count": len(users),
            "circleId": circle_id
        }, default=json_serializer),
        status_code=200,
        mimetype="application/json"
    )


# ------------------------------------------------------------
# 🔐 GET / PUT / DELETE / POST (preserved)
# ------------------------------------------------------------
def handle_get_users(collection, user_id=None, email=None, req=None):
    """Senior dev's original logic — with circle pre-check performed externally."""
    try:
        # Run circle logic first if a request object is provided
        if req is not None:
            circle_response = handle_circle_users(collection, req)
            if circle_response:
                return circle_response  # early return when circleId provided

        # ADDED: Handle the count request with in-memory caching
            if req.params.get("action") == "count":
                global _cached_user_count, _last_count_fetch
                now = datetime.now(timezone.utc)
                
                # If cache is empty or expired, hit the database
                if _cached_user_count is None or _last_count_fetch is None or not isinstance(_cached_user_count, dict) or (now - _last_count_fetch).total_seconds() > CACHE_TTL_SECONDS:
                    
                    try:
                        db = collection.database
                        credit_coll = db["credit_transactions"]
                        user_coll_name = collection.name # Dynamically get the users collection name

                        # --- FILTER LOGIC ---
                        base_filter = {
                            # Exclude test users (emails ending in @example.com)
                            "email": {"$not": {"$regex": "@example\.com$", "$options": "i"}}
                            
                            # ---------------------------------------------------------
                            # TODO: Uncomment this after AIDA launch when we have 
                            # enough pure AIDA users to show off!
                            # ---------------------------------------------------------
                            # "appId": "AIDA"
                        }
                    
                        # 1. TOTAL USERS (counts all registered users)
                        total = collection.count_documents(base_filter)
                        
                        # 2. HELPER FOR DAU, WAU, MAU (Using credit_transactions)
                        def get_active_count(days):
                            time_ago = now - timedelta(days=days)
                            time_ago_str = time_ago.isoformat()
                            
                            pipeline = [
                                # Step 1: Get transactions in the time window
                                {"$match": {
                                    "$or": [
                                        {"transactionDate": {"$gte": time_ago_str}},
                                        {"transactionDate": {"$gte": time_ago}}
                                    ]
                                }},
                                # Step 2: Group by userId (Unique users only)
                                {"$group": {"_id": "$userId"}},
                                # Step 3: Join with users collection to check emails
                                {"$lookup": {
                                    "from": user_coll_name,
                                    "localField": "_id",
                                    "foreignField": "userId",
                                    "as": "user_info"
                                }},
                                {"$unwind": "$user_info"},
                                # Step 4: Apply your base_filter to exclude test emails
                                {"$match": {
                                    "user_info.email": base_filter["email"]
                                    
                                    # TODO: When you uncomment appId above, uncomment this too!
                                    # "user_info.appId": "AIDA" 
                                }},
                                # Step 5: Count them
                                {"$count": "active_users"}
                            ]
                            
                            res = list(credit_coll.aggregate(pipeline))
                            return res[0]["active_users"] if res else 0

                        # 3. Calculate DAU (1 day), WAU (7 days), MAU (30 days)
                        dau = get_active_count(1)
                        wau = get_active_count(7)
                        mau = get_active_count(30)
                        
                        _cached_user_count = {
                            "total": total,
                            "dau": dau,
                            "wau": wau,
                            "mau": mau
                        }
                        _last_count_fetch = now

                    except Exception as e:
                        logging.error(f"Error fetching active user count: {e}")
                        if _cached_user_count is None:
                            _cached_user_count = {"total": 0, "dau": 0, "wau": 0, "mau": 0}
                
                return func.HttpResponse(
                    json.dumps({"success": True, "data": _cached_user_count}),
                    status_code=200,
                    mimetype="application/json"
                )
        
        # Build the query based on provided parameters
        query = {}
        if user_id:
            query = {"userId": user_id}
        elif email:
            query = {"email": email}
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Neither user_id nor email provided",
                    "message": "Either user id or email must be provided"
                }),
                status_code=500,
                mimetype="application/json"
            )

        user = collection.find_one(query)
        if not user:
            error_key = "ID" if user_id else "email"
            error_val = user_id if user_id else email
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "User not found",
                    "message": f"User with {error_key} {error_val} not found"
                }),
                status_code=404,
                mimetype="application/json"
            )

        # Pop internal ID and robustly format dates
        user.pop('_id', None)
        if 'joinDate' in user and isinstance(user['joinDate'], datetime):
            user['joinDate'] = user['joinDate'].isoformat()
        if 'profile' in user and 'lastActive' in user['profile'] and isinstance(user['profile']['lastActive'], datetime):
            user['profile']['lastActive'] = user['profile']['lastActive'].isoformat()

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "data": user
            }),
            status_code=200,
            mimetype="application/json"
        )

    except Exception as e:
        logging.error(f"GET operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database operation failed",
                "message": "An unexpected error occurred. Please try again later."
            }),
            status_code=500,
            mimetype="application/json"
        )


def handle_put_user(collection, user_id, req_body):
    """Handle PUT requests - update user"""
    try:
        # ADDED: Check if an email was passed in the body to identify the user
        target_email = req_body.get("email") if req_body else None

        if not user_id and not target_email:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Missing identifier",
                    "message": "User ID or email is required for update operation"
                }),
                status_code=400,
                mimetype="application/json"
            )

        # Check if user exists using either user_id OR email
        query = {"userId": user_id} if user_id else {"email": target_email}
        existing_user = collection.find_one(query)
        
        if not existing_user:
            identifier_used = user_id if user_id else target_email
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "User not found",
                    "message": f"User with identifier {identifier_used} not found"
                }),
                status_code=404,
                mimetype="application/json"
            )
        
        # ADDED: If we found the user via email, grab their user_id so the rest of the code works perfectly
        if not user_id:
            user_id = existing_user.get("userId")

        # ADDED: Fast-track for activity pings
        if req_body.get("action") == "ping":
            collection.update_one(
                {"userId": user_id},
                {"$set": {"profile.lastActive": datetime.now(timezone.utc)}}
            )
            return func.HttpResponse(
                json.dumps({"success": True, "message": "Activity recorded"}),
                status_code=200,
                mimetype="application/json"
            )

        # Prepare update data (only include fields that are provided)
        update_data = {}

        if "email" in req_body and req_body.get("action") != "ping":
            if "@" not in req_body["email"] or "." not in req_body["email"]:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Invalid email format",
                        "message": "Please provide a valid email address"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )

            # ADDED check: if another user has the same email
            email_check = collection.find_one({
                "email": req_body["email"],
                "userId": {"$ne": user_id}
            })
            if email_check:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Email already exists",
                        "message": "A user with this email already exists"
                    }),
                    status_code=409,
                    mimetype="application/json"
                )
            update_data["email"] = req_body["email"]

        if "preferredLanguage" in req_body:
            update_data["preferredLanguage"] = req_body["preferredLanguage"]

        if "name" in req_body:
            # validate name field
            name = req_body["name"]
            if not name or not name.strip():
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Invalid name",
                        "message": "Name cannot be empty"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )

            # check for min length
            name = name.strip()
            if len(name) < 2:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Invalid name",
                        "message": "Name must be at least 2 characters long"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )

            # Check if name contains only valid characters for names
            # Allow letters, spaces, hyphens, apostrophes, and periods
            if not re.match(r"^[a-zA-ZÀ-ÿ\s\-'.]+$", name):
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Invalid name",
                        "message": "Name can only contain letters, spaces, hyphens, apostrophes, and periods"
                    }),
                    status_code=400,
                    mimetype="application/json"
                )

            update_data["profile.name"] = req_body["name"]

        if "microsoftUserId" in req_body:
            update_data["microsoftUserId"] = req_body["microsoftUserId"]

        if "googleUserId" in req_body:
            update_data["googleUserId"] = req_body["googleUserId"]

        if "authProvider" in req_body:
            update_data["authProvider"] = req_body["authProvider"]

        if "profilePictureUrl" in req_body:
            update_data["profilePictureUrl"] = req_body["profilePictureUrl"]

        if "lastLogin" in req_body:
            update_data["lastLogin"] = req_body["lastLogin"]

        # Always update lastActive
        update_data["profile.lastActive"] = datetime.now(timezone.utc)

        if not update_data:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "No valid fields to update",
                    "message": "Please provide at least one valid field to update"
                }),
                status_code=400,
                mimetype="application/json"
            )

        # Update user
        result = collection.update_one(
            {"userId": user_id},
            {"$set": update_data}
        )

        if result.modified_count > 0:
            # Get updated user
            updated_user = collection.find_one({"userId": user_id})
            updated_user.pop('_id', None)
            if 'joinDate' in updated_user and isinstance(updated_user['joinDate'], datetime):
                updated_user['joinDate'] = updated_user['joinDate'].isoformat()
            if 'profile' in updated_user and 'lastActive' in updated_user['profile'] and isinstance(updated_user['profile']['lastActive'], datetime):
                updated_user['profile']['lastActive'] = updated_user['profile']['lastActive'].isoformat()

            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "message": "User updated successfully",
                    "data": updated_user
                }),
                status_code=200,
                mimetype="application/json"
            )
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "message": "No changes made - data was already up to date"
                }),
                status_code=200,
                mimetype="application/json"
            )

    except Exception as e:
        logging.error(f"PUT operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database operation failed",
                "message": "An unexpected error occurred. Please try again later."
            }),
            status_code=500,
            mimetype="application/json"
        )


def handle_delete_user(collection, user_id):
    """Handle DELETE requests - delete user"""
    try:
        if not user_id:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Missing user ID",
                    "message": "User ID is required for delete operation"
                }),
                status_code=400,
                mimetype="application/json"
            )

        # Check if user exists
        existing_user = collection.find_one({"userId": user_id})
        if not existing_user:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "User not found",
                    "message": f"User with ID {user_id} not found"
                }),
                status_code=404,
                mimetype="application/json"
            )

        # Delete user
        result = collection.delete_one({"userId": user_id})

        if result.deleted_count > 0:
            return func.HttpResponse(
                json.dumps({
                    "success": True,
                    "message": f"User {user_id} deleted successfully"
                }),
                status_code=200,
                mimetype="application/json"
            )
        else:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "Delete operation failed",
                    "message": "User could not be deleted"
                }),
                status_code=500,
                mimetype="application/json"
            )

    except Exception as e:
        logging.error(f"DELETE operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database operation failed",
                "message": "An unexpected error occurred. Please try again later."
            }),
            status_code=500,
            mimetype="application/json"
        )


def handle_post_user(collection, req_body):
    """Handle POST requests - create user (moved from main function)"""
    # required fields
    email = req_body.get("email")
    language = req_body.get("preferredLanguage", "en") # Default to 'en'
    
    # Default name to email prefix if not provided (useful for Slack syncs)
    name = req_body.get("name")
    if email and not name:
        name = email.split('@')[0]

    # NEW: Catch the app ID (e.g., "AIDA" or "AITutor")
    app_id = req_body.get("appId", "AITutor") # Default to AITutor if not provided
    
    # NEW: Catch circleId to automatically assign user to a circle upon creation
    circle_id = req_body.get("circleId")

    # check for missing required fields
    if not email:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Missing required fields",
                "message": "Missing required field: email"
            }),
            status_code=400,
            mimetype="application/json"
        )

    # Email validation
    if "@" not in email or "." not in email:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Invalid email format",
                "message": "Please provide a valid email address"
            }),
            status_code=400,
            mimetype="application/json"
        )
    # OAuth fields
    microsoft_user_id = req_body.get("microsoftUserId")
    google_user_id = req_body.get("googleUserId")
    auth_provider = req_body.get("authProvider")
    profile_picture_url = req_body.get("profilePictureUrl")
    last_login = req_body.get("lastLogin")

    try:
        # Generate UUID for new user
        new_user_id = str(uuid.uuid4())

        # Check if user already exists by email
        existing_user = collection.find_one({"email": email})
        if existing_user:
            return func.HttpResponse(
                json.dumps({
                    "success": False,
                    "error": "User already exists",
                    "message": "A user with this email already exists"
                }),
                status_code=409,
                mimetype="application/json"
            )

        # user model with OAuth fields
        user_doc = {
            "userId": new_user_id,
            "email": email,
            "joinDate": datetime.now(timezone.utc),
            "preferredLanguage": language,
            "role": ["student", "mentor"],
            "appId": app_id,  # Track which app the user belongs to (e.g., AIDA vs AITutor)
            "profile": {
                "name": name,
                "lastActive": datetime.now(timezone.utc)
            },

            # only include if provided
            "microsoftUserId": microsoft_user_id,  # Microsoft OAuth user ID
            "googleUserId": google_user_id,     # Google OAuth user ID
            "authProvider": auth_provider,     # "microsoft" | "google" | "both"
            "profilePictureUrl": profile_picture_url, # Profile picture from OAuth provider
            "lastLogin": last_login       # Track user activity
        }

        # insert user
        collection.insert_one(user_doc)
        
        # NEW: Add to circle if provided
        if circle_id:
            try:
                db = collection.database
                members_coll_name = os.getenv("CIRCLE_MEMBERS_COLLECTION_NAME", "circleMembers")
                members_coll = db[members_coll_name]
                
                # Check if already in circle (just in case)
                if not members_coll.find_one({"circleId": circle_id, "userId": new_user_id}):
                    members_coll.insert_one({
                        "circleId": circle_id,
                        "userId": new_user_id,
                        "role": "member",
                        "joinedAt": datetime.now(timezone.utc).isoformat()
                    })

                # Ensure the circle exists in the circles collection
                circles_coll_name = os.getenv("CIRCLES_COLLECTION_NAME", "circles")
                circles_coll = db[circles_coll_name]
                
                if not circles_coll.find_one({"circleId": circle_id}):
                    circles_coll.insert_one({
                        "circleId": circle_id,
                        "name": circle_id, # You can customize the display name here
                        "createdAt": datetime.now(timezone.utc).isoformat()
                    })
                    logging.info(f"Created new circle: {circle_id}")
                    
            except Exception as e:
                logging.error(f"Failed to add new user to circle {circle_id}: {str(e)}")

        return func.HttpResponse(
            json.dumps({
                "success": True,
                "message": "User created successfully",
                "userId": new_user_id,
                "email": email,
                "name": name,
                "preferredLanguage": language,
                "role": ["student", "mentor"],
                "joinDate": user_doc["joinDate"].isoformat()
            }),
            status_code=201,
            mimetype="application/json"
        )

    except Exception as e:
        logging.error(f"Database operation failed: {str(e)}")
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database operation failed",
                "message": "An unexpected error occurred. Please try again later."
            }),
            status_code=500,
            mimetype="application/json"
        )


# ------------------------------------------------------------
# MASTER ENTRYPOINT
# ------------------------------------------------------------
def users_api(req: func.HttpRequest) -> func.HttpResponse:
    """
    Handles user-related API requests (GET, POST, PUT, DELETE).

    Routes incoming HTTP requests to the appropriate handler function 
    based on the HTTP method and optional user ID parameter.
    """
    logging.info('Python HTTP trigger function processed a request.')

    # Get database connection
    collection = get_collection("USER_DB_NAME", "USER_COLLECTION_NAME")
    if collection is None:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Database connection failed",
                "message": "Unable to connect to user collection."
            }),
            status_code=500,
            mimetype="application/json"
        )

    method = req.method.upper()
    user_id = req.route_params.get('id')
    email_from_query = req.params.get('email')  # Get email param

    # Route to appropriate handler based on HTTP method
    if method == "GET":
        # pass req so circle logic can be checked inside handler
        return handle_get_users(collection, user_id, email_from_query, req=req)
    elif method == "POST":
        # Get request body for POST
        try:
            req_body = req.get_json()
            if not req_body:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Empty request body",
                        "message": "Request body cannot be empty"
                    }),
                    status_code=400,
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

        return handle_post_user(collection, req_body)
    elif method == "PUT":
        # Get request body for PUT
        try:
            req_body = req.get_json()
            if not req_body:
                return func.HttpResponse(
                    json.dumps({
                        "success": False,
                        "error": "Empty request body",
                        "message": "Request body cannot be empty for update operation"
                    }),
                    status_code=400,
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

        return handle_put_user(collection, user_id, req_body)
    elif method == "DELETE":
        return handle_delete_user(collection, user_id)
    else:
        return func.HttpResponse(
            json.dumps({
                "success": False,
                "error": "Method not allowed",
                "message": f"HTTP method {method} is not supported"
            }),
            status_code=405,
            mimetype="application/json"
        )