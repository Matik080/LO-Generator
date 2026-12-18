# imports
from typing import List, Dict, Any

from lo_pipeline.llm.service import call_llm
from lo_pipeline.llm.json_load import parse_json
from lo_pipeline.llm.embeddings import get_embeddings_batch, cosine_similarity
import logging

logger = logging.getLogger(__name__)

def extract_atomic_units(section_text: str) -> List[Dict[str, Any]]:
    prompt = f"""
    You are extracting atomic knowledge units from a computer science textbook section.

    WHAT MAKES A GOOD ATOMIC UNIT:
    - It captures exactly ONE testable idea, rule, definition, or procedure step.
    - It is self-contained — a student can be assessed on it without needing other units.
    - It is non-trivial — skip obvious filler sentences with no educational value.
    - It is not a duplicate — if the same concept was already expressed, do not extract it again.

    HANDLING CODE:
    - If the section contains a code snippet that demonstrates a concept, extract it as an "example" or "algorithm_step" unit.
    - Include the relevant code in the statement field, formatted as plain text.
    - Do not extract code syntax as a definition unless it introduces a new construct.

    DEDUPLICATION RULES:
    - If two sentences express the same concept in different words, extract only the clearest one.
    - Do not extract both "malloc returns a pointer" and "malloc creates a variable and returns a pointer to it" — pick the more complete one.
    - Do not extract sentences that merely restate a concept already captured.

    ALLOWED TYPES (use exactly these strings):
    - definition: introduces and explains what a concept is
    - rule: a best practice, requirement, or constraint the programmer must follow
    - property: a characteristic or behavior of a concept
    - algorithm_step: a specific step in a procedure or code operation
    - constraint: a limitation or boundary condition
    - theorem: a provable statement about program behavior
    - fact: a standalone true statement that does not fit other categories
    - example: a concrete instance or code snippet illustrating a concept

    If unsure of type, use "fact".

    OUTPUT FORMAT — return a JSON array only, no markdown, no explanation:

    [
    {{
        "type": "definition | rule | property | algorithm_step | constraint | theorem | fact | example",
        "statement": "Clear, standalone statement. For code examples, include the code.",
        "concepts": ["concept1", "concept2"]
    }}
    ]

    Section text:
    \"\"\"
    {section_text}
    \"\"\"
    """

    messages = [
        {
            "role": "system",
            "content": (
                "You extract atomic knowledge units from textbook text. "
                "Be selective — quality over quantity. "
                "Do not extract duplicate or near-duplicate concepts. "
                "Do not extract meta-instructions or descriptions of atomic units. "
                "For code-heavy sections, prioritize algorithm_step and example types. "
                "Return ONLY a valid JSON array. "
                "No markdown fences. No explanation. Raw JSON only."
            )
        },
        {
            "role": "user",
            "content": prompt
        }
    ]
    response = call_llm(messages, temperature=0.2)
    units = parse_json(response)
    return units

def extract_atomic_units_batch(sections, batch_size=3, progress=None, stats=None, language="en"):
    """
    Extract atomic units from multiple sections in a single API call.
    Returns flat list of all atomic units found, each with `source_title` and `source_page` of its section
    (see units/sources.py for how the section is determined and checked).
    `progress(done, total)` is called after each LLM batch (optional).
    `stats` (optional dict) receives counts of corrected/missing section numbers, and of sections whose
    units could not be extracted ("sections_failed").

    If the LLM's answer for a batch is not a valid JSON array (e.g. cut off because it got too long), the
    batch is asked once more; if that fails too, each section is extracted on its own (shorter answers).
    A section that still fails is skipped with a warning instead of stopping the whole run.
    Batches run in parallel (llm/parallel.py); the units come back in the order of the sections.
    `language`: the documents' language ("sk", "en"); for other than English the units are asked for in it
    (see _extract_units_once).
    """
    from lo_pipeline.llm.parallel import chunks, map_batches
    from lo_pipeline.units.sources import assign_sections

    stats = stats if stats is not None else {}

    def one_batch(numbered):
        batch_start, batch = numbered
        batch_stats = {}  # own counts per batch (batches run in parallel), added up below
        label = f"{batch_start + 1}-{batch_start + len(batch)}"
        logger.info(f"[Extraction] Processing sections {label}...")

        units = _extract_units_once(batch, language)
        if units is None:
            logger.warning(f"[Extraction] Invalid answer for sections {label}, asking again...")
            units = _extract_units_once(batch, language)

        if units is not None:
            logger.info(f"[Extraction] Got {len(units)} units from this batch.")
            return assign_sections(units, batch, batch_stats), batch_stats

        # Still invalid: extract section by section, so each answer is shorter
        logger.warning(f"[Extraction] Sections {label} still invalid; extracting them one by one.")
        batch_units = []
        for section in batch:
            single = _extract_units_once([section], language)
            if single is None:
                page = section.get("page") if isinstance(section, dict) else None
                logger.warning(f"[Extraction] Skipping section (page {page}): no valid answer from the LLM.")
                batch_stats["sections_failed"] = batch_stats.get("sections_failed", 0) + 1
                continue
            batch_units.extend(assign_sections(single, [section], batch_stats))
        return batch_units, batch_stats

    numbered = [(i * batch_size, batch) for i, batch in enumerate(chunks(sections, batch_size))]
    all_units = []
    for batch_units, batch_stats in map_batches(one_batch, numbered, progress):
        all_units.extend(batch_units)
        for key, count in batch_stats.items():
            stats[key] = stats.get(key, 0) + count
    return all_units


