"""A malformed or incomplete LLM answer is asked for once more instead of losing content
(PRPR pilot 2026-12-17/18): learning objects, choice options, names and the answer-leak review."""
import json

from lo_pipeline.lo import generator
from lo_pipeline.questions import echub, leaks


def lo(n):
    return {"id": f"l{n}", "type": "fact", "question": f"Q{n}?", "answer": f"Answer {n}", "hint": "H",
            "source_statement": f"S{n}"}


class Answers:
    """Fake call_llm: returns the given answers in order and keeps the prompts."""
    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def __call__(self, messages, **kw):
        self.prompts.append(messages[-1]["content"])
        return self.answers.pop(0)


def test_units_without_a_usable_lo_are_asked_for_once_more(monkeypatch):
    units = [{"type": "fact", "statement": f"S{n}"} for n in (1, 2, 3)]
    fake = Answers(json.dumps([lo(1), "broken", {"answer": "no question"}]), json.dumps([lo(2), lo(3)]))
    monkeypatch.setattr(generator, "call_llm", fake)
    results = generator.generate_learning_object_batch(units, batch_size=5)
    assert [r["question"] for r in results] == ["Q1?", "Q2?", "Q3?"]
    assert "Statement: S1" not in fake.prompts[1] and "Statement: S2" in fake.prompts[1]


def test_a_unit_broken_twice_is_skipped(monkeypatch):
    units = [{"type": "fact", "statement": "S1"}]
    monkeypatch.setattr(generator, "call_llm", Answers("not json", "[\"still broken\"]"))
    assert generator.generate_learning_object_batch(units, batch_size=5) == [None]


def test_los_without_options_are_asked_for_once_more(monkeypatch):
    fake = Answers(json.dumps(["oops", {"lo": 2, "distractors": ["a", "b", "c"]}]),
                   json.dumps([{"lo": 1, "distractors": ["x", "y", "z"]}]))
    monkeypatch.setattr(generator, "call_llm", fake)
    los = generator.generate_mc_variants_batch([lo(1), lo(2)], batch_size=5, two_correct_share=0)
    assert all(len(x["mc_options"]) == 4 for x in los)
    assert "Q1?" in fake.prompts[1] and "Q2?" not in fake.prompts[1]


def test_names_are_asked_for_once_more(monkeypatch):
    good = json.dumps([{"name": "Meno", "time_to_handle": 60, "time_to_explain": 30}])
    fake = Answers("{ broken", good)
    monkeypatch.setattr(echub, "call_llm", fake)
    los = echub.enrich_learning_objects([lo(1)], batch_size=10, language="sk")
    assert los[0]["generated_name"] == "Meno" and len(fake.prompts) == 2


def test_unchecked_los_are_reviewed_once_more(monkeypatch):
    fake = Answers(json.dumps([{"item": 1, "name_reveals": False, "hint_reveals": False}]),
                   json.dumps([{"item": 1, "name_reveals": False, "hint_reveals": False}]))
    monkeypatch.setattr(leaks, "call_llm", fake)
    los = [dict(lo(1), generated_name="N1"), dict(lo(2), generated_name="N2")]
    counts = leaks.fix_answer_leaks(los, batch_size=10)
    assert counts["checked"] == 2 and counts["unchecked"] == 0
    assert "Q2?" in fake.prompts[1] and "Q1?" not in fake.prompts[1]
