from flask import Blueprint, jsonify

from backend.controllers.dashboard_controller import get_dashboard_stats
from backend.middleware.auth import login_required_api


dashboard_bp = Blueprint("dashboard_bp", __name__)


@dashboard_bp.get("/dashboard/stats")
@login_required_api
def dashboard_stats():
    body, status = get_dashboard_stats()
    return jsonify(body), status
