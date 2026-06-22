from flask import session

from backend.models.chat_model import ChatModel


def get_user_history():
    user_id = session.get("user_id")
    history = ChatModel.get_history_for_user(user_id=user_id, limit=100)
    return {"success": True, "data": history}, 200
