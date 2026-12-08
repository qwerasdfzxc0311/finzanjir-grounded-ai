from finzanjir_ai.answer.generator import GroundedAnswerGenerator
from finzanjir_ai.retrieval.grounding import GroundedContext, GroundedContextItem


class FakeProvider:
    def __init__(self, response):
        self.response = response
        self.last_prompt = None

    def generate_json(self, **kwargs):
        self.last_prompt = kwargs
        return self.response


def _context():
    return GroundedContext(items=(
        GroundedContextItem(
            record_id="ck-protect",
            concept_id="concept-protect",
            statement="FINZANJIR moliyaviy xavflarni aniqlash va fuqarolar mablag'ini himoya qilishga yordam beradi.",
            score=0.92,
            provenance=({"source": "canonical-v0.6"},),
            evidence={"status": "supported"},
            aliases=("moliyaviy xavfsizlik", "firibgarlikdan himoya"),
        ),
        GroundedContextItem(
            record_id="ck-human",
            concept_id="concept-human",
            statement="Muhim holatlar vakolatli mutaxassis tomonidan ko'rib chiqiladi.",
            score=0.84,
            provenance=({"source": "canonical-v0.6"},),
            evidence={"status": "supported"},
        ),
    ))


def test_answer_generator_uses_model_for_natural_long_form_grounded_answer():
    provider = FakeProvider({
        "answer": "FINZANJIR moliyaviy xavf belgilarini aniqlashga yordam beradi. "
                  "Shubhali holatlar dalillar bilan tekshiriladi va zarur bo'lsa mutaxassisga yuboriladi.",
        "used_record_ids": ["ck-protect", "not-in-context"],
        "evidence_gaps": [],
    })
    result = GroundedAnswerGenerator(provider).generate("Bu tizim pulimni qanday himoya qiladi?", _context())
    assert result.abstained is False
    assert "moliyaviy xavf belgilarini" in result.answer
    assert result.citations == ("ck-protect",)
    assert result.generation_mode == "model"
    assert result.provider_status == "ready"
    assert "faqat berilgan tasdiqlangan loyiha dalillari" in provider.last_prompt["system"].casefold()


def test_model_answer_without_an_allowlisted_source_cannot_claim_grounding():
    for cited_ids in ([], ["invented-record"], None):
        provider = FakeProvider({
            "answer": "FINZANJIR barcha firibgarlikni kafolatli to‘xtatadi.",
            "used_record_ids": cited_ids,
            "evidence_gaps": [],
        })
        result = GroundedAnswerGenerator(provider).generate(
            "Bu tizim pulimni qanday himoya qiladi?", _context()
        )

        assert result.generation_mode != "model"
        assert result.provider_status == "invalid_grounding"
        assert set(result.citations).issubset({"ck-protect", "ck-human"})
        assert "kafolatli to‘xtatadi" not in result.answer


def test_answer_generator_fallback_keeps_source_statements_readable():
    result = GroundedAnswerGenerator().generate("FINZANJIR nima qiladi?", _context())
    assert result.abstained is False
    assert "1. FINZANJIR" in result.answer
    assert "Muhim holatlar" not in result.answer
    assert result.citations == ("ck-protect",)


def test_long_raw_source_is_not_dumped_when_model_provider_is_unavailable():
    context = GroundedContext(items=(
        GroundedContextItem(
            record_id="ck-long",
            concept_id="concept-long",
            statement="Muallifning uzoq izohi. " * 100,
            score=0.92,
            provenance=({"source": "canonical-v0.6"},),
            evidence={"status": "supported"},
        ),
    ))
    result = GroundedAnswerGenerator().generate("FINZANJIR nima?", context)
    assert result.abstained is True
    assert result.generation_mode == "fallback_refused_unmatched_long_source"
    assert result.provider_status == "not_configured"
    assert "Muallifning uzoq izohi." not in result.answer
    assert result.citations == ("ck-long",)
