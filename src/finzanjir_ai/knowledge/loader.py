from pathlib import Path
import json

from .schema import validate_canonical_v06

DEFAULT_KNOWLEDGE_PATH = Path("data/canonical_knowledge_v0.6.json")
DEFAULT_AUTHOR_PROFILE_PATH = Path("data/author_profile_v1.json")
DEFAULT_PROJECT_PRINCIPLES_PATH = Path("data/project_principles_v1.json")


def knowledge_path() -> Path:
    return DEFAULT_KNOWLEDGE_PATH


def load_author_profile_records(path: Path | None = None) -> list[dict]:
    """Load the separately governed, author-confirmed biography layer."""
    target = path or DEFAULT_AUTHOR_PROFILE_PATH
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8") as handle:
        document = json.load(handle)
    if not isinstance(document, dict) or document.get("profile_type") != "author_biography":
        raise ValueError("Author profile must declare profile_type=author_biography")
    records = document.get("records")
    if not isinstance(records, list):
        raise ValueError("Author profile records must be a list")
    required = {
        "id", "concept_id", "canonical_concept_id", "statement", "aliases",
        "evidence", "provenance", "reconciliation",
    }
    seen = set()
    for index, record in enumerate(records):
        if not isinstance(record, dict) or required.difference(record):
            raise ValueError(f"Author profile record {index} is incomplete")
        if not str(record["id"]).startswith("author_"):
            raise ValueError(f"Author profile record {index} must use an author_ ID")
        if record["id"] in seen:
            raise ValueError(f"Duplicate author profile record ID: {record['id']}")
        seen.add(record["id"])
        if record["evidence"].get("verification") != "author_confirmed":
            raise ValueError(f"Author profile record {record['id']} is not author-confirmed")
    return records


def load_project_principle_records(path: Path | None = None) -> list[dict]:
    """Load author-confirmed project principles and future requirements separately from canonical v0.6."""
    target = path or DEFAULT_PROJECT_PRINCIPLES_PATH
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8") as handle:
        document = json.load(handle)
    if not isinstance(document, dict) or document.get("profile_type") != "project_principles":
        raise ValueError("Project principles must declare profile_type=project_principles")
    records = document.get("records")
    if not isinstance(records, list):
        raise ValueError("Project principle records must be a list")
    required = {
        "id", "concept_id", "canonical_concept_id", "statement", "aliases",
        "evidence", "provenance", "reconciliation",
    }
    seen = set()
    for index, record in enumerate(records):
        if not isinstance(record, dict) or required.difference(record):
            raise ValueError(f"Project principle record {index} is incomplete")
        if not str(record["id"]).startswith("project_"):
            raise ValueError(f"Project principle record {index} must use a project_ ID")
        if record["id"] in seen:
            raise ValueError(f"Duplicate project principle record ID: {record['id']}")
        seen.add(record["id"])
        evidence = record.get("evidence")
        if not isinstance(evidence, dict) or evidence.get("verification") != "author_confirmed":
            raise ValueError(f"Project principle record {record['id']} is not author-confirmed")
    return records


def load_canonical_knowledge(path: Path | None = None) -> dict:
    target = path or knowledge_path()
    with target.open("r", encoding="utf-8") as handle:
        document = json.load(handle)
    validate_canonical_v06(document)
    return document


def load_external_reference_records(path: Path | None = None) -> list[dict]:
    """Load source-checked external guidance without promoting it to author policy."""
    target = path or Path("data/external_reference_knowledge_v1.json")
    if not target.exists():
        return []
    with target.open("r", encoding="utf-8") as handle:
        document = json.load(handle)
    if not isinstance(document, dict) or document.get("profile_type") != "external_reference_knowledge":
        raise ValueError("External references must declare profile_type=external_reference_knowledge")
    if document.get("policy", {}).get("author_approval_implied") is not False:
        raise ValueError("External references must not imply author approval")
    records = document.get("records")
    sources = document.get("sources")
    if not isinstance(records, list) or not isinstance(sources, list):
        raise ValueError("External reference records and sources must be lists")
    source_ids = {
        str(source.get("source_id"))
        for source in sources
        if isinstance(source, dict) and source.get("source_id") and str(source.get("url", "")).startswith("https://")
    }
    if len(source_ids) != len(sources):
        raise ValueError("Every external source must have a unique ID and HTTPS URL")
    required = {
        "id", "concept_id", "canonical_concept_id", "domain", "title", "statement",
        "aliases", "layer_refs", "evidence", "provenance", "reconciliation",
    }
    seen: set[str] = set()
    for position, record in enumerate(records):
        if not isinstance(record, dict) or required.difference(record):
            raise ValueError(f"External reference record {position} is incomplete")
        record_id = str(record["id"])
        if not record_id.startswith("extref_") or record_id in seen:
            raise ValueError(f"Invalid or duplicate external reference ID: {record_id}")
        seen.add(record_id)
        layer_refs = record.get("layer_refs")
        valid_layers = {f"finzanjir_layer_{number:02d}" for number in range(1, 17)}
        if (
            not isinstance(layer_refs, list)
            or not layer_refs
            or len(set(layer_refs)) != len(layer_refs)
            or any(layer not in valid_layers for layer in layer_refs)
        ):
            raise ValueError(f"External reference {record_id} has invalid FINZANJIR layer_refs")
        if record.get("domain") != "finzanjir_architecture":
            raise ValueError(f"External reference {record_id} has an invalid domain")
        evidence = record.get("evidence")
        if not isinstance(evidence, dict):
            raise ValueError(f"External reference {record_id} has invalid evidence metadata")
        if (
            evidence.get("status") != "supported"
            or evidence.get("verification") != "external_source_verified"
            or evidence.get("classification") != "external_reference"
        ):
            raise ValueError(f"External reference {record_id} has an invalid verification state")
        referenced_sources = evidence.get("sources")
        if not isinstance(referenced_sources, list) or not referenced_sources:
            raise ValueError(f"External reference {record_id} must cite at least one source")
        if any(
            not isinstance(source, dict) or source.get("source_id") not in source_ids
            for source in referenced_sources
        ):
            raise ValueError(f"External reference {record_id} cites an unknown source")
        provenance = record.get("provenance")
        if not isinstance(provenance, list) or not provenance or any(
            not isinstance(item, dict) or item.get("review_status") != "external_source_verified"
            for item in provenance
        ):
            raise ValueError(f"External reference {record_id} is missing external provenance")
    return records
