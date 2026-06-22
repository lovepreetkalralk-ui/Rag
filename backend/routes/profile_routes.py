from datetime import datetime, timedelta, timezone

from bson import ObjectId
from flask import Blueprint, jsonify, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from backend.db import get_db
from backend.middleware.auth import login_required_api


profile_bp = Blueprint("profile_bp", __name__)


def _get_user_object_id():
    user_id = session.get("user_id")
    try:
        return ObjectId(user_id)
    except Exception:
        return None


def _build_activity_title(item):
    mode = (item.get("mode") or "ask").replace("_", " ").title()
    question = (item.get("question") or "").strip()
    if question and question.lower() not in {"ask", "summarize", "key points", "quiz", "important timestamps"}:
        return f"{mode}: {question[:80]}"
    return f"{mode} response generated"


def _compute_streak_days(chat_dates):
    if not chat_dates:
        return 0

    unique_dates = sorted(set(chat_dates), reverse=True)
    today = datetime.now(timezone.utc).date()

    # If latest activity is older than yesterday, streak is considered broken.
    if unique_dates[0] not in {today, today - timedelta(days=1)}:
        return 0

    streak = 0
    expected = unique_dates[0]
    for date_value in unique_dates:
        if date_value == expected:
            streak += 1
            expected = expected.fromordinal(expected.toordinal() - 1)
        else:
            break
    return streak


@profile_bp.get("/api/profile/stats")
@login_required_api
def profile_stats():
    db = get_db()
    user_id = session.get("user_id")

    total_chats = db.chat_history.count_documents({"user_id": user_id})
    videos_processed = len(db.chat_history.distinct("video_id", {"user_id": user_id}))

    date_cursor = db.chat_history.find(
        {"user_id": user_id},
        {"_id": 0, "created_at": 1},
    )
    chat_dates = []
    for item in date_cursor:
        created_at = item.get("created_at")
        if isinstance(created_at, datetime):
            chat_dates.append(created_at.date())

    streak_days = _compute_streak_days(chat_dates)

    return jsonify(
        {
            "total_chats": total_chats,
            "videos_processed": videos_processed,
            "streak_days": streak_days,
        }
    ), 200


@profile_bp.get("/api/profile/activity")
@login_required_api
def profile_activity():
    db = get_db()
    user_id = session.get("user_id")

    items = (
        db.chat_history.find({"user_id": user_id})
        .sort("created_at", -1)
        .limit(10)
    )

    result = []
    for item in items:
        created_at = item.get("created_at")
        if isinstance(created_at, datetime):
            timestamp = created_at.isoformat()
        else:
            timestamp = datetime.now(timezone.utc).isoformat()

        result.append(
            {
                "title": _build_activity_title(item),
                "timestamp": timestamp,
            }
        )

    return jsonify(result), 200


@profile_bp.post("/api/profile/update")
@login_required_api
def profile_update():
    db = get_db()
    payload = request.get_json(silent=True) or {}

    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip().lower()
    bio = (payload.get("bio") or "").strip()

    if not name or not email:
        return jsonify({"success": False, "message": "Name and email are required"}), 400

    user_object_id = _get_user_object_id()
    if user_object_id is None:
        return jsonify({"success": False, "message": "Invalid session user"}), 400

    existing = db.users.find_one({"email": email, "_id": {"$ne": user_object_id}})
    if existing:
        return jsonify({"success": False, "message": "Email already in use"}), 409

    db.users.update_one(
        {"_id": user_object_id},
        {"$set": {"name": name, "email": email, "bio": bio}},
    )

    session["user_name"] = name
    session["email"] = email

    return jsonify({"success": True, "message": "Profile updated successfully"}), 200


@profile_bp.post("/api/profile/change-password")
@login_required_api
def profile_change_password():
    db = get_db()
    payload = request.get_json(silent=True) or {}

    current_password = payload.get("current_password") or ""
    new_password = payload.get("new_password") or ""

    if not current_password or not new_password:
        return jsonify({"success": False, "message": "Current and new password are required"}), 400

    if len(new_password) < 8:
        return jsonify({"success": False, "message": "New password must be at least 8 characters"}), 400

    user_object_id = _get_user_object_id()
    if user_object_id is None:
        return jsonify({"success": False, "message": "Invalid session user"}), 400

    user = db.users.find_one({"_id": user_object_id})
    if not user:
        return jsonify({"success": False, "message": "User not found"}), 404

    if not check_password_hash(user.get("password_hash", ""), current_password):
        return jsonify({"success": False, "message": "Current password is incorrect"}), 401

    db.users.update_one(
        {"_id": user_object_id},
        {"$set": {"password_hash": generate_password_hash(new_password)}},
    )

    return jsonify({"success": True, "message": "Password changed successfully"}), 200


@profile_bp.get("/api/profile/sessions")
@login_required_api
def profile_sessions():
    # Single-session response for now. Replace with persistent session store when needed.
    return jsonify(
        [
            {
                "device": "Current Browser Session",
                "location": "Unknown location",
                "last_activity": datetime.now(timezone.utc).isoformat(),
                "is_current": True,
            }
        ]
    ), 200


@profile_bp.delete("/api/profile/delete")
@login_required_api
def profile_delete():
    db = get_db()
    user_id = session.get("user_id")
    user_object_id = _get_user_object_id()

    if user_object_id is None:
        return jsonify({"success": False, "message": "Invalid session user"}), 400

    db.chat_history.delete_many({"user_id": user_id})
    db.users.delete_one({"_id": user_object_id})

    session.clear()
    return jsonify({"success": True, "message": "Account deleted successfully"}), 200
