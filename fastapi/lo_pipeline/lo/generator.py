# imports
import json
import re
from typing import Dict, Any
import hashlib
from nltk.corpus import stopwords

from lo_pipeline.llm.json_load import parse_json
from lo_pipeline.lo.lexical import tokenize
from lo_pipeline.llm.service import call_llm
import logging

logger = logging.getLogger(__name__)


def generate_id(source_statement):
    return hashlib.md5(source_statement.encode('utf-8')).hexdigest()[:8]


def shuffle_options(lo, distractors):
    """
    The 3 distractors plus the correct answer, in an order that depends only on the LO's content.
    Same LO -> same order in every run, so reruns, resumed runs and tests agree.
    """
    import random
    options = distractors[:3] + [lo["answer"]]
    seed = hashlib.sha256((lo["question"] + "\0" + lo["answer"]).encode("utf-8")).hexdigest()
    random.Random(seed).shuffle(options)
    return options


def get_type_prompt(unit: Dict[str, Any]) -> str:
    unit_type = unit.get("type", "fact")
    statement = unit["statement"]
    concepts = unit.get("concepts", [])
    source_title = unit.get("source_title", "")
    source_page = unit.get("source_page", "")
    source_ref = f"[Source: {source_title}, p. {source_page}]" if source_title else ""

    base = f"""
    Atomic unit type: {unit_type}
    Statement: {statement}
    Concepts: {concepts}
    Source reference: {source_ref}
    """

    type_instructions = {
        "definition": """
    Generate a learning object that tests whether the student understands the meaning of the concept, not just recalls the words.
    - Question: Ask the student to explain what the concept means or distinguish it from related concepts.
    - Answer: A concise, precise explanation based STRICTLY on the source statement. Do not add reasoning, benefits, or implications not explicitly stated in the source.
    - Hint: Point toward the key characteristic that defines this concept.
    - Do NOT just ask "What is X?" if the answer is just restating the definition word for word.
    - Do NOT add information not present in the source statement.
    """,
        "rule": """
    Generate a learning object that tests whether the student understands WHY the rule exists and what happens if it is violated.
    - Question: Ask why the rule is important, or what the consequence of breaking it is — based only on what the source statement states or directly implies.
    - Answer: Explain the reasoning and consequence using only information present in the source statement.
    - Hint: Guide toward the potential failure mode.
    - Do NOT just ask "What is the rule for X?"
    - Do NOT add information not present in the source statement.
    """,
        "algorithm_step": """
    Generate a coding or procedural exercise.
    - Question: The question must be 100% self-contained. Include ALL code inline. FORBIDDEN: "given", "above", "below", "shown", "provided", "the following" (unless content appears immediately after), "refer to", "see the", "the example", "the output".
    - Answer: The correct code solution.
    - Expected Output: If the code produces console output, provide the exact expected output string. If it does not produce output, use null.
    - Hint: Point toward the key function or concept.
    - Do NOT generate a plain factual question.
    - Do NOT add information not present in the source statement.
    """,
        "example": """
    Generate a learning object that uses the example to test deeper understanding.
    - Question: Include the actual code or example in the question itself.
      WRONG: "What principle does the given struct example demonstrate?"
      RIGHT: "What principle does the following code demonstrate? struct node { struct node *next_ptr; int value; }"
      The word "given" is FORBIDDEN. The question must contain the actual code or content.
    - Answer: Explain what principle the example illustrates.
    - Expected Output: If the example code produces console output, provide it. Otherwise null.
    - Hint: Point toward the general concept the example is showing.
    - Do NOT just ask the student to identify or name the example.
    - Do NOT add information not present in the source statement.
    """,
        "constraint": """
    Generate a learning object that tests whether the student understands the boundary condition or limitation.
    - Question: Ask what happens when the constraint is violated, or ask the student to identify whether a given scenario violates the constraint.
    - Answer: Describe the consequence of violating the constraint.
    - Hint: Guide toward the boundary condition.
    - Do NOT add information not present in the source statement.
    """,
        "property": """
    Generate a learning object that tests whether the student can apply or recognize the property.
    - Question: Ask the student to predict behavior based on the property, or identify whether a scenario exhibits the property.
    - Answer: Apply the property to give a concrete answer.
    - Hint: Reference the property without stating it directly.
    - Do NOT add information not present in the source statement.
    """,
        "theorem": """
    Generate a learning object that tests understanding of what the theorem states and when it applies.
    - Question: Ask the student to state when the theorem applies or what it guarantees.
    - Answer: Precise statement of the theorem's condition and conclusion.
    - Hint: Point toward the key condition or precondition.
    - Do NOT add information not present in the source statement.
    """,
        "fact": """
    Generate a learning object that goes beyond simple recall.
    - Question: Ask the student to explain the significance of the fact, or connect it to a related concept — but ONLY using information present in the source statement.
    - Answer: Explain the fact using ONLY what is stated in the source. Do not infer consequences or add context not explicitly present.
    - Hint: Guide toward the relevant context within the source.
    - Avoid questions where the answer is just repeating the fact verbatim.
    - Do NOT add information not present in the source statement.
    """,
    }

    instructions = type_instructions.get(unit_type, type_instructions["fact"])

    if unit_type in ("algorithm_step", "example"):
        schema = f"""
        Return valid JSON only:
        {{
        "question": "...",
        "answer": "...",
        "expected_output": "exact console output string, or null if no output",
        "hint": "...",
        "source_statement": "{statement}",
        "type": "{unit_type}"
        }}
        """
    else:
        schema = f"""
        Return valid JSON only:
        {{
        "question": "...",
        "answer": "...",
        "hint": "...",
        "source_statement": "{statement}",
        "type": "{unit_type}"
        }}
        """

    return f"""
        You are generating a pedagogically sound learning object from an atomic knowledge unit.

        IMPORTANT: The source material is in the same language as the atomic unit statement. Generate the entire learning object — question, answer, and hint — in the SAME LANGUAGE as the source statement. Do not switch languages.

        {instructions}

        {base}

        Requirements:
        - Stay faithful to the source statement.
        - Do not invent knowledge not present in the source.
        - Keep the answer concise but complete.
        - The hint must guide toward the answer WITHOUT containing any key term that appears in the correct answer.
        - HINT RULES: Do not use the name of the concept being tested. Do not use any word that would appear in the correct answer but not in a wrong answer. Point toward the category, context, or related concept — not the answer itself.
        - BAD hint example: question asks who developed least squares → hint says "Consider Gauss's work" (Gauss is in the answer)
        - GOOD hint example: question asks who developed least squares → hint says "Consider early 19th century contributions to astronomical measurement"

        {schema}
        """


