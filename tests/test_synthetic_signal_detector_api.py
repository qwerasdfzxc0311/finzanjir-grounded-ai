from fastapi.testclient import TestClient

from finzanjir_api.app import app


client = TestClient(app)


def test_detector_catalogue_exposes_40_synthetic_only_rules():
    response = client.get("/api/prototype/detectors")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 40
    assert body["data_mode"] == "synthetic"
    assert body["cross_bank_data_enabled"] is False
    assert all(item["status"] == "synthetic_test_only" for item in body["detectors"])


def test_prototype_run_can_detect_and_score_multiple_synthetic_features():
    response = client.post(
        "/api/prototype/run",
        json={
            "transaction_id": "TX-DETECTOR-INTEGRATION-001",
            "bank_id": "bank-synthetic-a",
            "actor_id": "synthetic-actor",
            "amount": 2500,
            "occurred_at": "2026-11-12T09:00:00Z",
            "synthetic": True,
            "shadow_mode": False,
            "detector_scenario_id": "five-family-positive",
            "detector_evidence_refs": {
                "SIG-018": {"event_key": "evt-mfa", "evidence_id": "ev-mfa", "correlation_ref": "subject-1"},
                "SIG-006": {"event_key": "evt-device", "evidence_id": "ev-device", "correlation_ref": "subject-1"},
                "SIG-012": {"event_key": "evt-reset", "evidence_id": "ev-reset", "correlation_ref": "subject-1"},
                "SIG-004": {"event_key": "evt-beneficiary", "evidence_id": "ev-beneficiary", "correlation_ref": "subject-1"},
                "SIG-002": {"event_key": "evt-velocity", "evidence_id": "ev-velocity", "correlation_ref": "subject-1"},
            },
            "signal_features": {
                "mfa_strength_decreased": True,
                "mfa_change_to_transfer_seconds": 300,
                "device_age_hours": 1,
                "trusted_device": False,
                "password_reset_to_transfer_seconds": 300,
                "beneficiary_age_days": 1,
                "beneficiary_prior_transaction_count": 0,
                "transaction_count_10m": 5,
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["detector"]["detected_count"] == 5
    assert len(body["detector"]["detections"]) == 40
    assert all(item["reason_code"] and item["status"] for item in body["detector"]["detections"])
    assert body["pipeline"]["risk"]["score"] == 80
    assert body["pipeline"]["risk"]["independent_families"] == 5
    assert body["pipeline"]["risk"]["case_eligible"] is True
    risk = body["pipeline"]["risk"]
    assert len(risk["contributions"]) == 5
    assert all(item["signal_name"] and item["family"] for item in risk["contributions"])
    assert all("raw_contribution" in item and "score_suppressed_reason" in item for item in risk["contributions"])
    evidence_by_id = {item["id"]: item for item in body["pipeline"]["evidences"]}
    assert all(item["evidence_id"] in evidence_by_id for item in risk["contributions"])
    assert all(evidence_by_id[item["evidence_id"]]["provenance"]["source"] for item in risk["contributions"])
    assert risk["threshold"]["reason"]
    assert risk["threshold"]["value"] == 75
    assert body["case"]["data_mode"] == "synthetic"
    assert body["case"]["transaction_id"] == "TX-DETECTOR-INTEGRATION-001"
    assert body["decision"] is not None
    assert body["decision"]["human_decision"]["is_authoritative"] is False
    assert body["bank_status"] is None
    assert body["citizen_status"]["status"] == "SYNTHETIC_REVIEW_ONLY"
    assert body["audit"]
    assert body["ai"] is not None
    assert body["kpi"]["data_mode"] == "synthetic"
    assert len(body["layers_16"]) == 16
    assert body["cross_bank"]["matches"] == []


def test_detector_api_rejects_unapproved_identity_features():
    response = client.post(
        "/api/prototype/run",
        json={
            "transaction_id": "TX-DETECTOR-PII-001",
            "bank_id": "bank-a",
            "amount": 100,
            "occurred_at": "2026-11-12T09:00:00Z",
            "synthetic": True,
            "signal_features": {"account_number": "123456789"},
        },
    )
    assert response.status_code == 400
    assert "unsupported feature fields" in response.json()["detail"]


def test_detector_api_rejects_mixed_precomputed_and_feature_inputs():
    response = client.post(
        "/api/prototype/run",
        json={
            "transaction_id": "TX-DETECTOR-MIXED-001",
            "bank_id": "bank-a",
            "amount": 100,
            "occurred_at": "2026-11-12T09:00:00Z",
            "synthetic": True,
            "signal_features": {"app_language_changed": True},
            "signal_events": [],
        },
    )
    assert response.status_code == 400
    assert "not both" in response.json()["detail"]


def test_detector_api_does_not_accept_non_synthetic_data():
    response = client.post(
        "/api/prototype/run",
        json={
            "transaction_id": "TX-DETECTOR-REAL-001",
            "bank_id": "bank-a",
            "amount": 100,
            "occurred_at": "2026-11-12T09:00:00Z",
            "synthetic": False,
            "signal_features": {"app_language_changed": True},
        },
    )
    assert response.status_code == 400


def test_detector_features_flow_through_shadow_without_case_or_bank_action():
    response = client.post(
        "/api/prototype/run",
        json={
            "transaction_id": "TX-DETECTOR-SHADOW-001",
            "bank_id": "bank-synthetic-a",
            "amount": 2500,
            "occurred_at": "2026-11-12T09:00:00Z",
            "synthetic": True,
            "shadow_mode": True,
            "detector_scenario_id": "five-family-shadow",
            "detector_evidence_refs": {
                "SIG-018": {"event_key": "evt-mfa", "evidence_id": "ev-mfa", "correlation_ref": "subject-1"},
                "SIG-006": {"event_key": "evt-device", "evidence_id": "ev-device", "correlation_ref": "subject-1"},
                "SIG-012": {"event_key": "evt-reset", "evidence_id": "ev-reset", "correlation_ref": "subject-1"},
                "SIG-004": {"event_key": "evt-beneficiary", "evidence_id": "ev-beneficiary", "correlation_ref": "subject-1"},
                "SIG-002": {"event_key": "evt-velocity", "evidence_id": "ev-velocity", "correlation_ref": "subject-1"},
            },
            "signal_features": {
                "mfa_strength_decreased": True,
                "mfa_change_to_transfer_seconds": 300,
                "device_age_hours": 1,
                "trusted_device": False,
                "password_reset_to_transfer_seconds": 300,
                "beneficiary_age_days": 1,
                "beneficiary_prior_transaction_count": 0,
                "transaction_count_10m": 5,
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["detector"]["detected_count"] == 5
    assert body["pipeline"]["risk"]["score"] == 80
    assert body["pipeline"]["risk"]["case_eligible"] is True
    assert body["case"] is None
    assert body["decision"] is None
    assert body["bank_status"] is None
    assert body["citizen_status"]["status"] == "SHADOW_ONLY"
    assert body["citizen_status"]["case_id"] is None
    assert body["kpi"]["signal_to_case_rate"] == 0
    assert len(body["audit"]) == 1
    assert body["cross_bank"]["matches"] == []
    assert len(body["layers_16"]) == 16


def test_feature_detector_without_explicit_event_identity_cannot_open_case():
    response = client.post(
        "/api/prototype/run",
        json={
            "transaction_id": "TX-DETECTOR-NO-EVENT-001",
            "bank_id": "bank-synthetic-a",
            "amount": 2500,
            "occurred_at": "2026-11-12T09:00:00Z",
            "synthetic": True,
            "shadow_mode": False,
            "signal_features": {
                "mfa_strength_decreased": True,
                "mfa_change_to_transfer_seconds": 300,
                "device_age_hours": 1,
                "trusted_device": False,
                "password_reset_to_transfer_seconds": 300,
                "beneficiary_age_days": 1,
                "beneficiary_prior_transaction_count": 0,
                "transaction_count_10m": 5,
            },
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["detector"]["detected_count"] == 5
    assert body["detector"]["signal_observations"] == []
    assert len(body["detector"]["missing_evidence_identity_signal_ids"]) == 5
    assert body["pipeline"]["risk"]["evidence_count"] == 0
    assert body["pipeline"]["risk"]["case_eligible"] is False
    assert body["case"] is None
