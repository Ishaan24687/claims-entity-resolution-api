"""
Test Flask API routes: /match, /batch, /health, /members, validation errors.
"""

import json

import pytest


class TestHealthEndpoint:
    def test_health_returns_200(self, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "healthy"
        assert "version" in data
        assert data["db_connected"] is True

    def test_health_includes_engine_info(self, client):
        resp = client.get("/health")
        data = resp.get_json()
        assert "matching_engine" in data


class TestMatchEndpoint:
    def test_match_returns_result(self, client, seed_members):
        resp = client.post(
            "/match",
            json={
                "patient_first_name": "Ishaan",
                "patient_last_name": "Gupta",
                "date_of_birth": "1990-03-15",
                "address_line1": "1234 Main St",
                "zip_code": "75201",
                "member_id": "MBR100001",
                "ssn_last4": "5678",
            },
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert "confidence" in data
        assert "match_status" in data
        assert "feature_scores" in data

    def test_match_validation_error(self, client):
        resp = client.post("/match", json={"patient_first_name": "Ishaan"})
        assert resp.status_code == 400
        data = resp.get_json()
        assert "error" in data

    def test_match_empty_body(self, client):
        resp = client.post("/match", json={})
        assert resp.status_code == 400

    def test_match_returns_explanation(self, client, seed_members):
        resp = client.post(
            "/match",
            json={
                "patient_first_name": "Ishaan",
                "patient_last_name": "Gupta",
                "date_of_birth": "1990-03-15",
                "zip_code": "75201",
            },
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert "explanation" in data


class TestBatchEndpoint:
    def test_batch_returns_results(self, client, seed_members):
        resp = client.post(
            "/batch",
            json={
                "claims": [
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
            },
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert "summary" in data
        assert "results" in data
        assert data["summary"]["total"] == 2

    def test_batch_validation_error(self, client):
        resp = client.post("/batch", json={"claims": []})
        assert resp.status_code == 400

    def test_batch_missing_claims_key(self, client):
        resp = client.post("/batch", json={"data": []})
        assert resp.status_code == 400


class TestMembersEndpoint:
    def test_list_members(self, client, seed_members):
        resp = client.get("/members")
        assert resp.status_code == 200
        data = resp.get_json()
        assert "members" in data
        assert "total" in data
        assert data["total"] == 4

    def test_list_members_pagination(self, client, seed_members):
        resp = client.get("/members?page=1&per_page=2")
        assert resp.status_code == 200
        data = resp.get_json()
        assert len(data["members"]) == 2
        assert data["pages"] == 2

    def test_get_member_by_id(self, client, seed_members):
        resp = client.get("/members/MBR100001")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["member_id"] == "MBR100001"
        assert data["first_name"] == "ISHAAN"

    def test_get_member_not_found(self, client, seed_members):
        resp = client.get("/members/MBR999999")
        assert resp.status_code == 404

    def test_create_member(self, client, db):
        resp = client.post(
            "/members",
            json={
                "member_id": "MBR200001",
                "first_name": "Test",
                "last_name": "User",
                "date_of_birth": "1995-06-15",
                "address_line1": "100 Test St",
                "city": "Dallas",
                "state": "TX",
                "zip_code": "75201",
            },
        )
        assert resp.status_code == 201
        data = resp.get_json()
        assert data["member_id"] == "MBR200001"

    def test_create_duplicate_member(self, client, seed_members):
        resp = client.post(
            "/members",
            json={
                "member_id": "MBR100001",
                "first_name": "Duplicate",
                "last_name": "Test",
                "date_of_birth": "1990-01-01",
            },
        )
        assert resp.status_code == 409


class TestCandidatesEndpoint:
    def test_candidates_not_found(self, client):
        resp = client.get("/match/NONEXISTENT/candidates")
        assert resp.status_code == 404

    def test_candidates_after_match(self, client, seed_members):
        client.post(
            "/match",
            json={
                "claim_id": "TEST-CAND-001",
                "patient_first_name": "Ishaan",
                "patient_last_name": "Gupta",
                "date_of_birth": "1990-03-15",
                "zip_code": "75201",
                "member_id": "MBR100001",
            },
        )
        resp = client.get("/match/TEST-CAND-001/candidates")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["claim_id"] == "TEST-CAND-001"
        assert "match_result" in data
