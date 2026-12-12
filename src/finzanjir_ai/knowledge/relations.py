"""Validated access to the canonical, curated knowledge graph."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


class KnowledgeGraphError(ValueError):
    """Malformed or dangling canonical graph data."""


@dataclass(frozen=True)
class KnowledgeGraphNode:
    node_id: str
    concept_id: str
    label: str


@dataclass(frozen=True)
class KnowledgeGraphEdge:
    source_id: str
    target_id: str
    relation: str


@dataclass(frozen=True)
class KnowledgeRelationIndex:
    nodes: tuple[KnowledgeGraphNode, ...]
    edges: tuple[KnowledgeGraphEdge, ...]
    _node_by_id: dict[str, KnowledgeGraphNode]
    _node_ids_by_concept: dict[str, tuple[str, ...]]
    _outgoing_by_node: dict[str, tuple[KnowledgeGraphEdge, ...]]

    def related_concept_ids(self, concept_id: str, *, relation: str | None = None) -> tuple[str, ...]:
        """Return only explicitly linked, outgoing concepts (one hop)."""
        output: list[str] = []
        seen: set[str] = set()
        for node_id in self._node_ids_by_concept.get(str(concept_id), ()):
            for edge in self._outgoing_by_node.get(node_id, ()):
                if relation is not None and edge.relation != relation:
                    continue
                target = self._node_by_id[edge.target_id]
                if target.concept_id == concept_id or target.concept_id in seen:
                    continue
                seen.add(target.concept_id)
                output.append(target.concept_id)
        return tuple(output)

    def related_node_labels(self, concept_id: str, *, relation: str | None = None) -> tuple[tuple[str, str, str], ...]:
        """Return target node id, label and relation for explainable expansion."""
        output: list[tuple[str, str, str]] = []
        seen: set[tuple[str, str]] = set()
        for node_id in self._node_ids_by_concept.get(str(concept_id), ()):
            for edge in self._outgoing_by_node.get(node_id, ()):
                if relation is not None and edge.relation != relation:
                    continue
                target = self._node_by_id[edge.target_id]
                key = (target.node_id, edge.relation)
                if key not in seen:
                    seen.add(key)
                    output.append((target.node_id, target.label, edge.relation))
        return tuple(output)


def build_knowledge_relation_index(graph: Any) -> KnowledgeRelationIndex:
    """Validate and index the explicit graph embedded in a canonical document."""
    if not isinstance(graph, Mapping):
        raise KnowledgeGraphError("knowledge_graph must be an object")
    raw_nodes, raw_edges = graph.get("nodes"), graph.get("edges")
    if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
        raise KnowledgeGraphError("knowledge_graph nodes and edges must be lists")

    nodes: list[KnowledgeGraphNode] = []
    node_by_id: dict[str, KnowledgeGraphNode] = {}
    node_ids_by_concept: dict[str, list[str]] = {}
    for position, raw in enumerate(raw_nodes):
        if not isinstance(raw, Mapping):
            raise KnowledgeGraphError(f"graph node {position} must be an object")
        node_id = str(raw.get("id") or "").strip()
        concept_id = str(raw.get("concept_id") or "").strip()
        label = str(raw.get("label") or "").strip()
        if not node_id or not concept_id or not label:
            raise KnowledgeGraphError(f"graph node {position} requires id, concept_id and label")
        if node_id in node_by_id:
            raise KnowledgeGraphError(f"duplicate graph node id: {node_id}")
        node = KnowledgeGraphNode(node_id, concept_id, label)
        nodes.append(node)
        node_by_id[node_id] = node
        node_ids_by_concept.setdefault(concept_id, []).append(node_id)

    edges: list[KnowledgeGraphEdge] = []
    outgoing: dict[str, list[KnowledgeGraphEdge]] = {}
    for position, raw in enumerate(raw_edges):
        if not isinstance(raw, Mapping):
            raise KnowledgeGraphError(f"graph edge {position} must be an object")
        source_id = str(raw.get("from") or "").strip()
        target_id = str(raw.get("related_id") or "").strip()
        relation = str(raw.get("relation") or "").strip()
        if not source_id or not target_id or not relation:
            raise KnowledgeGraphError(f"graph edge {position} requires from, related_id and relation")
        if source_id not in node_by_id or target_id not in node_by_id:
            raise KnowledgeGraphError(f"graph edge {position} references an unknown node: {source_id} -> {target_id}")
        edge = KnowledgeGraphEdge(source_id, target_id, relation)
        edges.append(edge)
        outgoing.setdefault(source_id, []).append(edge)

    return KnowledgeRelationIndex(
        nodes=tuple(nodes),
        edges=tuple(edges),
        _node_by_id=node_by_id,
        _node_ids_by_concept={key: tuple(value) for key, value in node_ids_by_concept.items()},
        _outgoing_by_node={key: tuple(value) for key, value in outgoing.items()},
    )


def extend_knowledge_graph_with_external_references(
    graph: Any,
    records: list[Mapping[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Create an in-memory overlay linking sourced references to canonical layers.

    The canonical graph object is copied and never mutated. External-reference
    nodes are added only to the runtime graph and connect to existing layer
    concepts through explicit 'external_reference_for_layer' edges.
    """
    if not isinstance(graph, Mapping):
        raise KnowledgeGraphError("knowledge_graph must be an object")
    raw_nodes, raw_edges = graph.get("nodes"), graph.get("edges")
    if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list):
        raise KnowledgeGraphError("knowledge_graph nodes and edges must be lists")

    nodes = [dict(node) for node in raw_nodes]
    edges = [dict(edge) for edge in raw_edges]
    layer_node_by_concept = {
        str(node.get("concept_id")): str(node.get("id"))
        for node in nodes
        if isinstance(node, Mapping) and str(node.get("concept_id", "")).startswith("finzanjir_layer_")
    }
    node_ids = {str(node.get("id")) for node in nodes}
    for record in records:
        if not isinstance(record, Mapping):
            raise KnowledgeGraphError("external reference must be an object")
        record_id = str(record.get("id") or "").strip()
        concept_id = str(record.get("concept_id") or "").strip()
        label = str(record.get("title") or "").strip()
        layer_refs = record.get("layer_refs")
        if not record_id.startswith("extref_") or not concept_id or not label:
            raise KnowledgeGraphError("external reference requires extref ID, concept_id and title")
        if not isinstance(layer_refs, list) or not layer_refs:
            raise KnowledgeGraphError(f"external reference {record_id} requires layer_refs")
        external_node_id = f"external_{record_id}"
        if external_node_id in node_ids:
            raise KnowledgeGraphError(f"duplicate external graph node: {external_node_id}")
        nodes.append({"id": external_node_id, "concept_id": concept_id, "label": label})
        node_ids.add(external_node_id)
        seen_layers: set[str] = set()
        for layer_concept in layer_refs:
            layer_concept = str(layer_concept)
            if layer_concept in seen_layers:
                continue
            seen_layers.add(layer_concept)
            layer_node_id = layer_node_by_concept.get(layer_concept)
            if layer_node_id is None:
                raise KnowledgeGraphError(
                    f"external reference {record_id} points to unknown FINZANJIR layer: {layer_concept}"
                )
            edges.append({
                "from": layer_node_id,
                "related_id": external_node_id,
                "relation": "external_reference_for_layer",
            })
    return {"nodes": nodes, "edges": edges}
