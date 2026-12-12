import pytest

from finzanjir_ai.knowledge.index import build_index_from_document, build_knowledge_index
from finzanjir_ai.knowledge.relations import KnowledgeGraphError, build_knowledge_relation_index


def _graph():
    return {
        "nodes": [
            {"id": "layer_01", "concept_id": "concept_evidence", "label": "Dalil va manba"},
            {"id": "layer_02", "concept_id": "concept_quality", "label": "Ma'lumot sifati"},
            {"id": "layer_03", "concept_id": "concept_risk", "label": "Xavf va noaniqlik"},
        ],
        "edges": [
            {"from": "layer_01", "related_id": "layer_02", "relation": "adjacent_control_layer"},
            {"from": "layer_02", "related_id": "layer_03", "relation": "adjacent_control_layer"},
            {"from": "layer_01", "related_id": "layer_03", "relation": "requires_review"},
        ],
    }


def test_relation_index_traverses_only_explicit_one_hop_edges():
    graph = build_knowledge_relation_index(_graph())
    assert graph.related_concept_ids("concept_evidence") == ("concept_quality", "concept_risk")
    assert graph.related_concept_ids("concept_evidence", relation="requires_review") == ("concept_risk",)


def test_relation_index_exposes_labels_and_relation_for_explanations():
    graph = build_knowledge_relation_index(_graph())
    assert graph.related_node_labels("concept_evidence") == (
        ("layer_02", "Ma'lumot sifati", "adjacent_control_layer"),
        ("layer_03", "Xavf va noaniqlik", "requires_review"),
    )


def test_relation_index_rejects_dangling_edges():
    graph = _graph()
    graph["edges"].append({"from": "layer_01", "related_id": "missing", "relation": "unknown"})
    with pytest.raises(KnowledgeGraphError, match="unknown node"):
        build_knowledge_relation_index(graph)


def test_document_index_attaches_graph_without_changing_records():
    document = {
        "records": [
            {"id": "r1", "concept_id": "concept_evidence", "canonical_concept_id": "concept_evidence",
             "statement": "Dalil manbasi tekshiriladi.", "aliases": [], "evidence": {"status": "supported"},
             "provenance": [], "reconciliation": {}},
            {"id": "r2", "concept_id": "concept_quality", "canonical_concept_id": "concept_quality",
             "statement": "Ma'lumot sifati baholanadi.", "aliases": [], "evidence": {"status": "supported"},
             "provenance": [], "reconciliation": {}},
        ],
        "knowledge_graph": _graph(),
    }
    index = build_index_from_document(document)
    assert index.record_ids_for_concept("concept_evidence") == ("r1",)
    assert index.related_record_ids_for_concept("concept_evidence") == ("r2",)
    assert document["records"][0]["statement"] == "Dalil manbasi tekshiriladi."


def test_plain_record_index_remains_compatible_without_graph():
    index = build_knowledge_index([])
    assert index.related_record_ids_for_concept("missing") == ()