def _extract_units_once(batch, language="en"):
    """One LLM call for the sections in `batch`. Returns the list of unit dicts, or None if the answer is invalid.

    For documents not in English the prompt asks for the units in the documents' language, with the
    text's own terms: without it the LLM wrote Slovak units in English, the later steps translated them
    back and guessed the terms ("kovanie" instead of "pretypovanie", pilot 2026-12-16). Sections in another
    language (Czech) are translated into the documents' language here.
    For English the prompt is exactly as before.
    """
    from lo_pipeline.llm.service import LANGUAGE_NAMES
    lang_name = LANGUAGE_NAMES.get(language) if language != "en" else None
    # Czech is detected as Slovak (language.py knows only sk/en), so the rule must not assume the sections
    # are in {lang_name}: a Czech textbook (Herout) is translated here, once, with standard terms.
    language_rule = (f"- Write \"statement\" and \"concepts\" in correct {lang_name} with all diacritics. Where a section is in {lang_name}, "
                     f"use its technical terms exactly. Where it is in another language (e.g. Czech or English), "
                     f"translate it into {lang_name} with the standard {lang_name} technical terms.\n"
                     + (f"  Always write the {lang_name} letters with their diacritics (á ä č ď é í ĺ ľ ň ó ô ŕ š ť ú ý ž), "
                        f"never plain ASCII: \"prevod premennej určitého typu\", not \"prevod premennej urciteho typu\".\n"
                        if language == "sk" else "")
                     if lang_name else "")
    batch_content = [s["content"] if isinstance(s, dict) else s for s in batch]
    combined_text = "\n\n".join(f"[SECTION {i}]\n{content}" for i, content in enumerate(batch_content, 1))

    prompt = f"""
You are extracting atomic knowledge units from computer science textbook sections.

An atomic knowledge unit is exactly ONE testable idea — a single definition, rule, 
property, algorithm step, constraint, theorem, fact, or example.

STRICT RULES:
- Extract only non-trivial, educationally valuable units
- Do NOT extract duplicate or near-duplicate concepts
- For code snippets, include the actual code in the statement field
- If two sentences say the same thing differently, extract only the clearest one
- The sections are numbered [SECTION 1], [SECTION 2], ... For each unit, set "section" to the number of
  the section its statement comes from. If it combines several sections, use the one it relies on most.
{language_rule}
ALLOWED TYPES (use exactly these strings):
definition, rule, property, algorithm_step, constraint, theorem, fact, example

If unsure, use fact. Never invent new types.

Return a JSON array only. No markdown. No explanation.

[
  {{
    "type": "definition | rule | property | algorithm_step | constraint | theorem | fact | example",
    "statement": "Clear standalone statement. Include code if relevant.",
    "concepts": ["concept1", "concept2"],
    "section": 1
  }}
]

Textbook sections:
\"\"\"
{combined_text}
\"\"\"
"""

    messages = [
        {
            "role": "system",
            "content": (
                "You extract atomic knowledge units from textbook text. "
                "Be selective — quality over quantity. "
                "Do not extract duplicate or near-duplicate concepts. "
                "For code-heavy sections, prioritize algorithm_step and example types. "
                "Return ONLY a valid JSON array. No markdown. No explanation."
            )
        },
        {
            "role": "user",
            "content": prompt
        }
    ]

    response = call_llm(messages, temperature=0.2)
    try:
        units = parse_json(response or "")
    except (ValueError, TypeError):  # json.JSONDecodeError is a ValueError
        return None
    if not isinstance(units, list):
        return None
    # a unit without a statement would crash the dedup (KeyError); it is no unit
    return [u for u in units if isinstance(u, dict) and isinstance(u.get("statement"), str) and u["statement"].strip()]


def clean_atomic_units(units: List[Dict[str, Any]],
                       similarity_threshold: float = 0.82) -> List[Dict[str, Any]]:
    ALLOWED_TYPES = {
        "definition", "rule", "property", "algorithm_step",
        "constraint", "theorem", "fact", "example",
    }

    # Fix types first
    for unit in units:
        if unit.get("type", "") not in ALLOWED_TYPES:
            unit["type"] = "fact"

    if not units:
        return []

    # Embed all statements in one batch
    statements = [u["statement"] for u in units]
    logger.info(f"[Dedup] Computing embeddings for {len(statements)} units...")
    embeddings = get_embeddings_batch(statements)

    kept_indices = []
    kept_embeddings = []

    for i, (unit, embedding) in enumerate(zip(units, embeddings)):
        is_duplicate = False
        for j, kept_embedding in enumerate(kept_embeddings):
            sim = cosine_similarity(embedding, kept_embedding)
            if sim >= similarity_threshold:
                logger.debug(f"[Dedup] Dropping duplicate (sim={sim:.3f}):")
                logger.debug(f"  KEEP: {units[kept_indices[j]]['statement'][:80]}")
                logger.debug(f"  DROP: {unit['statement'][:80]}")
                is_duplicate = True
                break

        if not is_duplicate:
            kept_indices.append(i)
            kept_embeddings.append(embedding)

    cleaned = [units[i] for i in kept_indices]
    logger.info(f"[Dedup] Kept {len(cleaned)} / {len(units)} units after semantic dedup.")
    return cleaned

def are_similar(a: str, b: str, threshold: float = 0.6) -> bool:
    tokens_a = set(a.lower().split())
    tokens_b = set(b.lower().split())
    if not tokens_a or not tokens_b:
        return False
    overlap = tokens_a & tokens_b
    return len(overlap) / min(len(tokens_a), len(tokens_b)) > threshold