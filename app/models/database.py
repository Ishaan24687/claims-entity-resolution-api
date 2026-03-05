from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Member(db.Model):
    """
    Canonical member record — the "gold" record we try to match claims against.

    In production this lives in the eligibility warehouse, but for the matching
    service we keep a local copy so we can index on blocking keys without
    hammering the upstream DB.
    """

    __tablename__ = "members"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    member_id = db.Column(db.String(50), unique=True, nullable=False, index=True)
    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    date_of_birth = db.Column(db.Date, nullable=False)
    address_line1 = db.Column(db.String(200))
    city = db.Column(db.String(100))
    state = db.Column(db.String(2))
    zip_code = db.Column(db.String(10))
    phone = db.Column(db.String(20))
    ssn_last4 = db.Column(db.String(4))
    provider_npi = db.Column(db.String(10))
    plan_id = db.Column(db.String(50))
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.now(timezone.utc)
    )
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Blocking keys — precomputed at insert time so we don't recompute on every query
    _soundex_last_name = db.Column(db.String(10), index=True)
    _zip_prefix = db.Column(db.String(3), index=True)
    _dob_str = db.Column(db.String(10), index=True)

    def to_dict(self):
        return {
            "member_id": self.member_id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "date_of_birth": self.date_of_birth.isoformat() if self.date_of_birth else None,
            "address_line1": self.address_line1,
            "city": self.city,
            "state": self.state,
            "zip_code": self.zip_code,
            "phone": self.phone,
            "ssn_last4": self.ssn_last4,
            "provider_npi": self.provider_npi,
            "plan_id": self.plan_id,
        }


class MatchLog(db.Model):
    """
    Audit log for every match attempt. Required for compliance — CMS wants to
    know why we matched claim X to member Y and not member Z.  We store the
    full feature vector so we can retrain the model later.
    """

    __tablename__ = "match_logs"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    claim_id = db.Column(db.String(50), nullable=False, index=True)
    matched_member_id = db.Column(db.String(50))
    confidence = db.Column(db.Float)
    match_status = db.Column(db.String(20))  # matched | review | unmatched

    # Individual feature scores — useful for debugging false matches
    score_name = db.Column(db.Float)
    score_dob = db.Column(db.Float)
    score_address = db.Column(db.Float)
    score_member_id = db.Column(db.Float)
    score_ssn = db.Column(db.Float)
    score_phone = db.Column(db.Float)

    candidates_evaluated = db.Column(db.Integer)
    explanation = db.Column(db.Text)
    created_at = db.Column(
        db.DateTime, default=lambda: datetime.now(timezone.utc)
    )

    def to_dict(self):
        return {
            "claim_id": self.claim_id,
            "matched_member_id": self.matched_member_id,
            "confidence": self.confidence,
            "match_status": self.match_status,
            "feature_scores": {
                "name": self.score_name,
                "dob": self.score_dob,
                "address": self.score_address,
                "member_id": self.score_member_id,
                "ssn": self.score_ssn,
                "phone": self.score_phone,
            },
            "candidates_evaluated": self.candidates_evaluated,
            "explanation": self.explanation,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
