from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Iterable, Mapping

from .relations import KnowledgeRelationIndex, build_knowledge_relation_index

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


@dataclass(frozen=True)
class NormalizedKnowledgeRecord:
    record_id: str
    concept_id: str
    statement: str
    aliases: tuple[str, ...]
    evidence: Any
    provenance: tuple[Any, ...]
    reconciliation: Any
    entity_id: str | None = None
    facet: str | None = None
    domain: str | None = None
    title: str | None = None
    structured_facts: Any = None

    @property
    def searchable_text(self) -> str:
        return " ".join((self.statement, *self.aliases))


@dataclass(frozen=True)
class KnowledgeIndex:
    records: tuple[NormalizedKnowledgeRecord, ...]
    _term_to_record_ids: dict[str, tuple[str, ...]]
    _concept_to_record_ids: dict[str, tuple[str, ...]]
    relation_index: KnowledgeRelationIndex | None = None

    def record_ids_for_term(self, term: str) -> tuple[str, ...]:
        return self._term_to_record_ids.get(_normalize_text(term), ())

    def record_ids_for_concept(self, concept_id: str) -> tuple[str, ...]:
        return self._concept_to_record_ids.get(str(concept_id), ())

    def related_record_ids_for_concept(
        self,
        concept_id: str,
        *,
        relation: str | None = None,
    ) -> tuple[str, ...]:
        """Return records linked by one explicit, directed graph relation."""
        if self.relation_index is None:
            return ()
        record_ids: list[str] = []
        for related_concept in self.relation_index.related_concept_ids(
            concept_id, relation=relation
        ):
            record_ids.extend(self.record_ids_for_concept(related_concept))
        return tuple(dict.fromkeys(record_ids))

    def get_record(self, record_id: str) -> NormalizedKnowledgeRecord | None:
        for record in self.records:
            if record.record_id == record_id:
                return record
        return None

    def records_for_entity(self, entity_id: str) -> tuple[NormalizedKnowledgeRecord, ...]:
        """Return records explicitly linked to one canonical entity."""
        return tuple(record for record in self.records if record.entity_id == entity_id)


def _normalize_text(value: str) -> str:
    return " ".join(str(value).strip().casefold().split())


def _tokens(value: str) -> tuple[str, ...]:
    return tuple(dict.fromkeys(token.casefold() for token in _TOKEN_RE.findall(value) if token.strip()))


def _as_aliases(value: Any) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (list, tuple)):
        return tuple(str(item) for item in value if item is not None and str(item).strip())
    return (str(value),)


def _as_provenance(value: Any) -> tuple[Any, ...]:
    if value is None:
        return ()
    if isinstance(value, list):
        return tuple(value)
    return (value,)


def normalize_record(record: Mapping[str, Any]) -> NormalizedKnowledgeRecord:
    """Create the stable runtime representation without changing source semantics."""
    record_id = str(record["id"])
    concept_id = str(record.get("canonical_concept_id") or record.get("concept_id"))
    statement = str(record.get("statement") or "").strip()
    aliases = _as_aliases(record.get("aliases"))
    return NormalizedKnowledgeRecord(
        record_id=record_id,
        concept_id=concept_id,
        statement=statement,
        aliases=aliases,
        evidence=record.get("evidence"),
        provenance=_as_provenance(record.get("provenance")),
        reconciliation=record.get("reconciliation"),
        entity_id=str(record["entity_id"]) if record.get("entity_id") else None,
        facet=str(record["facet"]) if record.get("facet") else None,
        domain=str(record["domain"]) if record.get("domain") else None,
        title=str(record["title"]) if record.get("title") else None,
        structured_facts=record.get("structured_facts"),
    )


def build_knowledge_index(
    records: Iterable[Mapping[str, Any]],
    *,
    relation_index: KnowledgeRelationIndex | None = None,
) -> KnowledgeIndex:
    """Build deterministic lexical and canonical-concept indexes in source order."""
    normalized = tuple(normalize_record(record) for record in records)
    term_ids: dict[str, list[str]] = {}
    concept_ids: dict[str, list[str]] = {}

    for record in normalized:
        concept_ids.setdefault(record.concept_id, []).append(record.record_id)
        for token in set(_tokens(record.searchable_text)):
            if token:
                term_ids.setdefault(token, []).append(record.record_id)

    return KnowledgeIndex(
        records=normalized,
        _term_to_record_ids={key: tuple(value) for key, value in term_ids.items()},
        _concept_to_record_ids={key: tuple(value) for key, value in concept_ids.items()},
        relation_index=relation_index,
    )


def build_index_from_document(document: Mapping[str, Any]) -> KnowledgeIndex:
    """Build the runtime index from a validated canonical corpus document."""
    records = document.get("records")
    if not isinstance(records, list):
        raise ValueError("Canonical knowledge records must be a list")
    graph = document.get("knowledge_graph")
    relation_index = build_knowledge_relation_index(graph) if graph is not None else None
    return build_knowledge_index(records, relation_index=relation_index)
