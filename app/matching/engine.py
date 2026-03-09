import uuid
import logging

from flask import current_app

from app.models.database import db, Member, MatchLog
from app.matching.blocking import BlockingStrategy
from app.matching.features import FeatureCalculator
from app.matching.postprocess import PostProcessor

logger = logging.getLogger(__name__)


class MatchResult:
    """Container for a single claim's match outcome."""

    def __init__(self, claim_id, matched_member, confidence, match_status,
                 feature_scores, explanation, candidates_evaluated):
        self.claim_id = claim_id
        self.matched_member = matched_member
        self.confidence = confidence
        self.match_status = match_status
        self.feature_scores = feature_scores
        self.explanation = explanation
        self.candidates_evaluated = candidates_evaluated

    def to_dict(self):
        return {
            "claim_id": self.claim_id,
            "matched_member_id": self.matched_member["member_id"] if self.matched_member else None,
            "matched_member": self.matched_member,
            "confidence": round(self.confidence, 4),
            "match_status": self.match_status,
            "feature_scores": self.feature_scores,
            "explanation": self.explanation,
            "candidates_evaluated": self.candidates_evaluated,
        }


class MatchEngine:
    """
    Core matching pipeline: blocking -> comparison -> scoring -> decision.

    This is the rule-based version. Each step is logged so we can debug
    false matches and tune thresholds. In production the weights came
    from a logistic regression trained on ~2k labeled pairs, but the
    pipeline structure would be the same with a probabilistic model.
    """

    def __init__(self, app=None):
        self.app = app
        self.features = FeatureCalculator()
        self.postprocessor = PostProcessor()

    def match_claim(self, claim_data: dict) -> MatchResult:
        claim_id = claim_data.get("claim_id") or str(uuid.uuid4())[:12]

        logger.info("=== Starting match for claim %s ===", claim_id)
        logger.info(
            "Claim: %s %s, DOB=%s, ZIP=%s, MemberID=%s",
            claim_data.get("patient_first_name"),
            claim_data.get("patient_last_name"),
            claim_data.get("date_of_birth"),
            claim_data.get("zip_code"),
            claim_data.get("member_id"),
        )

        # Step 1: Blocking — narrow candidates
        candidates = self._get_candidates(claim_data)
        logger.info("Step 1 (Blocking): %d candidates found", len(candidates))

        if not candidates:
            return self._no_match(claim_id)

        # Step 2 & 3: Comparison + Scoring — score each candidate
        scored_candidates = []
        for member in candidates:
            scores = self._compute_feature_scores(claim_data, member)
            overall = self._weighted_score(scores)
            scored_candidates.append({
                "member": member,
                "scores": scores,
                "overall": overall,
            })

        scored_candidates.sort(key=lambda x: x["overall"], reverse=True)
        best = scored_candidates[0]

        logger.info(
            "Step 2-3 (Comparison + Scoring): Best candidate=%s, confidence=%.4f, scores=%s",
            best["member"].member_id, best["overall"], best["scores"],
        )

        # Step 4: Decision
        thresholds = self._get_thresholds()
        result = self._make_decision(claim_id, best, thresholds, len(candidates))

        self._log_match(result)

        return result

    def get_candidates_with_scores(self, claim_data: dict) -> list:
        """Return all candidates with individual feature scores (for the /candidates endpoint)."""
        candidates = self._get_candidates(claim_data)
        results = []
        for member in candidates:
            scores = self._compute_feature_scores(claim_data, member)
            overall = self._weighted_score(scores)
            results.append({
                "member_id": member.member_id,
                "member_name": f"{member.first_name} {member.last_name}",
                "confidence": round(overall, 4),
                "feature_scores": scores,
            })
        results.sort(key=lambda x: x["confidence"], reverse=True)
        return results

    def match_batch(self, claims: list) -> list:
        """Match a batch of claims. Each is independent so failures are isolated."""
        results = []
        for claim_data in claims:
            try:
                result = self.match_claim(claim_data)
                results.append(result.to_dict())
            except Exception as e:
                claim_id = claim_data.get("claim_id", "unknown")
                logger.error("Failed to match claim %s: %s", claim_id, str(e))
                results.append({
                    "claim_id": claim_id,
                    "matched_member_id": None,
                    "confidence": 0.0,
                    "match_status": "error",
                    "error": str(e),
                })
        return results

    def _get_candidates(self, claim_data: dict) -> list:
        """Run the blocking strategy to narrow down candidate members."""
        last_name = claim_data.get("patient_last_name", "")
        dob_str = claim_data.get("date_of_birth", "")
        zip_code = claim_data.get("zip_code", "")

        candidates = BlockingStrategy.combined_block(last_name, dob_str, zip_code)

        # Fallback: if combined blocking returns nothing, try DOB-only blocking.
        # This catches cases where the name is very different (e.g., maiden name)
        # or the member moved to a different zip.
        if not candidates and dob_str:
            logger.info("Combined blocking returned 0 candidates, falling back to DOB-only")
            candidates = BlockingStrategy.dob_block(dob_str)

        return candidates

    def _compute_feature_scores(self, claim: dict, member: Member) -> dict:
        """Compute similarity score for each feature pair."""
        return {
            "name": self.features.full_name_similarity(
                claim.get("patient_first_name", ""),
                claim.get("patient_last_name", ""),
                member.first_name or "",
                member.last_name or "",
            ),
            "dob": self.features.dob_similarity(
                claim.get("date_of_birth", ""),
                member.date_of_birth.isoformat() if member.date_of_birth else "",
            ),
            "address": self.features.address_similarity(
                claim.get("address_line1", ""),
                member.address_line1 or "",
            ),
            "member_id": self.features.member_id_similarity(
                claim.get("member_id", ""),
                member.member_id or "",
            ),
            "ssn": self.features.ssn_similarity(
                claim.get("ssn_last4", ""),
                member.ssn_last4 or "",
            ),
            "phone": self.features.phone_similarity(
                claim.get("phone", ""),
                member.phone or "",
            ),
        }

    def _weighted_score(self, scores: dict) -> float:
        """
        Weighted sum of feature scores. Weights came from logistic regression
        on ~2k labeled claim-member pairs. Name and DOB dominate because
        they're the most reliable identifiers in healthcare data.
        """
        weights = self._get_weights()
        weighted = sum(scores.get(k, 0) * w for k, w in weights.items())

        # Phone is a bonus signal — it's not in the core weights because
        # it's often missing, but when present it's very discriminating
        phone_score = scores.get("phone", 0)
        if phone_score > 0:
            weighted = weighted * 0.85 + phone_score * 0.15

        return round(min(weighted, 1.0), 4)

    def _get_weights(self) -> dict:
        try:
            return current_app.config["FEATURE_WEIGHTS"]
        except RuntimeError:
            return {
                "name": 0.30,
                "dob": 0.25,
                "address": 0.20,
                "member_id": 0.15,
                "ssn": 0.10,
            }

    def _get_thresholds(self) -> dict:
        try:
            return {
                "auto": current_app.config["MATCH_THRESHOLD_AUTO"],
                "review": current_app.config["MATCH_THRESHOLD_REVIEW"],
            }
        except RuntimeError:
            return {"auto": 0.85, "review": 0.60}

    def _make_decision(self, claim_id: str, best: dict, thresholds: dict,
                       candidates_evaluated: int) -> MatchResult:
        """Apply thresholds to the best candidate's score."""
        member = best["member"]
        scores = best["scores"]
        confidence = best["overall"]

        if confidence >= thresholds["auto"]:
            status = "matched"
        elif confidence >= thresholds["review"]:
            status = "review"
        else:
            status = "unmatched"

        explanation = self.postprocessor.build_match_explanation(
            {}, member.to_dict(), scores
        )

        logger.info(
            "Step 4 (Decision): claim=%s -> member=%s, confidence=%.4f, status=%s",
            claim_id, member.member_id, confidence, status,
        )

        return MatchResult(
            claim_id=claim_id,
            matched_member=member.to_dict() if status != "unmatched" else None,
            confidence=confidence,
            match_status=status,
            feature_scores=scores,
            explanation=explanation,
            candidates_evaluated=candidates_evaluated,
        )

    def _no_match(self, claim_id: str) -> MatchResult:
        """No candidates passed blocking — can't match this claim."""
        logger.info("No candidates found for claim %s after blocking", claim_id)
        return MatchResult(
            claim_id=claim_id,
            matched_member=None,
            confidence=0.0,
            match_status="unmatched",
            feature_scores={},
            explanation="No candidate members found after blocking. "
                        "The claim may have incorrect demographics or the member may not be in the system.",
            candidates_evaluated=0,
        )

    def _log_match(self, result: MatchResult):
        """Persist match attempt to the audit log."""
        try:
            log_entry = MatchLog(
                claim_id=result.claim_id,
                matched_member_id=result.matched_member.get("member_id") if result.matched_member else None,
                confidence=result.confidence,
                match_status=result.match_status,
                score_name=result.feature_scores.get("name"),
                score_dob=result.feature_scores.get("dob"),
                score_address=result.feature_scores.get("address"),
                score_member_id=result.feature_scores.get("member_id"),
                score_ssn=result.feature_scores.get("ssn"),
                score_phone=result.feature_scores.get("phone"),
                candidates_evaluated=result.candidates_evaluated,
                explanation=result.explanation,
            )
            db.session.add(log_entry)
            db.session.commit()
        except Exception as e:
            logger.error("Failed to log match result: %s", str(e))
            db.session.rollback()