def generate_learning_object(unit: Dict[str, Any]) -> Dict[str, Any]:
    prompt = get_type_prompt(unit)

    messages = [
        {
            "role": "system",
            "content": "You generate pedagogically sound learning objects from atomic knowledge units. Different unit types require different question formats. CRITICAL: Never add information not explicitly present in the source statement. Return JSON only. No markdown fences."
        },
        {
            "role": "user",
            "content": prompt
        }
    ]

    response = call_llm(messages, temperature=0.3)

    if not response:
        raise ValueError(f"LLM returned empty response for unit: {unit.get('statement', '?')[:60]}")

    response = re.sub(r"^```(?:json)?\s*", "", response.strip())
    response = re.sub(r"\s*```$", "", response).strip()

    return json.loads(response)


def generate_learning_object_batch(units, batch_size=5, progress=None):
    """
    Generate learning objects for multiple atomic units in a single API call.
    Returns a list with exactly one entry per input unit, in the same order: the unit's learning object,
    or None if none came back for it (failed batch, or a result that couldn't be matched to the unit).
    Callers must skip the None entries; pairing results with units by position is then always correct.
    Batches run in parallel (llm/parallel.py); `progress(done, total)` after each batch (optional).
    """
    from lo_pipeline.llm.parallel import chunks, map_batches

    def one_batch(numbered):
        # One LLM call for one batch of units -> one entry (LO or None) per unit. Same indentation
        # as the former loop body, so the prompt text (and the recorded test answers) is unchanged.
        batch_start, batch = numbered
        # Build the batch prompt
        units_text = ""
        for idx, unit in enumerate(batch):
            units_text += f"""
    Unit {idx + 1}:
    Type: {unit['type']}
    Statement: {unit['statement']}
    Concepts: {unit.get('concepts', [])}

    """
        prompt = f"""
    You are generating pedagogically sound learning objects from atomic knowledge units.

    IMPORTANT: The source material may be in a non-English language. Generate each learning object — question, answer, and hint — in the SAME LANGUAGE as its source statement. Do not switch languages.
    Generate one learning object for EACH of the {len(batch)} units below.
    Each unit type requires a different question format:

    - definition: test understanding of meaning, not just recall. Ask how/why not just what.
    - rule: test understanding of WHY the rule exists and consequences of breaking it.
    - algorithm_step: generate a coding or procedural exercise. Ask student to write code or order steps.
    - example: ask what principle the example demonstrates, or apply concept to new situation.
    - constraint: ask what happens when constraint is violated.
    - property: ask student to predict behavior or recognize the property in a scenario.
    - theorem: ask when theorem applies and what it guarantees.
    - fact: go beyond recall, ask significance or connection to related concept.

    Requirements for each:
    - Stay faithful to the source statement
    - Do not invent knowledge not present in the source
    - Hint must NOT contain any key term that appears in the correct answer. Do not name the concept being tested. Point toward the category or context, never the answer itself.
    - Answer should be concise but complete
    - For algorithm_step types: include expected_output as the exact console output, or null if no output
    - For all other types: set expected_output to null
    - Questions must be 100% self-contained. A student must be able to answer using only what is written in the question.
    - FORBIDDEN in questions: "given", "above", "below", "shown", "provided", "refer to", "see the", "the example", "the code", "the output", "the table", "the figure", "the passage", or "the following X" unless X appears inline immediately after.
    - For example/algorithm_step types: include the actual code directly in the question. Never reference code without showing it.

    {units_text}

    Return a JSON array with exactly {len(batch)} learning objects in the same order as the input units:

    [
      {{
      "question": "...",
      "answer": "...",
      "expected_output": "string or null",
      "hint": "...",
      "source_statement": "exact source statement from unit",
      "type": "exact type from unit"
    }},
      ...
    ]

    Return JSON array only. No markdown. No explanation.
    """

        messages = [
            {
                "role": "system",
                "content": "You generate pedagogically sound learning objects from atomic knowledge units. CRITICAL RULE: Every answer must be strictly grounded in the source statement. Never infer, extrapolate, or add information not explicitly stated in the source. Questions must be 100% self-contained — never reference code, examples, tables, or figures without including them inline in the question. FORBIDDEN words: given, above, below, shown, provided. Return a JSON array only. No markdown fences. No explanation."
            },
            {
                "role": "user",
                "content": prompt
            }
        ]

        logger.info(f"[Generation] Processing batch {batch_start // batch_size + 1} ({len(batch)} units)...")
        response = call_llm(messages, temperature=0.3)

        if not response:
            logger.warning(f"[Generation] Empty response for batch starting at {batch_start}, skipping...")
            return [None] * len(batch)

        response = re.sub(r"^```(?:json)?\s*", "", response.strip())
        response = re.sub(r"\s*```$", "", response).strip()

        try:
            batch_results = json.loads(response)
            if not isinstance(batch_results, list):
                logger.warning(f"[Generation] Expected list, got {type(batch_results)}, skipping batch...")
                return [None] * len(batch)
            return _align_to_units(batch, batch_results)
        except json.JSONDecodeError as e:
            logger.warning(f"[Generation] JSON parse error in batch: {e}, skipping...")
            return [None] * len(batch)

    def with_retry(numbered):
        # Units that got no usable LO (malformed JSON, missing or broken element) are asked for once more,
        # so a bad answer from the LLM does not lose content (PRPR pilot 2026-12-17). Still None after that
        # -> skipped as before.
        batch_start, batch = numbered
        results = one_batch(numbered)
        missing = [i for i, result in enumerate(results) if result is None]
        if missing:
            logger.warning(f"[Generation] {len(missing)} of {len(batch)} units got no usable LO; asking once more.")
            for i, result in zip(missing, one_batch((batch_start, [batch[i] for i in missing]))):
                results[i] = result
        return results

    numbered = [(i * batch_size, batch) for i, batch in enumerate(chunks(units, batch_size))]
    results = []
    for batch_results in map_batches(with_retry, numbered, progress):
        results.extend(batch_results)
    return results


