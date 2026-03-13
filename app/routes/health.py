import logging

from flask import Blueprint, jsonify, current_app

from app.models.database import db

logger = logging.getLogger(__name__)
health_bp = Blueprint("health", __name__)


@health_bp.route("/health", methods=["GET"])
def health_check():
    """
    Health check endpoint for load balancers and monitoring.
    Checks DB connectivity and reports the matching engine version.
    """
    status = {
        "status": "healthy",
        "version": current_app.config.get("API_VERSION", "unknown"),
        "db_connected": False,
        "matching_engine": "rule_based_v1",
    }

    try:
        db.session.execute(db.text("SELECT 1"))
        status["db_connected"] = True
    except Exception as e:
        status["status"] = "degraded"
        status["db_error"] = str(e)
        logger.warning("Health check: DB connection failed — %s", str(e))

    http_status = 200 if status["status"] == "healthy" else 503
    return jsonify(status), http_status
