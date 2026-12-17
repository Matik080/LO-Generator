"""Names and hints that give the answer away (pilot 2026-12-16): LLM review, replacements, guard."""
import json

from lo_pipeline.questions import leaks


def simula():
    return {"id": "s1", "question": "Aký procedurálny jazyk bol základom Simuly 67?", "answer": "Algol 60",
            "mc_options": ["Lisp 1.5", "Fortran 77", "PL/I", "Algol 60"], "mc_correct_index": 3,
            "generated_name": "Simula 67 a jazyk Algol 60",
            "hint": "Hľadajte jazyk Algol 60. [Source: vranic.pdf, p. 3]"}


def answer_with(monkeypatch, reviews, sent=None):
    def fake(messages, **kw):
        if sent is not None:
            sent.append(messages[-1]["content"])
        return json.dumps(reviews, ensure_ascii=False)
    monkeypatch.setattr(leaks, "call_llm", fake)


def test_revealing_name_and_hint_are_replaced_and_the_source_stays(monkeypatch):
    sent = []
    answer_with(monkeypatch, [{"name_reveals": True, "hint_reveals": True, "name": "Predchodca Simuly",
                               "hint": "Myslite na jazyky z konca 50. rokov."}], sent)
    lo = simula()
    counts = leaks.fix_answer_leaks([lo])
    assert lo["generated_name"] == "Predchodca Simuly"
    assert lo["hint"] == "Myslite na jazyky z konca 50. rokov. [Source: vranic.pdf, p. 3]"
    assert "Correct answer: Algol 60" in sent[0] and "Name: Simula 67 a jazyk Algol 60" in sent[0]
    assert counts["names"] == counts["hints"] == 1 and counts["checked"] == 1
    assert {"id": "s1", "field": "name", "old": "Simula 67 a jazyk Algol 60", "new": "Predchodca Simuly"} \
        in counts["replaced"]


def test_a_replacement_bringing_in_an_answer_word_is_dropped(monkeypatch):
    # a real rewrite: "... od ALGOLU" for the answer "Algol 60"
    lo = simula()
    lo["hint"] = "Hľadajte predchodcu Simuly 67. [Source: vranic.pdf, p. 3]"
    answer_with(monkeypatch, [{"name_reveals": True, "hint_reveals": True, "name": "Jazyky rodiny Algolu",
                               "hint": "Patril do rodiny jazykov odvodených od ALGOLU."}])
    counts = leaks.fix_answer_leaks([lo])
    assert lo["generated_name"] is None and lo["hint"] == "[Source: vranic.pdf, p. 3]"
    assert counts["names_dropped"] == counts["hints_dropped"] == 1


def test_words_shared_with_the_question_or_wrong_options_are_no_answer_words():
    lo = simula()
    assert leaks.answer_words_in("Predchodca Simuly 67 a jazyky ako Fortran", lo) == set()
    assert leaks.answer_words_in("Rok 1960 a ALGOL", lo) == {"algol"}  # "60" only exactly


def test_nothing_changes_when_nothing_reveals_or_the_answer_is_unusable(monkeypatch):
    answer_with(monkeypatch, [{"name_reveals": False, "hint_reveals": False}])
    lo = simula()
    assert leaks.fix_answer_leaks([lo])["replaced"] == [] and lo == simula()
    answer_with(monkeypatch, [])  # wrong count
    counts = leaks.fix_answer_leaks([lo])
    assert counts["unchecked"] == 1 and lo == simula()


def test_open_questions_show_the_answer_and_two_correct_options_both():
    assert leaks.correct_answer({"answer": "Zapuzdrenie."}) == "Zapuzdrenie."
    lo = {"mc_options": ["a", "b", "c", "d"], "mc_correct_indices": [0, 2], "mc_correct_index": 0}
    assert leaks.correct_answer(lo) == "a | c"


def test_a_partial_answer_is_applied_by_item_number(monkeypatch):
    # OOP pilot 2026-12-17: Qwen answered only for the flagged items, the whole batch stayed unchecked
    first, second = simula(), simula()
    second["id"] = "s2"
    answer_with(monkeypatch, [{"item": 2, "name_reveals": True, "hint_reveals": False, "name": "Predchodca Simuly"}])
    counts = leaks.fix_answer_leaks([first, second])
    assert second["generated_name"] == "Predchodca Simuly" and first == simula()
    assert counts["checked"] == 1 and counts["unchecked"] == 1