def _normalized(text):
    return " ".join(str(text or "").lower().split())


def _usable_lo(result) -> bool:
    return (isinstance(result, dict) and all(isinstance(result.get(k), str) and result[k].strip()
                                             for k in ("question", "answer")))


def _align_to_units(batch, batch_results):
    """
    One result per unit of the batch, in unit order (None where missing).
    Same count: positional, as the prompt asks for the same order. Different count: the position no longer
    says which unit a result belongs to, so each result is matched by the source statement it echoes back.
    """
    # a result without question or answer is no LO (PRPR pilot 2026-12-18: KeyError 'question' after a regeneration)
    batch_results = [r if _usable_lo(r) else None for r in batch_results]
    if len(batch_results) == len(batch):
        return batch_results
    logger.warning(f"[Generation] Expected {len(batch)} results, got {len(batch_results)}; matching them to units by source statement.")
    by_statement = {}
    for r in batch_results:
        if r is not None:
            by_statement.setdefault(_normalized(r.get("source_statement")), r)
    aligned = [by_statement.pop(_normalized(u.get("statement")), None) for u in batch]
    unmatched = len([r for r in batch_results if r is not None]) - sum(1 for a in aligned if a is not None)
    if unmatched:
        logger.warning(f"[Generation] {unmatched} result(s) could not be matched to a unit and were dropped.")
    return aligned


