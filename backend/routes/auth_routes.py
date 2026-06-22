from flask import Blueprint, jsonify, request

from backend.controllers.auth_controller import login_user, logout_user, signup_user


auth_bp = Blueprint("auth_bp", __name__)


@auth_bp.post("/signup")
def signup():
    payload = request.get_json(silent=True) or {}
    body, status = signup_user(payload)
    return jsonify(body), status


@auth_bp.post("/login")
def login():
    payload = request.get_json(silent=True) or {}
    body, status = login_user(payload)
    return jsonify(body), status


@auth_bp.post("/logout")
def logout():
    body, status = logout_user()
    return jsonify(body), status
