import logging

logger = logging.getLogger(__name__)


class PostProcessor:
    """
    Post-processing on match results before returning to the caller.
    Handles flagging uncertain matches for human review, detecting
    potential duplicate member records, and building explanations.
    """

    @staticmethod
    def flag_uncertain(matches: list, review_low: float = 0.60, review_high: float = 0.85) -> list:
        """
        Matches between 0.60 and 0.85 go to manual review queue. In my experience
        about 15-20% of claims fall in this range — most are genuine matches where
        the member recently moved or changed names.
        """
        for match in matches:
            confidence = match.get("confidence", 0)
            if confidence >= review_high:
                match["match_status"] = "matched"
            elif confidence >= review_low:
                match["match_status"] = "review"
                match["review_reason"] = _determine_review_reason(match.get("feature_scores", {}))
            else:
                match["match_status"] = "unmatched"
        return matches

    @staticmethod
    def detect_duplicates(candidates: list, threshold: float = 0.90) -> list:
        """
        Sometimes the member table itself has duplicates — same person enrolled
        under slightly different info (e.g., re-enrollment after a coverage gap).
        We flag these so the ops team can merge them.
        """
        duplicates = []
        for i, c1 in enumerate(candidates):
            for c2 in candidates[i + 1:]:
                if c1.get("confidence", 0) > threshold and c2.get("confidence", 0) > threshold:
                    duplicates.append({
                        "member_1": c1.get("member_id"),
                        "member_2": c2.get("member_id"),
                        "confidence_1": c1.get("confidence"),
                        "confidence_2": c2.get("confidence"),
                        "recommendation": "Review for potential duplicate member records",
                    })
        return duplicates

    @staticmethod
    def build_match_explanation(claim: dict, member: dict, scores: dict) -> str:
        """
        Human-readable explanation of why we matched this claim to this member.
        Ops team needs this to quickly verify or override the system's decision.
        """
        parts = []

        name_score = scores.get("name", 0)
        if name_score >= 0.95:
            parts.append("Name is an exact or near-exact match")
        elif name_score >= 0.80:
            parts.append(
                f"Name is a close match (score={name_score:.2f}) — likely a minor spelling variation"
            )
        elif name_score >= 0.60:
            parts.append(
                f"Name is a partial match (score={name_score:.2f}) — could be a nickname or maiden name"
            )

        dob_score = scores.get("dob", 0)
        if dob_score >= 1.0:
            parts.append("Date of birth matches exactly")
        elif dob_score >= 0.85:
            parts.append("Date of birth is very close — possible day/month transposition or off-by-one")

        addr_score = scores.get("address", 0)
        if addr_score >= 0.80:
            parts.append("Address matches well")
        elif addr_score >= 0.40:
            parts.append(
                f"Address partially matches (score={addr_score:.2f}) — member may have moved recently"
            )
        elif addr_score < 0.40 and addr_score > 0:
            parts.append("Address does not match — member likely moved")

        mid_score = scores.get("member_id", 0)
        if mid_score >= 1.0:
            parts.append("Member ID matches exactly")
        elif mid_score >= 0.70:
            parts.append(
                f"Member ID is close (score={mid_score:.2f}) — possible typo in the claim"
            )
        elif mid_score > 0 and mid_score < 0.50:
            parts.append("Member ID does not match — claim may have a wrong or outdated ID")

        ssn_score = scores.get("ssn", 0)
        if ssn_score >= 1.0:
            parts.append("SSN last 4 digits match")

        if not parts:
            parts.append("No strong signals found for this match")

        overall = sum(
            scores.get(k, 0) * w
            for k, w in [("name", 0.30), ("dob", 0.25), ("address", 0.20), ("member_id", 0.15), ("ssn", 0.10)]
        )

        return f"Overall confidence: {overall:.2f}. " + ". ".join(parts) + "."


def _determine_review_reason(scores: dict) -> str:
    """Figure out what's driving the uncertainty so reviewers know where to look."""
    weak_signals = []

    if scores.get("name", 0) < 0.80:
        weak_signals.append("name mismatch")
    if scores.get("dob", 0) < 0.80:
        weak_signals.append("DOB discrepancy")
    if scores.get("address", 0) < 0.50:
        weak_signals.append("address mismatch")
    if scores.get("member_id", 0) < 0.70:
        weak_signals.append("member ID mismatch")

    if weak_signals:
        return f"Flagged for review due to: {', '.join(weak_signals)}"
    return "Confidence in the gray zone — no single field is clearly wrong but overall score is borderline"
