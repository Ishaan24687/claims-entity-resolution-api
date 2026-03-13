import logging

from flask import Blueprint, request, jsonify
from marshmallow import ValidationError

from app.models.schemas import ClaimInputSchema, BatchClaimInputSchema, MatchResultSchema
from app.models.database import db, MatchLog
from app.matching.engine import MatchEngine

logger = logging.getLogger(__name__)
match_bp = Blueprint("match", __name__)

claim_schema = ClaimInputSchema()
batch_schema = BatchClaimInputSchema()
result_schema = MatchResultSchema()
engine = MatchEngine()


@match_bp.route("/match", methods=["POST"])
def match_claim():
    """
    Match a single claim to a member record.

    The claim comes in with whatever demographics the provider submitted —
    name might be misspelled, DOB might be in a weird format, member_id might
    be from 3 plan years ago. We normalize, block, score, and return the best
    match (or flag it for manual review).
    """
    try:
        claim_data = claim_schema.load(request.get_json())
    except ValidationError as e:
        return jsonify({"error": "Validation failed", "details": e.messages}), 400

    result = engine.match_claim(claim_data)

    logger.info(
        "Match result: claim=%s -> member=%s (confidence=%.4f, status=%s)",
        result.claim_id,
        result.matched_member.get("member_id") if result.matched_member else "none",
        result.confidence,
        result.match_status,
    )

    return jsonify(result.to_dict()), 200


@match_bp.route("/batch", methods=["POST"])
def batch_match():
    """
    Match multiple claims at once. Each claim is processed independently — if
    one fails, the rest still get matched. Useful for nightly batch runs where
    a payer dumps 10k claims at once.
    """
    try:
        data = batch_schema.load(request.get_json())
    except ValidationError as e:
        return jsonify({"error": "Validation failed", "details": e.messages}), 400

    results = engine.match_batch(data["claims"])

    summary = {
        "total": len(results),
        "matched": sum(1 for r in results if r.get("match_status") == "matched"),
        "review": sum(1 for r in results if r.get("match_status") == "review"),
        "unmatched": sum(1 for r in results if r.get("match_status") == "unmatched"),
        "errors": sum(1 for r in results if r.get("match_status") == "error"),
    }

    logger.info("Batch match complete: %s", summary)

    return jsonify({"summary": summary, "results": results}), 200


@match_bp.route("/match/<claim_id>/candidates", methods=["GET"])
def get_candidates(claim_id):
    """
    Show all candidate members for a previously matched claim, with individual
    feature scores. Useful for debugging: "Why did claim X match to member Y
    instead of member Z?"
    """
    log_entry = MatchLog.query.filter_by(claim_id=claim_id).order_by(
        MatchLog.created_at.desc()
    ).first()

    if not log_entry:
        return jsonify({"error": f"No match log found for claim_id={claim_id}"}), 404

    return jsonify({
        "claim_id": claim_id,
        "match_result": log_entry.to_dict(),
    }), 200
