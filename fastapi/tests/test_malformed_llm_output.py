"""Malformed elements in the LLM's JSON arrays must not crash a job (PRPR pilot 2026-12-17/18:
AttributeError in the MC step, KeyError 'question' after a regeneration)."""
import json

from lo_pipeline.graph import builder
from lo_pipeline.lo import evaluator, generator
from lo_pipeline.lo.generator import _align_to_units
from lo_pipeline.lo.postprocess import postprocess_lo


def lo(n):
    return {"id": f"l{n}", "type": "fact", "question": f"Q{n}?", "answer": f"Answer {n}", "hint": "H",
            "source_statement": f"S{n}"}


def test_a_generated_lo_without_question_counts_as_missing():
    units = [{"statement": "S1"}, {"statement": "S2"}]
    assert _align_to_units(units, [{"answer": "A"}, lo(2)]) == [None, lo(2)]
    assert _align_to_units(units, ["text", lo(2)]) == [None, lo(2)]


def test_postprocess_fills_missing_source_statement_and_hint():
    out = postprocess_lo({"question": "Q?", "answer": "A."}, {"statement": "S.", "type": "rule"})
    assert out["source_statement"] == "S." and isinstance(out["hint"], str) and out["type"] == "rule"


def test_mc_batch_skips_elements_that_are_not_objects(monkeypatch):
    answer = json.dumps(["oops", {"lo": "1"}, {"lo": 1, "distractors": ["D1", "D2", 3, "D3"]}])
    monkeypatch.setattr(generator, "call_llm", lambda messages, **kw: answer)
    los = generator.generate_mc_variants_batch([lo(1)], batch_size=5, two_correct_share=0)
    assert len(los[0]["mc_options"]) == 4 and "Answer 1" in los[0]["mc_options"]


def test_graph_and_evaluation_skip_elements_that_are_not_objects(monkeypatch):
    monkeypatch.setattr(builder, "call_llm", lambda messages, **kw: json.dumps(
        ["x", {"pair": "1"}, {"pair": 1, "is_prerequisite": True, "confidence": "high"}]))
    assert builder.verify_prerequisites_batched([("l1", "l2")], [lo(1), lo(2)]) == [("l1", "l2")]
    monkeypatch.setattr(evaluator, "call_llm", lambda messages, **kw: json.dumps(["x", {"faithfulness": 5}]))
    results = evaluator.evaluate_learning_objects_batch([lo(1), lo(2)], model="m", batch_size=2)
    assert "l2" in {r["lo_id"] for r in results} and all(isinstance(r, dict) for r in results)