def extract_defined_concept(question, answer):
    text = question.lower()

    # "What is X?" / "What are X?"
    match = re.search(r"what (?:is|are) (?:a |an |the )?(.+?)\??$", text)
    if match:
        return match.group(1).strip()

    # "What characteristic/property/feature is unique to X?"
    match = re.search(r"unique to (.+?)\??$", text)
    if match:
        return match.group(1).strip()

    # Fallback: try the answer for "X is ..."
    match = re.search(r"^([^,.]+?)\s+(?:is|are)\b", answer.lower())
    if match:
        return match.group(1).strip()

    return None


STOPWORDS = set(stopwords.words('english'))


def extract_keywords(text):
    tokens = tokenize(text)
    return {token for token in tokens if token.lower() not in STOPWORDS and len(token) > 1}


def build_prerequisites(learning_objects):
    edges = []

    for lo_a in learning_objects:
        concept = lo_a.get("defines")
        if concept:
            for lo_b in learning_objects:
                if lo_a == lo_b:
                    continue
                if concept in lo_b["keywords"]:
                    edges.append((lo_a["id"], lo_b["id"]))
    return edges


def generate_mc_variants(lo: Dict[str, Any]) -> Dict[str, Any]:
    """
    Takes an existing LO and generates multiple choice variants.
    Adds mc_options (list of 4 strings) and mc_correct_index (int) to the LO.
    Only makes sense for non-code types, skipping algorithm_step.
    """
    prompt = f"""
You are creating multiple choice distractors for a learning object.

IMPORTANT: Generate all distractors in the SAME LANGUAGE as the question and answer.

Question: {lo['question']}
Correct Answer: {lo['answer']}
Source Statement: {lo['source_statement']}

Generate exactly 3 plausible but incorrect distractors.
Distractors must:
- Be plausible enough that a student who doesn't understand the concept might choose them
- Be clearly wrong to a student who does understand
- Be similar in length and style to the correct answer
- NOT be obviously absurd or unrelated

Return JSON only:
{{
  "distractors": ["wrong answer 1", "wrong answer 2", "wrong answer 3"]
}}
"""
    messages = [
        {
            "role": "system",
            "content": "You generate plausible incorrect distractors for multiple choice questions. Return JSON only. No markdown."
        },
        {"role": "user", "content": prompt}
    ]

    response = call_llm(messages, temperature=0.4)
    response = re.sub(r"^```(?:json)?\s*", "", response.strip())
    response = re.sub(r"\s*```$", "", response).strip()

    try:
        result = json.loads(response)
        distractors = result.get("distractors") if isinstance(result, dict) else None
        distractors = [d for d in distractors if isinstance(d, str) and d.strip()] if isinstance(distractors, list) else []
        if len(distractors) < 3:
            return lo  # Don't add MC if we didn't get enough distractors

        options = shuffle_options(lo, distractors)
        correct_index = options.index(lo["answer"])

        lo["mc_options"] = options
        lo["mc_correct_index"] = correct_index
    except (json.JSONDecodeError, ValueError):
        pass  # MC generation failed silently, LO still usable without it

    return lo


