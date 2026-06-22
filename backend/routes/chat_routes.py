from flask import Blueprint, jsonify, request

from backend.controllers.chat_controller_v2 import (
    ask_question,
    get_video_cache_stats,
    get_video_progress,
    preprocess_video,
    clear_video_cache,
)
from backend.middleware.auth import login_required_api


chat_bp = Blueprint("chat_bp", __name__)


@chat_bp.post("/ask")
@login_required_api
def ask():
    payload = request.get_json(silent=True) or {}
    try:
        body, status = ask_question(payload)
        return jsonify(body), status
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@chat_bp.post("/preprocess")
@login_required_api
def preprocess():
    payload = request.get_json(silent=True) or {}
    try:
        body, status = preprocess_video(payload)
        return jsonify(body), status
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@chat_bp.post("/video_stats")
@login_required_api
def video_stats():
    payload = request.get_json(silent=True) or {}
    try:
        body, status = get_video_cache_stats(payload)
        return jsonify(body), status
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@chat_bp.post("/video_progress")
@login_required_api
def video_progress():
    payload = request.get_json(silent=True) or {}
    try:
        body, status = get_video_progress(payload)
        return jsonify(body), status
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500


@chat_bp.post("/cache/clear")
@login_required_api
def cache_clear():
    payload = request.get_json(silent=True) or {}
    try:
        body, status = clear_video_cache(payload)
        return jsonify(body), status
    except Exception as exc:
        return jsonify({"success": False, "message": str(exc)}), 500
