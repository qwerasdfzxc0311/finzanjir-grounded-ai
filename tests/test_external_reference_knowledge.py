import json

import pytest

from finzanjir_ai.knowledge.index import build_knowledge_index
from finzanjir_ai.knowledge.loader import load_external_reference_records
from finzanjir_ai.knowledge.relations import extend_knowledge_graph_with_external_references
from finzanjir_ai.orchestration.engine import _is_project_knowledge_record
from finzanjir_ai.retrieval.grounding import GroundedContextAssembler
from finzanjir_ai.retrieval.hybrid import HybridRetriever


def _records():
    return load_external_reference_records()


def _assert_retrieved(query: str, expected_id: str):
    index = build_knowledge_index(_records())
    results = HybridRetriever(index).search(query, top_k=20)
    assert expected_id in {item.record_id for item in results}
    context = GroundedContextAssembler(index).assemble(results, query=query)
    assert expected_id in {item.record_id for item in context.items}
    record = index.get_record(expected_id)
    assert record is not None
    assert _is_project_knowledge_record(record)
    assert record.evidence["verification"] == "external_source_verified"
    assert record.provenance[0]["source_type"] in {"external_research", "official_regulation", "official_law"}
    return record


def test_official_cbu_guidance_for_fake_profiles_and_otp_is_searchable():
    record = _assert_retrieved("OTP soxta profil zararli APK", "extref_cbu_fake_profiles")
    assert "cbu_warning_2025_03_17" in {
        source["source_id"] for source in record.evidence["sources"]
    }


def test_cbu_unauthorized_transaction_response_is_searchable():
    _assert_retrieved("men qilmagan tranzaksiya kartani bloklash", "extref_cbu_unauthorized_txn")


def test_pci_sensitive_authentication_data_guidance_is_searchable():
    _assert_retrieved("CVV PIN ma'lumotlarini avtorizatsiyadan keyin saqlash", "extref_pci_sad_storage")


def test_fatf_money_mule_typology_is_searchable_without_guilt_claim():
    record = _assert_retrieved("money mule aldov orqali bilmasdan jalb qilingan shaxs aybdor emas", "extref_fatf_mule_caution")
    assert "bilmasdan" in record.statement and "aldangan vositachi" in record.statement


def test_owasp_object_level_api_authorization_is_searchable():
    _assert_retrieved("API case id object level authorization", "extref_owasp_object_auth")


def test_external_reference_loader_rejects_unverified_records(tmp_path):
    document = {
        "profile_type": "external_reference_knowledge",
        "policy": {"author_approval_implied": False},
        "sources": [{
            "source_id": "s1",
            "url": "https://example.org/source",
        }],
        "records": [{
            "id": "extref_test",
            "concept_id": "c1",
            "canonical_concept_id": "c1",
            "domain": "finzanjir_architecture",
            "title": "Test",
            "statement": "Test evidence statement.",
            "aliases": [],
            "layer_refs": ["finzanjir_layer_01"],
            "evidence": {
                "status": "supported",
                "verification": "unverified",
                "classification": "external_reference",
                "sources": [{"source_id": "s1"}],
            },
            "provenance": [{"review_status": "external_source_verified"}],
            "reconciliation": {},
        }],
    }
    path = tmp_path / "external.json"
    path.write_text(json.dumps(document), encoding="utf-8")

    with pytest.raises(ValueError, match="verification state"):
        load_external_reference_records(path)


def test_runtime_index_loads_external_references_and_graph(monkeypatch):
    import finzanjir_ai.prototype.flow as flow

    graph = {
        "nodes": [
            {
                "id": f"layer_{number:02d}",
                "concept_id": f"finzanjir_layer_{number:02d}",
                "label": f"Layer {number}",
            }
            for number in range(1, 17)
        ],
        "edges": [],
    }
    monkeypatch.setattr(
        flow, "load_canonical_knowledge",
        lambda: {"records": [], "knowledge_graph": graph},
    )
    monkeypatch.setattr(flow, "load_author_profile_records", lambda: [])
    monkeypatch.setattr(flow, "load_project_principle_records", lambda: [])
    monkeypatch.setattr(flow, "load_external_reference_records", _records)

    index = flow.SystemFlow.demo_knowledge_index()

    assert index.get_record("extref_cbu_fake_profiles") is not None
    assert index.relation_index is not None
    assert "extref_cbu_fake_profiles" in index.related_record_ids_for_concept(
        "finzanjir_layer_11", relation="external_reference_for_layer"
    )
    assert "extref_uz_3759_transaction_antifraud" in index.related_record_ids_for_concept(
        "finzanjir_layer_08", relation="external_reference_for_layer"
    )


