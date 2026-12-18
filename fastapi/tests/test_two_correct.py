"""Choice questions with 2 correct options, made in the MC step (lo/generator.py), scripted LLM."""

import json

import pytest

from lo_pipeline.lo import generator
from lo_pipeline.lo.generator import generate_mc_variants_batch, two_correct_options, wants_two_correct


def make_lo(i=1, **fields):
    lo = {"id": f"lo{i}", "type": "definition",
          "question": f"How is a Type I Error defined, and what is its other name? ({i})",
          "answer": "Rejecting a true null hypothesis; it is also called a False Positive.",
          "source_statement": "A Type I Error is rejecting a true H0, also called a False Positive."}
    lo.update(fields)
    return lo


CORRECT = ["A Type I Error is rejecting a true null hypothesis.", "A Type I Error is also called a False Positive."]
WRONG = ["A Type I Error is failing to reject a false null hypothesis.", "A Type I Error is also called a False Negative."]


@pytest.fixture(autouse=True)
def similarity(monkeypatch):
    """MiniLM replaced by a fixed value (0.0 = unrelated); a test sets value[0] to change it."""
    value = [0.0]
    monkeypatch.setattr(generator, "text_similarity", lambda a, b: value[0])
    return value


@pytest.fixture
def llm(monkeypatch):
    calls, answers = [], []

    def fake(messages, temperature=0.4, **kwargs):
        calls.append(messages[-1]["content"])
        return json.dumps(answers.pop(0))
    monkeypatch.setattr(generator, "call_llm", fake)
    return calls, answers


def test_about_the_share_of_los_is_chosen_and_always_the_same_ones():
    los = [make_lo(i) for i in range(400)]
    chosen = [wants_two_correct(lo, 0.3) for lo in los]
    assert 0.22 < sum(chosen) / len(los) < 0.38
    assert chosen == [wants_two_correct(lo, 0.3) for lo in los]  # same LO -> same choice
    assert not any(wants_two_correct(lo, 0.0) for lo in los)
    assert all(wants_two_correct(lo, 1.0) for lo in los)


def test_two_correct_options_in_a_fixed_order():
    options, correct, first = two_correct_options(make_lo(), CORRECT, WRONG + ["a third wrong one"])
    assert sorted(options) == sorted(CORRECT + WRONG)  # 2 + 2, extra distractors dropped
    assert [options[i] for i in correct] == sorted(CORRECT, key=options.index)
    assert options[first] == CORRECT[0]
    assert two_correct_options(make_lo(), CORRECT, WRONG) == (options, correct, first)


@pytest.mark.parametrize("correct, wrong", [
    (None, WRONG), (CORRECT[:1], WRONG), (CORRECT + ["third"], WRONG), ([CORRECT[0], CORRECT[0].upper()], WRONG),
    (CORRECT, WRONG[:1]), (CORRECT, "not a list"), (CORRECT, [CORRECT[0], WRONG[0]]), ([CORRECT[0], " "], WRONG),
])
def test_unusable_answers_are_refused(correct, wrong):
    assert two_correct_options(make_lo(), correct, wrong) is None


# Pairs from run 6 (thinkjava2.pdf, docs/jira task 15)
REWORDED_BY_WORDS = [
    ["Compile-time errors are separate from run-time errors and logic errors.",
     "Compile-time errors are distinct from run-time errors and logic errors."],
    ["The logical NOT operator", "The ! operator"],
]
GOOD_SPLITS = [
    ["The method reads a line of input from the keyboard.", "The method returns a String."],
    ["Interior cells have eight neighbors.", "Cells on edges and corners have fewer neighbors."],
    ["BigInteger can represent arbitrarily large integers.", "Its capacity is limited only by memory and processing speed."],
]


@pytest.mark.parametrize("correct", REWORDED_BY_WORDS)
def test_rewording_by_words_is_refused(correct):
    assert generator.content_word_overlap(*correct) >= generator.REWORDING_WORD_OVERLAP
    assert two_correct_options(make_lo(), correct, WRONG) is None


@pytest.mark.parametrize("correct", GOOD_SPLITS)
def test_good_splits_are_kept(correct, similarity):
    similarity[0] = 0.65  # MiniLM gave these 0.53-0.65 in run 6
    options, indices, _ = two_correct_options(make_lo(), correct, WRONG)
    assert sorted(options[i] for i in indices) == sorted(correct)


def test_rewording_by_similarity_is_refused(similarity):
    synonyms = ["The nested loop approach is less efficient.", "The nested loop approach has lower efficiency."]
    assert generator.content_word_overlap(*synonyms) < generator.REWORDING_WORD_OVERLAP  # words alone miss it
    similarity[0] = generator.REWORDING_SIMILARITY
    assert two_correct_options(make_lo(), synonyms, WRONG) is None
    similarity[0] = generator.REWORDING_SIMILARITY - 0.01
    assert two_correct_options(make_lo(), synonyms, WRONG) is not None


# (question, correct options) from generation 7 and run 6: one option only restates the question / the other
RESTATEMENTS = [
    ("Why does a class variable, which is declared within a class as static, maintain only one copy even when "
     "multiple objects are created?",
     ["Because it is declared as static, there is only one copy regardless of the number of objects.",
      "Because it is declared as static, there is only one copy of a class variable."]),
    ("A programmer writes a loop that iterates one time too many when processing a list. What specific "
     "programming mistake has occurred?",
     ["An off-by-one error has occurred.", "An off-by-one error is the mistake."]),
    ("What is the requirement for the list of items when using Binary Search to find an item?",
     ["The list must be a sorted list.", "The list must be a list of items."]),
]


