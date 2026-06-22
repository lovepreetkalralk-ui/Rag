from flask import Flask

from backend.config import Config
from backend.db import init_db
from backend.routes.auth_routes import auth_bp
from backend.routes.chat_routes import chat_bp
from backend.routes.dashboard_routes import dashboard_bp
from backend.routes.history_routes import history_bp
from backend.routes.page_routes import pages_bp
from backend.routes.profile_routes import profile_bp


def create_app():
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config.from_object(Config)

    init_db(app)

    app.register_blueprint(auth_bp)
    app.register_blueprint(chat_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(pages_bp)
    app.register_blueprint(profile_bp)

    @app.get("/health")
    def health():
        return {"success": True, "message": "Server is running"}, 200

    return app
