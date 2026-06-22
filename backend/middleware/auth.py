from functools import wraps
from flask import jsonify, session


def login_required_api(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"success": False, "message": "Authentication required"}), 401
        return func(*args, **kwargs)

    return wrapper


def get_logged_in_user_id():
    return session.get("user_id")
