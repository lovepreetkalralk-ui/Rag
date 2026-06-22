from datetime import datetime, timezone
from werkzeug.security import check_password_hash, generate_password_hash
from pymongo.errors import DuplicateKeyError

from backend.db import get_db


class UserModel:
    @staticmethod
    def create_user(name, email, password):
        db = get_db()
        user = {
            "name": name.strip(),
            "email": email.strip().lower(),
            "password_hash": generate_password_hash(password),
            "created_at": datetime.now(timezone.utc),
        }
        try:
            result = db.users.insert_one(user)
            return str(result.inserted_id)
        except DuplicateKeyError:
            return None

    @staticmethod
    def find_by_email(email):
        db = get_db()
        return db.users.find_one({"email": email.strip().lower()})

    @staticmethod
    def validate_password(user, password):
        return check_password_hash(user.get("password_hash", ""), password)

    @staticmethod
    def find_by_id(user_id):
        db = get_db()
        from bson import ObjectId

        try:
            return db.users.find_one({"_id": ObjectId(user_id)})
        except Exception:
            return None
