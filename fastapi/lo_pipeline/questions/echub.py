import json
import re
from collections import defaultdict
from lo_pipeline.files import load_json, export_json
from lo_pipeline.llm.json_load import parse_json
from lo_pipeline.llm.service import call_llm
import logging

logger = logging.getLogger(__name__)

# Helpers
def _source_prefix(source_title: str) -> str:
    """
    'Module 1 - Fundamentals of Statistical Learning' -> 'Module 1'
    Falls back to the full title if the pattern doesn't match.
    """
    if " - " in source_title:
        return source_title.split(" - ")[0].strip()
    return source_title.strip()


def _split_hint_and_source(hint: str):
    """
    Split a hint string into (hint_text, source_ref).
    e.g. "Think about pointers. [Source: Module 1, p. 12]"
      -> ("Think about pointers", "[Source: Module 1, p. 12]")
    Returns (hint_text, None) if no source reference is present.
    """
    if "[Source:" in hint:
        parts = hint.split("[Source:")
        hint_text = parts[0].strip().rstrip(".")
        source_ref = "[Source:" + parts[1].strip()
        # Strip internal page numbers — they reflect our segmentation, not real pages
        import re
        source_ref = re.sub(r",\s*p\.\s*\d+", "", source_ref).strip()
        return hint_text, source_ref
    return hint.strip(), None


# LLM batch: generate name and time estimates for a batch of LOs
def _enrich_batch(los: list, language: str = "en") -> list:
    """
    For each LO in the batch, ask the LLM to produce:
      - name: a concise descriptive title (5-8 words, no prefix yet)
      - time_to_handle: seconds a student needs to think and answer
      - time_to_explain: seconds needed to explain/review the answer

    Returns a list of dicts in the same order: [{name, time_to_handle, time_to_explain}, ...]
    Falls back to safe defaults on any parse failure.
    `language`: output language ("sk", "en"). For a language other than English the name rules say it
    explicitly: the English examples, "title case" and the English placeholder made Qwen write English
    names for Slovak questions even with the output-language rule appended (pilot 2026-12-16).
    For English the prompt is otherwise the same.
    The model sees only the type and the question, never the answer: with the answer it named the question
    after it ("Prvý objektovo-orientovaný jazyk Simula 67" for "which language was the first OO one?",
    pilot 2026-12-16), and the name appears next to the question in ECEH.
    """
    from lo_pipeline.llm.service import LANGUAGE_NAMES
    lang_name = LANGUAGE_NAMES.get(language) if language != "en" else None
    if lang_name:
        name_case = (f"- Written in {lang_name}, the language of the questions; never in English\n"
                     f"- Normal {lang_name} capitalization: only the first word and proper names capitalized "
                     f"(not English title case)")
        examples = (f"- Examples (English only to show the style; write yours in {lang_name}): "
                    f"\"Malloc Return Value and Pointer Use\",\n"
                    f"            \"Train-Test Split Purpose in ML\"")
        placeholder = f"Short descriptive name in {lang_name}"
    else:
        name_case = "- 5 to 8 words, title case"
        examples = ('- Examples: "Malloc Return Value and Pointer Use",\n'
                    '            "Train-Test Split Purpose in ML",\n'
                    '            "ggplot2 Aesthetic Mapping Syntax"')
        placeholder = "Short Descriptive Title Here"
    if lang_name:
        name_case = "- 5 to 8 words\n" + name_case
    los_text = ""
    for idx, lo in enumerate(los):
        los_text += f"""
LO {idx + 1}:
  Type: {lo.get('type', 'fact')}
  Question: {lo.get('question', '')}
"""

    prompt = f"""
You are helping build an educational system. For each learning object below,
produce a short name and realistic time estimates.

NAME rules:
{name_case}
- Describes what concept or skill is being tested
- Never gives away the answer: name the topic of the question, not the fact it asks for
- Do NOT start with "What", "How", "Define", or "Explain"
- Do NOT include the word "Question"
{examples}

TIME rules (in seconds):
- time_to_handle: how long a student needs to read, think, and write an answer
    open question, simple definition → 30–90s
    open question, procedural/code   → 90–240s
    multiple choice                  → 20–60s
- time_to_explain: how long a teacher needs to explain the correct answer
    simple fact or definition        → 20–45s
    rule, property, constraint       → 30–60s
    algorithm, example, code         → 60–120s

{los_text}

Return a JSON array with exactly {len(los)} objects in order:
[
  {{
    "name": "{placeholder}",
    "time_to_handle": <int seconds>,
    "time_to_explain": <int seconds>
  }},
  ...
]

JSON array only. No markdown. No explanation.
"""

    messages = [
        {
            "role": "system",
            "content": (
                "You generate concise names and time estimates for educational questions. "
                "Follow the rules exactly. Return JSON array only."
            )
        },
        {"role": "user", "content": prompt}
    ]

    # An unusable answer is asked for once more (the same request is a new LLM call, also in the
    # checkpoint cache), so a malformed answer does not leave the whole batch without names
    for attempt in (1, 2):
        then = "asking once more" if attempt == 1 else "this batch gets no names (defaults)"
        response = call_llm(messages, temperature=0.3)
        try:
            results = parse_json(response or "")  # tolerant: markdown fences, text around the JSON
            if isinstance(results, list) and len(results) == len(los) and all(isinstance(r, dict) for r in results):
                return results
            count = len(results) if isinstance(results, list) else "no list of"
            logger.warning(f"[Enrich] Got {count} results for {len(los)} LOs; {then}.")
        except ValueError as e:  # json.JSONDecodeError is a ValueError
            logger.warning(f"[Enrich] JSON parse error: {e}; {then}.")

    # Fallback: no name (the output then uses the question text, not a meaningless "Learning Object")
    return [{"name": None, "time_to_handle": 90, "time_to_explain": 45} for _ in los]


