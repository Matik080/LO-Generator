"""Question names in the output language (pilot 2026-12-16: Qwen wrote English names for Slovak questions)."""
from lo_pipeline.questions import echub


def prompt_for(language, monkeypatch):
    sent = []
    monkeypatch.setattr(echub, "call_llm", lambda messages, **kw: sent.append(messages) or "[]")
    echub._enrich_batch([{"question": "Čo je ukazovateľ?", "answer": "Adresa."}], language)
    return sent[0][1]["content"]


def test_slovak_names_are_asked_for_explicitly(monkeypatch):
    prompt = prompt_for("sk", monkeypatch)
    assert "Written in Slovak" in prompt and "not English title case" in prompt
    assert '"name": "Short descriptive name in Slovak"' in prompt
    assert "title case\n" not in prompt and "Short Descriptive Title Here" not in prompt


def test_english_prompt_is_unchanged(monkeypatch):
    prompt = prompt_for("en", monkeypatch)
    assert "- 5 to 8 words, title case\n" in prompt and '"name": "Short Descriptive Title Here"' in prompt
    assert "ggplot2 Aesthetic Mapping Syntax" in prompt and "Slovak" not in prompt


def test_the_name_prompt_never_sees_the_answer(monkeypatch):
    # pilot 2026-12-16: with the answer in the prompt the name gave it away ("... jazyk Simula 67")
    for language in ("sk", "en"):
        prompt = prompt_for(language, monkeypatch)
        assert "Čo je ukazovateľ?" in prompt and "Adresa." not in prompt and "Answer:" not in prompt
        assert "Never gives away the answer" in prompt
