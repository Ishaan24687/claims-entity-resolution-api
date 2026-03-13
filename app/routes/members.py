import logging
from datetime import datetime

from flask import Blueprint, request, jsonify
from marshmallow import ValidationError

import jellyfish

from app.models.database import db, Member
from app.models.schemas import MemberSchema

logger = logging.getLogger(__name__)
members_bp = Blueprint("members", __name__)
member_schema = MemberSchema()


@members_bp.route("/members", methods=["GET"])
def list_members():
    """Paginated member list. Default 50 per page."""
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    per_page = min(per_page, 200)

    pagination = Member.query.order_by(Member.id).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return jsonify({
        "members": [m.to_dict() for m in pagination.items],
        "total": pagination.total,
        "page": page,
        "per_page": per_page,
        "pages": pagination.pages,
    }), 200


@members_bp.route("/members/<member_id>", methods=["GET"])
def get_member(member_id):
    member = Member.query.filter_by(member_id=member_id).first()
    if not member:
        return jsonify({"error": f"Member {member_id} not found"}), 404
    return jsonify(member.to_dict()), 200


@members_bp.route("/members", methods=["POST"])
def create_member():
    """
    Add a new member record. Precomputes blocking keys at insert time
    so the matching engine doesn't have to compute them on every query.
    """
    try:
        data = member_schema.load(request.get_json())
    except ValidationError as e:
        return jsonify({"error": "Validation failed", "details": e.messages}), 400

    existing = Member.query.filter_by(member_id=data["member_id"]).first()
    if existing:
        return jsonify({"error": f"Member {data['member_id']} already exists"}), 409

    dob = _parse_dob(data.get("date_of_birth", ""))

    member = Member(
        member_id=data["member_id"],
        first_name=data["first_name"].strip().upper(),
        last_name=data["last_name"].strip().upper(),
        date_of_birth=dob,
        address_line1=data.get("address_line1", ""),
        city=data.get("city", ""),
        state=data.get("state", ""),
        zip_code=data.get("zip_code", ""),
        phone=data.get("phone", ""),
        ssn_last4=data.get("ssn_last4", ""),
        provider_npi=data.get("provider_npi", ""),
        plan_id=data.get("plan_id", ""),
        # Precomputed blocking keys
        _soundex_last_name=jellyfish.soundex(data["last_name"].strip().upper()),
        _zip_prefix=data.get("zip_code", "")[:3],
        _dob_str=data.get("date_of_birth", ""),
    )

    db.session.add(member)
    db.session.commit()

    logger.info("Created member %s (%s %s)", member.member_id, member.first_name, member.last_name)

    return jsonify(member.to_dict()), 201


def _parse_dob(dob_str):
    """Parse DOB from string, trying common formats."""
    formats = ["%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y", "%Y%m%d"]
    for fmt in formats:
        try:
            return datetime.strptime(dob_str.strip(), fmt).date()
        except (ValueError, AttributeError):
            continue
    return None