def test_karakalpak_aliases_retrieve_official_safety_guidance():
    _assert_retrieved(
        "jalǵan bank profili bir mártelik tastıyıqlaw kodı",
        "extref_cbu_fake_profiles",
    )


def test_russian_aliases_retrieve_unauthorized_transaction_guidance():
    _assert_retrieved(
        "несанкционированная операция чужое списание",
        "extref_cbu_unauthorized_txn",
    )


def test_uzbek_regulation_3759_scope_is_retrievable():
    _assert_retrieved(
        "3759 nizom qaysi tashkilotlarga masofaviy moliyaviy xizmatlar uchun qo‘llanadi",
        "extref_uz_3759_scope",
    )


def test_uzbek_regulation_3759_otp_and_biometric_controls_are_retrievable():
    _assert_retrieved(
        "OTP 59 soniya uch marta xato 15 daqiqa biometrik liveness",
        "extref_uz_3759_otp_biometric",
    )


def test_uzbek_regulation_3759_device_and_session_controls_are_retrievable():
    _assert_retrieved(
        "yangi qurilma faol sessiyalar 3 daqiqa parol tiklash biometrik",
        "extref_uz_3759_device_sessions",
    )


def test_uzbek_regulation_3759_transaction_antifraud_is_retrievable():
    _assert_retrieved(
        "tranzaksion antifrod to‘lovdan oldin yuboruvchi qabul qiluvchi sessiya VPN TOR",
        "extref_uz_3759_transaction_antifraud",
    )


def test_uzbek_regulation_3759_evidence_retention_is_retrievable():
    _assert_retrieved(
        "shubhali bloklangan operatsiya log sana vaqt xavf sababi 3 yil saqlash",
        "extref_uz_3759_evidence_retention",
    )


def test_uzbek_regulation_3759_online_credit_fraud_process_is_retrievable():
    _assert_retrieved(
        "nomimga onlayn kredit mikroqarz firibgarlik jabrlanuvchi ichki ishlar",
        "extref_uz_3759_online_credit_fraud",
    )


def test_karakalpak_regulation_question_retrieves_uzbek_3759_reference():
    _assert_retrieved(
        "3759 nizomı masofalı finanslıq xızmetler qaysı shólkemlerge tiyisli",
        "extref_uz_3759_scope",
    )


def test_external_graph_overlay_links_sourced_nodes_to_existing_layers_without_mutating_source():
    graph = {
        "nodes": [{"id": "layer_11", "concept_id": "finzanjir_layer_11", "label": "Incident response"}],
        "edges": [],
    }
    records = [{
        "id": "extref_example",
        "concept_id": "external_concept",
        "title": "External source record",
        "layer_refs": ["finzanjir_layer_11"],
    }]

    overlay = extend_knowledge_graph_with_external_references(graph, records)

    assert len(graph["nodes"]) == 1
    assert len(graph["edges"]) == 0
    assert overlay["edges"] == [{
        "from": "layer_11",
        "related_id": "external_extref_example",
        "relation": "external_reference_for_layer",
    }]


def test_external_graph_overlay_rejects_unknown_architecture_layers():
    graph = {
        "nodes": [{"id": "layer_11", "concept_id": "finzanjir_layer_11", "label": "Incident response"}],
        "edges": [],
    }
    records = [{
        "id": "extref_example",
        "concept_id": "external_concept",
        "title": "External source record",
        "layer_refs": ["finzanjir_layer_99"],
    }]

    with pytest.raises(ValueError, match="unknown FINZANJIR layer"):
        extend_knowledge_graph_with_external_references(graph, records)


def test_uzbek_personal_data_localization_categories_are_retrievable():
    _assert_retrieved(
        "O‘RQ-1125 biometrik genetik telekommunikatsiya ma’lumotlari O‘zbekistonda saqlash",
        "extref_uz_1125_data_residency",
    )


def test_uzbek_personal_data_cross_border_transfer_conditions_are_retrievable():
    _assert_retrieved(
        "O‘RQ-1125 shaxsiy ma’lumotlarni xorijiy serverda saqlash davlat reyestri standart shartnoma",
        "extref_uz_1125_cross_border_registry",
    )
