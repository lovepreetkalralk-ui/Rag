from flask import Blueprint, jsonify

from backend.controllers.history_controller import get_user_history
from backend.middleware.auth import login_required_api


history_bp = Blueprint("history_bp", __name__)


@history_bp.get("/history")
@login_required_api
def history():
    body, status = get_user_history()
    return jsonify(body), status
