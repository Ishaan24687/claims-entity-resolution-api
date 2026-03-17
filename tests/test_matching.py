"""
Test the full matching engine pipeline: blocking -> scoring -> decision.
Requires seeded member records in the test DB.
"""

import pytest

from app.matching.engine import MatchEngine


@pytest.fixture
def engine():
    return MatchEngine()


class TestMatchEngine:
    def test_exact_match_high_confidence(self, client, seed_members, engine):
        """Exact demographics should produce confidence > 0.85 and status='matched'."""
        claim = {
            "patient_first_name": "Ishaan",
            "patient_last_name": "Gupta",
            "date_of_birth": "1990-03-15",
            "address_line1": "1234 Main St",
            "city": "Dallas",
            "state": "TX",
            "zip_code": "75201",
            "member_id": "MBR100001",
            "ssn_last4": "5678",
            "phone": "2145551234",
        }
        result = engine.match_claim(claim)
        assert result.match_status == "matched"
        assert result.confidence >= 0.85
        assert result.matched_member["member_id"] == "MBR100001"

    def test_name_typo_still_matches(self, client, seed_members, engine):
        """'Gupte' vs 'Gupta' — minor typo should still match with high confidence."""
        claim = {
            "patient_first_name": "Ishan",
            "patient_last_name": "Gupte",
            "date_of_birth": "1990-03-15",
            "address_line1": "1234 Main St",
            "zip_code": "75201",
            "member_id": "MBR100001",
            "ssn_last4": "5678",
        }
        result = engine.match_claim(claim)
        assert result.match_status in ("matched", "review")
        assert result.confidence >= 0.60
        assert result.matched_member is not None
        assert result.matched_member["member_id"] == "MBR100001"

    def test_address_change_still_matches(self, client, seed_members, engine):
        """Member moved — address is different but name/DOB/SSN still match."""
        claim = {
            "patient_first_name": "Ishaan",
            "patient_last_name": "Gupta",
            "date_of_birth": "1990-03-15",
            "address_line1": "9999 New Address Blvd",
            "zip_code": "75301",
            "member_id": "MBR100001",
            "ssn_last4": "5678",
        }
        result = engine.match_claim(claim)
        assert result.match_status in ("matched", "review")
        assert result.confidence >= 0.60

    def test_wrong_member_id_correct_demographics(self, client, seed_members, engine):
        """Provider submitted wrong member ID, but name/DOB/address are correct."""
        claim = {
            "patient_first_name": "Ishaan",
            "patient_last_name": "Gupta",
            "date_of_birth": "1990-03-15",
            "address_line1": "1234 Main St",
            "zip_code": "75201",
            "member_id": "MBR999999",
            "ssn_last4": "5678",
        }
        result = engine.match_claim(claim)
        assert result.match_status in ("matched", "review")
        assert result.matched_member["member_id"] == "MBR100001"

    def test_no_match_completely_different(self, client, seed_members, engine):
        """Completely different person — should not match anyone."""
        claim = {
            "patient_first_name": "Zzzzzz",
            "patient_last_name": "Xxxxxx",
            "date_of_birth": "2000-12-31",
            "address_line1": "0000 Nowhere Blvd",
            "zip_code": "00000",
            "member_id": "MBR000000",
            "ssn_last4": "0000",
        }
        result = engine.match_claim(claim)
        assert result.match_status == "unmatched"
        assert result.confidence < 0.60

    def test_blocking_reduces_candidates(self, client, seed_members, engine):
        """Blocking should return far fewer candidates than total members."""
        claim = {
            "patient_first_name": "Ishaan",
            "patient_last_name": "Gupta",
            "date_of_birth": "1990-03-15",
            "zip_code": "75201",
        }
        candidates = engine._get_candidates(claim)
        total_members = 4  # we seeded 4 members
        assert len(candidates) < total_members

    def test_match_result_has_feature_scores(self, client, seed_members, engine):
        """Match result should include individual feature scores for debugging."""
        claim = {
            "patient_first_name": "Ishaan",
            "patient_last_name": "Gupta",
            "date_of_birth": "1990-03-15",
            "address_line1": "1234 Main St",
            "zip_code": "75201",
            "member_id": "MBR100001",
        }
        result = engine.match_claim(claim)
        assert "name" in result.feature_scores
        assert "dob" in result.feature_scores
        assert "address" in result.feature_scores
        assert "member_id" in result.feature_scores

    def test_match_result_has_explanation(self, client, seed_members, engine):
        """Every match result should have a human-readable explanation."""
        claim = {
            "patient_first_name": "Priya",
            "patient_last_name": "Patel",
            "date_of_birth": "1985-07-22",
            "address_line1": "5678 Oak Ave",
            "zip_code": "78701",
            "member_id": "MBR100002",
        }
        result = engine.match_claim(claim)
        assert result.explanation is not None
        assert len(result.explanation) > 10

    def test_batch_match(self, client, seed_members, engine):
        """Batch matching should return one result per claim."""
        claims = [
            {
                "patient_first_name": "Ishaan",
                "patient_last_name": "Gupta",
                "date_of_birth": "1990-03-15",
                "zip_code": "75201",
                "member_id": "MBR100001",
            },
            {
                "patient_first_name": "Priya",
                "patient_last_name": "Patel",
                "date_of_birth": "1985-07-22",
                "zip_code": "78701",
                "member_id": "MBR100002",
            },
        ]
        results = engine.match_batch(claims)
        assert len(results) == 2
