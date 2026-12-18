"""
Question names and hints that give the answer away (pilot 2026-12-16: the name "Prvý objektovo-orientovaný
jazyk Simula 67" for "which language was the first OO one?", the hint "... jazyka Algol 60" for "what was
it based on?", the name "Kapsling ..." for "which principle does this class show?" -> encapsulation).

An LLM review, not a word check: the choice options repeat whole sentences, so a word check flagged ~25 %
of the names and hints of a 42-page run, mostly for harmless words, and still missed paraphrases.
Per batch the LLM sees the question, the correct answer, the name and the hint, says which of them give the
answer away and writes a replacement only for those. A replacement that is missing, or that contains a
word of the answer (a rewrite said "... od ALGOLU" for the answer "Algol 60"), is dropped: the name (the output then uses the question text) or the hint text (the source reference stays).
Answer words: words of the correct answer that are in neither the question nor a wrong option, compared
without case and diacritics by their first 5 letters (Slovak endings), numbers exactly.
"""
import logging
import re
import unicodedata

from lo_pipeline.llm.json_load import parse_json
from lo_pipeline.llm.service import call_llm

logger = logging.getLogger(__name__)

HINT_SOURCE = "[Source:"


def _correct_and_wrong(lo: dict) -> tuple:
    """([correct option(s)], [wrong options]) of a choice question, otherwise ([answer], [])."""
    options = lo.get("mc_options") or []
    correct = lo.get("mc_correct_indices")
    if not (isinstance(correct, list) and correct and all(isinstance(i, int) and 0 <= i < len(options) for i in correct)):
        index = lo.get("mc_correct_index")
        correct = [index] if isinstance(index, int) and 0 <= index < len(options) else []
    if not correct:
        return [str(lo.get("answer") or "")], []
    return [str(options[i]) for i in correct], [str(o) for i, o in enumerate(options) if i not in correct]


def correct_answer(lo: dict) -> str:
    """The correct option(s) of a choice question, otherwise the answer."""
    return " | ".join(_correct_and_wrong(lo)[0])


def _words(text: str) -> set:
    """Keys of the words that count: numbers, and the first 5 letters of words with 4+ letters."""
    folded = "".join(ch for ch in unicodedata.normalize("NFKD", str(text or "").lower())
                     if not unicodedata.combining(ch))
    return {w if w.isdigit() else w[:5] for w in re.findall(r"[^\W_]+", folded) if w.isdigit() or len(w) >= 4}


def answer_words_in(text: str, lo: dict) -> set:
    """Answer words (see the module docstring) that `text` contains. On a 42-page run this dropped 7 of 36
    replacements: 5 leaks (also paraphrases like "Zoskupenie dát a správ" for encapsulation), 2 harmless."""
    correct, wrong = _correct_and_wrong(lo)
    answer = _words(" ".join(correct)) - _words(" ".join([str(lo.get("question") or ""), *wrong]))
    return answer & _words(text)


def hint_text(lo: dict) -> str:
    """The hint without the appended source reference (lo/postprocess.py)."""
    return str(lo.get("hint") or "").split(HINT_SOURCE)[0].strip()


def _set_hint(lo: dict, text: str):
    hint = str(lo.get("hint") or "")
    source = hint[hint.find(HINT_SOURCE):] if HINT_SOURCE in hint else ""
    text = (text or "").strip().rstrip(".")
    lo["hint"] = (f"{text}. {source}" if text else source).strip()


def _review_batch(los: list) -> list:
    """One dict per LO: name_reveals, hint_reveals, name, hint (or {} if no usable answer came for it).
    LOs without a usable answer are sent once more, so a malformed answer does not leave them unchecked."""
    reviews = _review_once(los)
    missing = [i for i, review in enumerate(reviews) if not review]
    if missing:
        logger.warning(f"[Leaks] {len(missing)} of {len(los)} LOs not checked; asking once more.")
        for i, review in zip(missing, _review_once([los[i] for i in missing])):
            reviews[i] = review
    return reviews


