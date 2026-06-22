from flask import session

from backend.models.chat_model import ChatModel


def get_dashboard_stats():
    user_id = session.get("user_id")
    stats = ChatModel.get_stats_for_user(user_id)
    return {"success": True, "data": stats}, 200
