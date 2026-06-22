from flask import session

from backend.models.user_model import UserModel


def signup_user(payload):
    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip()
    password = payload.get("password") or ""

    if not name or not email or not password:
        return {"success": False, "message": "Name, email, and password are required"}, 400

    if len(password) < 6:
        return {"success": False, "message": "Password must be at least 6 characters"}, 400

    user_id = UserModel.create_user(name=name, email=email, password=password)
    if not user_id:
        return {"success": False, "message": "Email already exists"}, 409

    return {"success": True, "message": "Signup successful"}, 201


def login_user(payload):
    email = (payload.get("email") or "").strip()
    password = payload.get("password") or ""

    if not email or not password:
        return {"success": False, "message": "Email and password are required"}, 400

    user = UserModel.find_by_email(email)
    if not user or not UserModel.validate_password(user, password):
        return {"success": False, "message": "Invalid email or password"}, 401

    session["user_id"] = str(user["_id"])
    session["user_name"] = user.get("name", "User")
    session["email"] = user.get("email", "")
    created_at = user.get("created_at")
    if created_at and hasattr(created_at, "strftime"):
        session["joined_date"] = created_at.strftime("%B %d, %Y")
    return {"success": True, "message": "Login successful"}, 200


def logout_user():
    session.clear()
    return {"success": True, "message": "Logout successful"}, 200