MC_ELIGIBLE_TYPES = {"definition", "rule", "property", "fact", "constraint", "theorem"}


def wants_two_correct(lo, share):
    """True for about `share` of the LOs (0.0-1.0): those get 2 correct options instead of 1.
    Chosen by the LO's content, so the same LO gets the same choice in every run."""
    if share <= 0:
        return False
    digest = hashlib.sha256((lo["question"] + "\0" + lo["answer"]).encode("utf-8")).hexdigest()
    return int(digest[:8], 16) / 0xFFFFFFFF < share


# Two correct options that say the same thing in other words are refused (the LO then gets one correct
# option). Calibrated on run 6 (2026-12-02, 154 LOs with two correct options, docs/jira task 15):
# - share of content words (stop words removed) of the shorter option that the other one also has,
#   catches "separate from" / "distinct from" and "The logical NOT operator" / "The ! operator";
# - MiniLM similarity catches synonyms ("less efficient" / "lower efficiency", "individual character" /
#   "single character").
# Refusing a good split only costs a second correct option; keeping a rewording makes a bad question,
# so the limits lean towards refusing (0.85 instead of 0.90 refuses a few more rewordings and the debatable
# complementary pair "cannot be accessed from other classes" / "can be accessed from within the class").
# A third check, adds_nothing_new (one option repeats only the question / the other option), catches what
# both limits miss. Run 6 result: 75 of 154 refused (word overlap 49, adds nothing new 10, MiniLM only 16).
# Still kept just below the limit: "set to zero" / "initialized to zero"
# (0.847); 0.84 would refuse it but also the good split "range 255 (lightest)" / "range 0 (darkest)" (0.84).
# The old rule (word overlap >= 0.6 with stop words) refused good splits of short sentences with the same
# subject ("The method reads a line …" / "The method returns a String.").
REWORDING_WORD_OVERLAP = 0.75
REWORDING_SIMILARITY = 0.85


def content_word_overlap(a, b):
    """Share of the content words of the shorter text that the other text also has (0-1)."""
    words_a, words_b = content_words(a), content_words(b)
    if not words_a or not words_b:
        return 0.0
    return len(words_a & words_b) / min(len(words_a), len(words_b))


def text_similarity(a, b):
    """MiniLM similarity of two texts (local model, no LLM call). Tests replace it."""
    from lo_pipeline.llm.embeddings import semantic_similarity
    return semantic_similarity(a, b)


def content_words(text):
    return {t for t in tokenize(text) if t not in STOPWORDS}


def adds_nothing_new(a, b, question=""):
    """True when one of the two options has no content word that is not already in the question or in the
    other option: it only restates them, so it is no separate fact. Found in generation 7 (2026-12-02):
    "… there is only one copy of a class variable." for "Why does a class variable … maintain only one
    copy …?", "An off-by-one error has occurred." / "An off-by-one error is the mistake."; on run 6 it
    also catches giveaways that repeat the question ("Hardware includes components such as CPUs, RAM, and
    hard disks." for "Which category … includes CPUs, RAM, and hard disks?"). Requiring 2 new words
    would refuse good splits ("named sequence" / "sequence of statements"), so 1 is the limit."""
    words_q, words_a, words_b = content_words(question), content_words(a), content_words(b)
    return not (words_a - words_q - words_b) or not (words_b - words_q - words_a)


def is_rewording(a, b, similarity=None, question=""):
    """True when two correct options state the same fact (see REWORDING_WORD_OVERLAP / _SIMILARITY) or one
    of them adds nothing to the question and the other option (adds_nothing_new).
    `similarity(a, b)` is MiniLM by default; a failing model only skips that check."""
    if content_word_overlap(a, b) >= REWORDING_WORD_OVERLAP or adds_nothing_new(a, b, question):
        return True
    try:
        return (similarity or text_similarity)(a, b) >= REWORDING_SIMILARITY
    except Exception as e:  # e.g. an embedding API outage must not stop question generation
        logger.warning(f"[MC] Similarity check skipped ({type(e).__name__}).")
        return False