def _review_once(los: list) -> list:
    """One LLM call; one dict per LO: name_reveals, hint_reveals, name, hint (or {} if the answer is unusable)."""
    items = ""
    for number, lo in enumerate(los, 1):
        items += (f"\nItem {number}:\n  Question: {lo.get('question', '')}\n  Correct answer: {correct_answer(lo)}\n"
                  f"  Name: {lo.get('generated_name') or ''}\n  Hint: {hint_text(lo)}\n")
    prompt = f"""
Students see each question together with its name, and can show its hint. Check whether the name or the
hint gives away the correct answer.

It gives the answer away if a student who does not know the answer could answer correctly (or pick the
correct option) from the name or hint alone: it names the answer, a term, name or number that is part
of the answer, or says the same in other words. Naming the topic or area of the question is fine.
A name or hint that is empty does not give anything away.

For each item:
- name_reveals / hint_reveals: true or false.
- If name_reveals: a new name of 3 to 8 words naming the topic of the question, not its answer.
- If hint_reveals: a new hint, one sentence pointing the student in the right direction without the answer.
- New names and hints are in the language of the question and never give the answer away.
{items}
Return a JSON array with exactly {len(los)} objects, one for EVERY item in order, also for items where
nothing gives the answer away:
[
  {{"item": 1, "name_reveals": false, "hint_reveals": true, "hint": "..."}},
  ...
]
Include "name" only when name_reveals is true and "hint" only when hint_reveals is true.
JSON array only. No markdown. No explanation.
"""
    messages = [
        {"role": "system", "content": "You check that question names and hints do not give away the answer. "
                                      "Return JSON array only."},
        {"role": "user", "content": prompt},
    ]
    try:
        results = parse_json(call_llm(messages, temperature=0.0) or "")
    except ValueError as e:
        logger.warning(f"[Leaks] JSON parse error: {e}; this batch is not checked.")
        return [{} for _ in los]
    if not isinstance(results, list):
        logger.warning(f"[Leaks] Got an unusable answer for {len(los)} LOs; this batch is not checked.")
        return [{} for _ in los]
    results = [r for r in results if isinstance(r, dict)]
    # by "item" number: Qwen sometimes answered only for the items it flagged (OOP pilot, 27 LOs unchecked)
    if results and all(isinstance(r.get("item"), int) for r in results):
        by_item = {r["item"]: r for r in results if 1 <= r["item"] <= len(los)}
        if len(by_item) < len(los):
            logger.warning(f"[Leaks] Answer covers {len(by_item)} of {len(los)} LOs; the others are not checked.")
        return [by_item.get(number, {}) for number in range(1, len(los) + 1)]
    if len(results) == len(los):
        return results
    logger.warning(f"[Leaks] Got {len(results)} answers without item numbers for {len(los)} LOs; this batch is not checked.")
    return [{} for _ in los]


def _new_text(value) -> str:
    return value.strip() if isinstance(value, str) else ""


def fix_answer_leaks(learning_objects: list, batch_size: int = 10, progress=None) -> dict:
    """
    Has the LLM check every name and hint and replace those that give the answer away (in place).
    Returns counts for the log and the checkpoint:
    {"checked", "unchecked", "names", "hints", "names_dropped", "hints_dropped"} (names/hints = found), and
    "replaced": [{"id", "field", "old", "new"}] (new "" = dropped).
    """
    from lo_pipeline.llm.parallel import chunks, map_batches

    counts = {"checked": 0, "unchecked": 0, "names": 0, "hints": 0, "names_dropped": 0, "hints_dropped": 0,
              "replaced": []}
    batches = chunks(learning_objects, batch_size)
    for batch, reviews in zip(batches, map_batches(_review_batch, batches, progress)):
        for lo, review in zip(batch, reviews):
            if not review:
                counts["unchecked"] += 1
                continue
            counts["checked"] += 1
            if review.get("name_reveals") is True and lo.get("generated_name"):
                counts["names"] += 1
                name = _new_text(review.get("name"))
                name = "" if answer_words_in(name, lo) else name
                counts["names_dropped"] += not name
                counts["replaced"].append({"id": lo.get("id"), "field": "name", "old": lo["generated_name"], "new": name})
                lo["generated_name"] = name or None
            if review.get("hint_reveals") is True and hint_text(lo):
                counts["hints"] += 1
                hint = _new_text(review.get("hint"))
                hint = "" if answer_words_in(hint, lo) else hint
                counts["hints_dropped"] += not hint
                counts["replaced"].append({"id": lo.get("id"), "field": "hint", "old": hint_text(lo), "new": hint})
                _set_hint(lo, hint)
    logger.info(f"[Leaks] Names/hints giving the answer away: {counts['names']} names, {counts['hints']} hints "
                f"replaced ({counts['names_dropped']} names, {counts['hints_dropped']} hints dropped); "
                f"{counts['unchecked']} LOs not checked.")
    return counts
