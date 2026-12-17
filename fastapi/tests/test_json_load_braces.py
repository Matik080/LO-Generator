"""Qwen's doubled '{' in a JSON array (OOP pilot 2026-12-17: a batch of 10 question names was lost)."""
from lo_pipeline.llm.json_load import parse_json


def test_doubled_opening_brace_is_repaired():
    text = '[\n  {\n    "name": "A"\n  },\n  {\n    {\n    "name": "B { {"\n  }\n]'
    assert parse_json(text) == [{"name": "A"}, {"name": "B { {"}]


def test_braces_inside_strings_are_left_alone():
    assert parse_json('[{"code": "int[][] a = { {1}, {2} };"}]') == [{"code": "int[][] a = { {1}, {2} };"}]
