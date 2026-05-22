"""
student_timeline.py
────────────────────
Main logic for the student timeline API.
Returns a unified chronological timeline merging platform progress entries
and Slack/platform daily standup updates from studentUpdates collection.

Called by student_timeline_api/__init__.py — follows the same pattern
as progress.py / progress_api/__init__.py.
"""

import os
import sys
import json
import logging
import azure.functions as func
from datetime import datetime, timezone
from bson.json_util import dumps

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), ".")))
from db import get_database


def student_timeline_api(req: func.HttpRequest) -> func.HttpResponse:
    """
    Main entry point for the student timeline API.

    GET /api/student_timeline
    Query params:
        userId   (required) — platform userId
        courseId (optional) — filter by course; returns all courses if omitted
        limit    (optional) — max total items to return (default: 50)
        type     (optional) — "progress" | "standup" | "all" (default: "all")

    Response:
        {
            "success": true,
            "userId": "...",
            "courseId": "...",
            "count": 12,
            "data": [
                {
                    "type": "standup",
                    "source": "slack",
                    "date": "2026-04-17",
                    "messageText": "Did TypeScript quiz...",
                    "chapterId": "ch07",
                    "chapterTitle": "TypeScript",
                    "courseId": "fullstack-2025",
                    "createdAt": "..."
                },
                {
                    "type": "progress",
                    "source": "platform",
                    "date": "2026-04-16",
                    "materialId": "mat07-02",
                    "chapterId": "ch07",
                    "timeSpentSeconds": 3600,
                    "updateText": "Completed interfaces section",
                    "isCompleted": true,
                    "courseId": "fullstack-2025",
                    "createdAt": "..."
                }
            ]
        }
    """
    logging.info("student_timeline_api triggered")

    # ── 1. Parse query params ─────────────────────────────────────────────────
    user_id     = req.params.get("userId")
    course_id   = req.params.get("courseId")       # optional filter
    limit       = int(req.params.get("limit", 50))
    type_filter = req.params.get("type", "all")    # "progress" | "standup" | "all"

    if not user_id:
        return _error("Missing required query parameter: userId", 400)

    if type_filter not in ("progress", "standup", "all"):
        return _error("Invalid type parameter. Use: progress | standup | all", 400)

    # ── 2. Connect to coursedb ────────────────────────────────────────────────
    course_db = get_database("COURSE_DB_NAME")
    if course_db is None:
        return _error("Database connection failed", 500)

    # ── 3. Fetch progress entries (platform activity) ─────────────────────────
    progress_items = []

    if type_filter in ("progress", "all"):
        try:
            progress_query = {"userId": user_id}
            if course_id:
                progress_query["courseId"] = course_id

            raw_progress = list(
                course_db["progress"]
                .find(progress_query, {"_id": 0})
                .sort("createdAt", -1)
                .limit(limit)
            )

            # Normalize to unified timeline shape
            for item in raw_progress:
                progress_items.append({
                    "type":             "progress",
                    "source":           "platform",
                    "date":             _extract_date(item.get("createdAt")),
                    "materialId":       item.get("materialId"),
                    "chapterId":        item.get("chapterId"),
                    "courseId":         item.get("courseId"),
                    "timeSpentSeconds": item.get("timeSpentSeconds", 0),
                    "updateText":       item.get("updateText", ""),
                    "isCompleted":      item.get("isCompleted", False),
                    "progressId":       item.get("progressId"),
                    "createdAt":        item.get("createdAt"),
                })

            logging.info(f"Fetched {len(progress_items)} progress entries for userId={user_id}")

        except Exception as e:
            # Non-fatal — return standup entries even if progress fetch fails
            logging.error(f"Failed to fetch progress entries: {e}")

    # ── 4. Fetch standup entries (Slack + future platform standups) ───────────
    standup_items = []

    if type_filter in ("standup", "all"):
        try:
            standup_query = {"userId": user_id}
            if course_id:
                standup_query["courseId"] = course_id

            # Note: sort() on non-indexed fields fails in Cosmos DB.
            # Fetch all matching docs and sort in Python instead.
            raw_standups = list(
                course_db["studentUpdates"]
                .find(standup_query, {"_id": 0})
            )
            raw_standups.sort(
                key=lambda x: _sort_key(x.get("createdAt")),
                reverse=True
            )
            raw_standups = raw_standups[:limit]

            # Normalize to unified timeline shape.
            # source field distinguishes "slack" vs "platform" submissions.
            for item in raw_standups:
                standup_items.append({
                    "type":         "standup",
                    "source":       item.get("source", "slack"),
                    "date":         item.get("date") or _extract_date(item.get("createdAt")),
                    "messageText":  item.get("messageText", ""),
                    "chapterId":    item.get("chapterId"),
                    "chapterTitle": item.get("chapterTitle"),
                    "courseId":     item.get("courseId"),
                    "messageTs":    item.get("messageTs"),
                    "createdAt":    item.get("createdAt"),
                })

            logging.info(f"Fetched {len(standup_items)} standup entries for userId={user_id}")

        except Exception as e:
            # Non-fatal — return progress entries even if standup fetch fails
            logging.error(f"Failed to fetch standup entries: {e}")

    # ── 5. Merge and sort chronologically ─────────────────────────────────────
    # Both lists are pre-sorted descending, but we re-sort after merge
    # to correctly interleave entries from both sources by timestamp.
    all_items = progress_items + standup_items
    all_items.sort(key=lambda x: _sort_key(x.get("createdAt")), reverse=True)

    # Apply global limit after merge
    all_items = all_items[:limit]

    logging.info(
        f"Timeline for userId={user_id}: "
        f"{len(progress_items)} progress + {len(standup_items)} standups "
        f"= {len(all_items)} total (limit={limit})"
    )

    return func.HttpResponse(
        dumps({
            "success":  True,
            "userId":   user_id,
            "courseId": course_id,
            "count":    len(all_items),
            "data":     all_items,
        }),
        status_code=200,
        mimetype="application/json",
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _extract_date(created_at) -> str:
    """
    Extract a YYYY-MM-DD string from a createdAt value.
    Handles both datetime objects and Cosmos DB {"$date": timestamp} dicts.
    Returns empty string if the value cannot be parsed.
    """
    if not created_at:
        return ""
    try:
        if isinstance(created_at, datetime):
            return created_at.strftime("%Y-%m-%d")
        if isinstance(created_at, dict) and "$date" in created_at:
            # Cosmos DB stores timestamps as milliseconds
            ts_ms = created_at["$date"]
            return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        pass
    return ""


def _sort_key(created_at) -> float:
    """
    Return a numeric sort key from a createdAt value.
    Falls back to 0 so items without a timestamp sort to the bottom.
    """
    if not created_at:
        return 0
    try:
        if isinstance(created_at, datetime):
            return created_at.timestamp()
        if isinstance(created_at, dict) and "$date" in created_at:
            return created_at["$date"] / 1000
    except Exception:
        pass
    return 0


def _error(message: str, status: int) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps({"success": False, "error": message}),
        status_code=status,
        mimetype="application/json",
    )