@pytest.mark.parametrize("question, correct", RESTATEMENTS)
def test_option_that_adds_nothing_new_is_refused(question, correct, similarity):
    similarity[0] = 0.74  # MiniLM and word overlap alone let the first one through (0.74 / 0.67)
    assert generator.adds_nothing_new(*correct, question)
    assert two_correct_options(make_lo(question=question), correct, WRONG) is None


def test_good_split_adds_something_new_to_the_question(similarity):
    question = "What are the roles of the CPU and the RAM in a computer?"
    correct = ["Processors (CPUs) are used for calculations.", "Memory (RAM) is used for temporary information storage."]
    similarity[0] = 0.6
    assert not generator.adds_nothing_new(*correct, question)
    assert two_correct_options(make_lo(question=question), correct, WRONG) is not None


def test_failing_similarity_only_skips_that_check(monkeypatch):
    def broken(a, b):
        raise RuntimeError("embedding API down")
    monkeypatch.setattr(generator, "text_similarity", broken)
    assert generator.is_rewording(*REWORDED_BY_WORDS[0]) is True  # the word check still works
    assert generator.is_rewording(*GOOD_SPLITS[0]) is False


def test_refused_split_falls_back_to_one_correct_option(llm, monkeypatch):
    calls, answers = llm
    monkeypatch.setattr(generator, "wants_two_correct", lambda lo, share: True)
    los = [make_lo(1), make_lo(2), make_lo(3)]
    answers.append([
        {"lo": 1, "correct": REWORDED_BY_WORDS[0], "distractors": WRONG},                 # 2 distractors
        {"lo": 2, "correct": REWORDED_BY_WORDS[0], "distractors": WRONG + ["a third"]},   # 3 distractors
        {"lo": 3, "correct": REWORDED_BY_WORDS[0], "distractors": [WRONG[0], WRONG[0]]},  # 1 usable distractor
    ])
    answers.append([{"lo": 1, "correct": REWORDED_BY_WORDS[0], "distractors": [WRONG[0]]}])  # LO 3 asked again
    generate_mc_variants_batch(los, two_correct_share=1.0)
    assert len(calls) == 2 and make_lo(3)["question"] in calls[1] and make_lo(1)["question"] not in calls[1]

    first, second, third = los
    assert "mc_correct_indices" not in first and sorted(first["mc_options"]) == sorted([first["answer"]] + WRONG)
    assert first["mc_options"][first["mc_correct_index"]] == first["answer"]
    assert "mc_correct_indices" not in second and len(second["mc_options"]) == 4  # original 3 distractors used
    assert second["mc_options"][second["mc_correct_index"]] == second["answer"]
    assert "mc_options" not in third  # too few distractors twice: no choice question, as before


def test_batch_with_two_correct_los(llm, monkeypatch):
    calls, answers = llm
    monkeypatch.setattr(generator, "wants_two_correct", lambda lo, share: lo["id"] in ("lo1", "lo3"))
    los = [make_lo(1), make_lo(2), make_lo(3)]
    answers.append([
        {"lo": 1, "correct": CORRECT, "distractors": WRONG},
        {"lo": 2, "distractors": ["w1", "w2", "w3"]},
        {"lo": 3, "correct": CORRECT[:1], "distractors": ["w1", "w2", "w3"]},  # unusable split: 1 correct as before
    ])
    generate_mc_variants_batch(los, two_correct_share=0.3)

    assert len(los[0]["mc_correct_indices"]) == 2 and len(los[0]["mc_options"]) == 4
    assert "mc_correct_indices" not in los[1] and los[1]["mc_options"][los[1]["mc_correct_index"]] == los[1]["answer"]
    assert "mc_correct_indices" not in los[2] and len(los[2]["mc_options"]) == 4
    prompt = calls[0]
    assert prompt.count("[TWO CORRECT]") == 3  # LO 1, LO 3 and the instructions
    assert '{"lo": <n>, "correct": [' in prompt
    assert "If it states only ONE fact, do not split it" in prompt  # the LLM may decline
    assert "Never cut one sentence into two parts" in prompt and "Bad splits" in prompt


def test_declined_split_gets_the_normal_four_options(llm, monkeypatch):
    """A [TWO CORRECT] LO whose answer is one fact comes back like any other LO (3 distractors)."""
    calls, answers = llm
    monkeypatch.setattr(generator, "wants_two_correct", lambda lo, share: True)
    lo = make_lo(1)
    answers.append([{"lo": 1, "distractors": ["w1", "w2", "w3"]}])
    generate_mc_variants_batch([lo], two_correct_share=1.0)
    assert "mc_correct_indices" not in lo and len(lo["mc_options"]) == 4
    assert lo["mc_options"][lo["mc_correct_index"]] == lo["answer"]


def test_batch_without_two_correct_los_keeps_the_old_prompt(llm):
    calls, answers = llm
    answers.extend([[{"lo": 1, "distractors": ["w1", "w2", "w3"]}]] * 2)
    generate_mc_variants_batch([make_lo(1)], two_correct_share=0.0)
    generate_mc_variants_batch([make_lo(1)])  # default: no LO gets two correct options
    assert calls[0] == calls[1] and "TWO CORRECT" not in calls[0]
