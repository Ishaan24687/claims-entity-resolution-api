import os
import logging

from flask import Flask
from dotenv import load_dotenv

from app.config import config_by_name
from app.models.database import db

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)


def create_app(config_name=None):
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "development")

    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])

    db.init_app(app)

    from app.routes.match import match_bp
    from app.routes.health import health_bp
    from app.routes.members import members_bp

    app.register_blueprint(match_bp)
    app.register_blueprint(health_bp)
    app.register_blueprint(members_bp)

    with app.app_context():
        db.create_all()

    app.logger.info(
        "App started — config=%s, auto_threshold=%.2f, review_threshold=%.2f",
        config_name,
        app.config["MATCH_THRESHOLD_AUTO"],
        app.config["MATCH_THRESHOLD_REVIEW"],
    )

    return app