def two_correct_options(lo, correct, distractors, similarity=None):
    """2 correct options + 2 distractors in a fixed order; None when the LLM's answer is not usable,
    including two correct options that only reword each other (is_rewording)."""
    import random
    if not isinstance(correct, list) or not isinstance(distractors, list):
        return None
    correct = [c.strip() for c in correct if isinstance(c, str) and c.strip()]
    distractors = [d.strip() for d in distractors if isinstance(d, str) and d.strip()]
    if len(correct) != 2 or len(distractors) < 2 or correct[0].lower() == correct[1].lower():
        return None
    if is_rewording(correct[0], correct[1], similarity, lo.get("question", "")):
        return None
    options = correct + distractors[:2]
    if len({o.lower() for o in options}) < len(options):
        return None
    seed = hashlib.sha256((lo["question"] + "\0" + lo["answer"]).encode("utf-8")).hexdigest()
    random.Random(seed).shuffle(options)
    return options, sorted(options.index(c) for c in correct), options.index(correct[0])


def generate_mc_variants_batch(learning_objects, batch_size=5, progress=None, two_correct_share=0.0):
    """
    Generates MC variants for a list of LOs.
    Skips algorithm_step and example types since code answers
    don't work well as multiple choice.
    `two_correct_share` (0.0-1.0): about this share of the LOs (wants_two_correct) gets the correct answer
    split into 2 correct options + 2 distractors in the same call (mc_correct_indices); the others, and any
    LO whose split answer is not usable, get 1 correct + 3 distractors as before.
    `progress(done, total)` is called after each LLM batch (optional).
    Batches run in parallel (llm/parallel.py); each batch changes only its own LOs.
    """
    from lo_pipeline.llm.parallel import chunks, map_batches

    eligible = [(i, lo) for i, lo in enumerate(learning_objects)
                if lo.get("type") in MC_ELIGIBLE_TYPES]

    logger.info(f"[MC] Generating variants for {len(eligible)} eligible LOs "
          f"({len(learning_objects) - len(eligible)} skipped as code types)...")

    def one_batch(numbered):
        # -> how many LOs of this batch got MC options
        batch_start, batch = numbered
        updated = 0
        los_text = ""
        two = [wants_two_correct(lo, two_correct_share) for _, lo in batch]
        for idx, (_, lo) in enumerate(batch):
            los_text += f"""
LO {idx + 1}:
Question: {lo['question']}
Correct Answer: {lo['answer']}
Source: {lo['source_statement']}
""" + ("[TWO CORRECT]\n" if two[idx] else "")
        # only batches with a [TWO CORRECT] LO get the extra instructions (the others keep the old prompt)
        # The LLM may decline: most answers state one fact, and forcing a split gave rewordings, sentences cut
        # in half and repetitions of the question (generations 7 and 8, 2026-12-02; docs/jira task 15).
        two_text = """
LOs marked [TWO CORRECT] may get two correct options. First decide whether the correct answer states
TWO DIFFERENT facts (for example a definition and a property, a cause and an effect, two separate steps).
- If it states only ONE fact, do not split it: treat it like the other LOs (3 distractors).
- If it states two different facts, split it into exactly 2 correct options and write 2 distractors.
  Return such an LO as
  {"lo": <n>, "correct": ["correct 1", "correct 2"], "distractors": ["wrong 1", "wrong 2"]}

Rules for the 2 correct options:
- Each is a complete sentence on its own: it starts with its subject, ends with a period and is true
  without reading the other option. Never cut one sentence into two parts.
- They state different facts: never the same fact in other words, never only a repetition of the question.
- Neither refers to the other option ("this", "it").
- Together they say what the correct answer says, with no new information.
- The 2 distractors match the correct options in length and style.

Bad splits (never do this):
- "The binary search terminates" / "and returns -1."   (one sentence cut in two)
- "Compile-time errors are separate from run-time errors." / "Compile-time errors are distinct from
  run-time errors."   (the same fact in other words)
- "There is only one copy of a class variable." for "Why does a class variable keep only one copy?"
  (only repeats the question)
Good split:
- "Mutators follow the naming convention setSomething." / "Mutators are methods that modify an
  instance variable."
""" if any(two) else ""

        prompt = f"""
You are creating multiple choice distractors for learning objects.

IMPORTANT: Generate all distractors in the SAME LANGUAGE as the question and answer.

For each LO below, generate exactly 3 plausible but incorrect distractors.
Distractors must be plausible enough to fool a student who doesn't understand,
but clearly wrong to one who does. Match the length and style of the correct answer.

{los_text}
{two_text}
Return a JSON array with exactly {len(batch)} results in the same order:
[
  {{
    "lo": 1,
    "distractors": ["wrong 1", "wrong 2", "wrong 3"]
  }},
  ...
]

Return JSON array only. No markdown. No explanation.
"""

        messages = [
            {
                "role": "system",
                "content": "You generate plausible incorrect distractors for multiple choice questions. Return JSON array only."
            },
            {"role": "user", "content": prompt}
        ]

        logger.info(f"[MC] Processing batch {batch_start // batch_size + 1} ({len(batch)} LOs)...")
        response = call_llm(messages, temperature=0.4)
        response = re.sub(r"^```(?:json)?\s*", "", response.strip())
        response = re.sub(r"\s*```$", "", response).strip()

        try:
            batch_results = json.loads(response)
            for result in batch_results if isinstance(batch_results, list) else []:
                # PRPR pilot 2026-12-17: a plain string in the array crashed the job (AttributeError)
                if not isinstance(result, dict) or not isinstance(result.get("lo"), int):
                    continue
                lo_idx = result["lo"] - 1
                if lo_idx < 0 or lo_idx >= len(batch):
                    continue
                original_idx, lo = batch[lo_idx]
                distractors = result.get("distractors")
                distractors = [d for d in distractors if isinstance(d, str) and d.strip()] \
                    if isinstance(distractors, list) else []
                split = two_correct_options(lo, result.get("correct"), distractors) if two[lo_idx] else None
                if split is not None:
                    lo["mc_options"], lo["mc_correct_indices"], lo["mc_correct_index"] = split
                elif len(distractors) >= 3:
                    options = shuffle_options(lo, distractors)
                    lo["mc_options"] = options
                    lo["mc_correct_index"] = options.index(lo["answer"])
                elif two[lo_idx]:
                    # [TWO CORRECT] LO whose split was refused (e.g. a rewording): the LLM wrote only 2
                    # distractors, so one correct answer + 2 distractors (3 options) instead of no MC at all
                    usable = [d.strip() for d in distractors if isinstance(d, str) and d.strip()
                              and d.strip().lower() != lo["answer"].strip().lower()]
                    if len({d.lower() for d in usable}) == 2:
                        options = shuffle_options(lo, usable)
                        lo["mc_options"] = options
                        lo["mc_correct_index"] = options.index(lo["answer"])
                        logger.info(f"[MC] LO {lo.get('id')}: two correct options refused, 3 options with one correct.")
                updated += 1
        except json.JSONDecodeError as e:
            logger.warning(f"[MC] JSON parse error: {e}, skipping batch...")
        return updated

    def with_retry(numbered):
        # LOs left without options (malformed JSON, missing or broken element, too few distractors) are
        # asked for once more, so a bad answer does not lose the choice question (PRPR pilot 2026-12-17)
        batch_start, batch = numbered
        one_batch(numbered)
        missing = [(i, lo) for i, lo in batch if "mc_options" not in lo]
        if missing:
            logger.warning(f"[MC] {len(missing)} of {len(batch)} LOs got no options; asking once more.")
            one_batch((batch_start, missing))
        return sum(1 for _, lo in batch if "mc_options" in lo)

    numbered = [(i * batch_size, batch) for i, batch in enumerate(chunks(eligible, batch_size))]
    updated = sum(map_batches(with_retry, numbered, progress))
    logger.info(f"[MC] Done. {updated} LOs got MC variants.")
    return learning_objects

# if __name__ == "__main__":
#     units = load_units("./output/atomic_units.json")
#     #Picking a sample because token limits, this must be enough for a quick demo
#     sample_units = units[:10]
#     learning_objects = []
#     for unit in sample_units:
#         lo = generate_learning_object(unit)
#         learning_objects.append(lo)
#     export_learning_objects(learning_objects, "./output/learning_objects.json")
#     print(f"Generated {len(learning_objects)} learning objects.")