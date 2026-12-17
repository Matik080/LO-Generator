"""An LO without "type" (OOP unit 7, 2026-12-17: the LLM left it out, the graph stage failed with KeyError)."""
import json

from lo_pipeline.graph import builder
from lo_pipeline.lo.postprocess import postprocess_lo


def test_missing_type_is_taken_from_the_unit():
    lo = postprocess_lo({"question": "Q?", "answer": "A.", "hint": "H", "source_statement": "S."},
                        {"type": "rule", "source_title": "x.pdf", "source_page": 2})
    assert lo["type"] == "rule"
    kept = postprocess_lo({"type": "fact", "question": "Q?", "answer": "A.", "hint": "H", "source_statement": "S."},
                          {"type": "rule"})
    assert kept["type"] == "fact"


def test_graph_verification_works_without_type(monkeypatch):
    sent = []
    def fake(messages, **kw):
        sent.append(messages[-1]["content"])
        return json.dumps([{"pair": 1, "is_prerequisite": True, "confidence": "high"}])
    monkeypatch.setattr(builder, "call_llm", fake)
    los = [{"id": "a", "question": "QA", "answer": "AA"}, {"id": "b", "type": "rule", "question": "QB", "answer": "AB"}]
    assert builder.verify_prerequisites_batched([("a", "b")], los) == [("a", "b")]
    assert "[fact] Q: QA" in sent[0] and "[rule] Q: QB" in sent[0]
