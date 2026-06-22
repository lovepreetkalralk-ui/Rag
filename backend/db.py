from pymongo import MongoClient
from pymongo.errors import PyMongoError


client = None
db = None


def init_db(app):
    global client, db
    try:
        client = MongoClient(app.config["MONGO_URI"])
        db = client[app.config["MONGO_DB_NAME"]]

        db.users.create_index("email", unique=True)
        db.chat_history.create_index([("user_id", 1), ("created_at", -1)])
        db.chat_history.create_index([("user_id", 1), ("video_id", 1)])
        # Expose the db on Flask's extensions dict so other modules
        # that expect a pymongo-like extension can access it via
        # current_app.extensions["pymongo"].db
        try:
            class _PymongoExt:
                pass

            ext = _PymongoExt()
            ext.db = db
            # Ensure the extensions dict exists and register
            if not hasattr(app, "extensions"):
                app.extensions = {}
            app.extensions["pymongo"] = ext
        except Exception:
            # If this fails, continue — code will still work via get_db()
            pass
    except PyMongoError as exc:
        raise RuntimeError(f"Failed to connect to MongoDB: {exc}") from exc


def get_db():
    if db is None:
        raise RuntimeError("Database is not initialized")
    return db
