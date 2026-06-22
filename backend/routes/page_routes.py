from flask import Blueprint, redirect, render_template, session, url_for
from datetime import datetime


pages_bp = Blueprint("pages_bp", __name__)


def _is_logged_in():
    return "user_id" in session


@pages_bp.get("/")
def home():
    if _is_logged_in():
        return redirect(url_for("pages_bp.dashboard_page"))
    return render_template("landing.html")


@pages_bp.get("/login")
def login_page():
    if _is_logged_in():
        return redirect(url_for("pages_bp.dashboard_page"))
    return render_template("login.html")


@pages_bp.get("/dashboard")
def dashboard_page():
    if not _is_logged_in():
        return redirect(url_for("pages_bp.home"))
    return render_template("dashboard.html", user_name=session.get("user_name", "User"))


@pages_bp.get("/chat")
def chat_page():
    if not _is_logged_in():
        return redirect(url_for("pages_bp.home"))
    return render_template("chat.html", user_name=session.get("user_name", "User"))


@pages_bp.get("/history-page")
def history_page():
    if not _is_logged_in():
        return redirect(url_for("pages_bp.home"))
    return render_template("history.html", user_name=session.get("user_name", "User"))


@pages_bp.get("/profile")
@pages_bp.get("/profile/")
@pages_bp.get("/profile-page")
def profile_page():
    """
    User profile page with settings and security options.
    Displays user information, activity, and account management features.
    """
    if not _is_logged_in():
        return redirect(url_for("pages_bp.home"))
    
    user_name = session.get("user_name", "User")
    email = session.get("email", "user@example.com")
    joined_date = session.get("joined_date", "January 01, 2024")
    
    return render_template(
        "profile.html",
        user_name=user_name,
        email=email,
        joined_date=joined_date
    )