def enrich_learning_objects(learning_objects: list, batch_size: int = 10, progress=None,
                            language: str = "en") -> list:
    """
    Adds 'generated_name', 'time_to_handle', 'time_to_explain' to each LO in-place.
    Batches LLM calls for efficiency.
    `progress(done, total)` is called after each LLM batch (optional).
    """
    from lo_pipeline.llm.parallel import chunks, map_batches

    total = len(learning_objects)
    logger.info(f"[Enrich] Generating names and time estimates for {total} LOs...")

    batches = chunks(learning_objects, batch_size)
    # batches run in parallel (llm/parallel.py); results come back in batch order
    def enrich(batch):
        return _enrich_batch(batch, language)

    for batch, enriched in zip(batches, map_batches(enrich, batches, progress)):
        for lo, meta in zip(batch, enriched):
            name = meta.get("name")
            lo["generated_name"] = name.strip() if isinstance(name, str) and name.strip() else None
            lo["time_to_handle"] = meta.get("time_to_handle", 90)
            lo["time_to_explain"] = meta.get("time_to_explain", 45)

    logger.info(f"[Enrich] Done.")
    return learning_objects


# Conversion
def lo_to_question(lo: dict) -> dict:
    """Convert a single enriched LO to the EChub question format."""
    has_mc = bool(lo.get("mc_options"))
    q_type = "choice" if has_mc else "open"

    # Name: "[Module 1] Malloc Return Value and Pointer Use"
    prefix = _source_prefix(lo.get("source_title", ""))
    raw_name = lo.get("generated_name") or "Learning Object"
    name = f"[{prefix}] {raw_name}" if prefix else raw_name

    # Hints: one hint text + source reference, both unnamed per their format
    hint_text, source_ref = _split_hint_and_source(lo.get("hint", ""))
    hints = []
    if hint_text:
        hints.append({
            "name": "Hint",
            "url": f"<p>{hint_text}</p>"
        })
    if source_ref:
        hints.append({
            "name": "Source",
            "url": f"<p>{source_ref}</p>"
        })

    # Choices
    choices = []
    if has_mc:
        correct_idx = lo.get("mc_correct_index", 0)
        for i, option in enumerate(lo["mc_options"]):
            choices.append({
                "text": option,
                "is_correct": i == correct_idx
            })
    else:
        choices.append({
            "text": lo.get("answer", ""),
            "is_correct": True
        })

    return {
        "name": name,
        "description": lo.get("question", ""),
        "type": q_type,
        "time_to_handle": lo.get("time_to_handle", 90),
        "time_to_explain": lo.get("time_to_explain", 45),
        "hints": hints,
        "choices": choices
    }


def convert_by_source(learning_objects: list) -> dict:
    """Group LOs by source title, one unit per source."""
    grouped = defaultdict(list)
    for lo in learning_objects:
        source = lo.get("source_title") or "Unknown Source"
        grouped[source].append(lo)

    units = []
    for source_title, los in grouped.items():
        questions = [lo_to_question(lo) for lo in los]
        units.append({
            "title": source_title,
            "description": f"Learning objects generated from: {source_title}",
            "questions": questions
        })

    return {"units": units}


def convert_los_to_units(learning_objects: list, unit_title: str, unit_description: str) -> dict:
    """Convert all LOs into a single unit."""
    questions = [lo_to_question(lo) for lo in learning_objects]
    return {
        "units": [
            {
                "title": unit_title,
                "description": unit_description,
                "questions": questions
            }
        ]
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    learning_objects = load_json("./output/learning_objects.json")
    print(f"Loaded {len(learning_objects)} learning objects")

    # Step 1: enrich with LLM-generated names and time estimates
    learning_objects = enrich_learning_objects(learning_objects, batch_size=10)

    # Step 2: convert to EChub format grouped by source
    output = convert_by_source(learning_objects)

    output_path = "./output/units_team_format.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    total_questions = sum(len(u["questions"]) for u in output["units"])
    print(f"Exported {total_questions} questions across {len(output['units'])} units")
    print(f"Saved to {output_path}")