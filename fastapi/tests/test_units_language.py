"""Units in the documents' language (pilot 2026-12-16: Qwen wrote Slovak units in English, the terms got lost)."""
from lo_pipeline.units import extractor


def prompt_for(language, monkeypatch):
    sent = []
    monkeypatch.setattr(extractor, "call_llm", lambda messages, **kw: sent.append(messages) or "[]")
    extractor._extract_units_once([{"content": "Pretypovanie je zmena typu.", "page": 1}], language)
    return sent[0][1]["content"]


def test_slovak_documents_get_slovak_units(monkeypatch):
    prompt = prompt_for("sk", monkeypatch)
    assert 'Write "statement" and "concepts" in correct Slovak with all diacritics. Where a section is in Slovak, use its technical terms' in prompt
    assert "another language (e.g. Czech or English), translate it into Slovak" in prompt
    assert "never plain ASCII" in prompt


def test_english_prompt_is_unchanged(monkeypatch):
    prompt = prompt_for("en", monkeypatch)
    assert "Slovak" not in prompt and "translate" not in prompt
    assert "use the one it relies on most.\n\nALLOWED TYPES" in prompt
