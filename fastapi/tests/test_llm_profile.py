"""LLM profile (task 11): LOGEN_LLM_PROFILE=groq (default) | fiit, LOGEN_LLM_TIMEOUT_S, /v1/info models."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from lo_pipeline.config import (DEFAULT_EVAL_MODELS, FIIT_BASE_URL, FIIT_EVAL_MODELS, FIIT_MAX_CONCURRENCY,
                                FIIT_MODEL, GROQ_BASE_URL, PipelineSettings, get_settings)
from lo_pipeline.llm.service import OpenAICompatibleClient
from service.main import create_app
from service.settings import ServiceSettings

KEY = "sk-test-secret-123"
NAMES = ["LOGEN_LLM_PROFILE", "LOGEN_FIIT_API_KEY", "LOGEN_LLM_TIMEOUT_S", "LOGEN_LLM_BASE_URL",
         "LOGEN_LLM_API_KEY", "LOGEN_LLM_MODEL", "GEN_MODEL", "LOGEN_LLM_MODEL_EVAL", "LOGEN_LLM_MAX_CONCURRENCY",
         "GROQ_API_KEY", "OPENROUTER_API_KEY", "GITHUB_TOKEN", "OPENAI_API_KEY"]


@pytest.fixture
def env(monkeypatch):
    """Sets only the given variables (no fastapi/.env) and returns fresh settings."""
    def settings(**variables) -> PipelineSettings:
        for name in NAMES:
            monkeypatch.delenv(name, raising=False)
        for name, value in variables.items():
            monkeypatch.setenv(name, value)
        get_settings.cache_clear()
        return PipelineSettings(_env_file=None)
    return settings


def test_default_profile_keeps_todays_behaviour(env):
    s = env(GROQ_API_KEY="gsk-x", LOGEN_LLM_MODEL="qwen/qwen3.8-27b")
    assert s.llm_profile == "groq" and s.llm_timeout_s is None
    assert s.provider().base_url == GROQ_BASE_URL and s.default_model() == "qwen/qwen3.8-27b"
    assert s.eval_models == DEFAULT_EVAL_MODELS and s.llm_max_concurrency == 4
    assert env(GROQ_API_KEY="gsk-x", LOGEN_LLM_PROFILE="groq") == env(GROQ_API_KEY="gsk-x")


def test_fiit_profile_sets_server_key_models_and_concurrency(env):
    s = env(LOGEN_LLM_PROFILE="fiit", LOGEN_FIIT_API_KEY=KEY, GROQ_API_KEY="gsk-x")  # Groq key stays unused
    provider = s.provider()
    assert provider.base_url == FIIT_BASE_URL and provider.api_key == KEY
    assert s.default_model() == FIIT_MODEL and s.eval_models == FIIT_EVAL_MODELS
    assert s.llm_max_concurrency == FIIT_MAX_CONCURRENCY


def test_explicit_settings_win_over_the_profile(env):
    s = env(LOGEN_LLM_PROFILE="fiit", LOGEN_FIIT_API_KEY=KEY, LOGEN_LLM_MODEL="cyankiwi/coder",
            LOGEN_LLM_MODEL_EVAL="a,b", LOGEN_LLM_MAX_CONCURRENCY="2")
    assert s.default_model() == "cyankiwi/coder" and s.eval_models == ("a", "b") and s.llm_max_concurrency == 2
    assert env(LOGEN_LLM_PROFILE="fiit", LOGEN_FIIT_API_KEY=KEY, LOGEN_LLM_MODEL="").default_model() == FIIT_MODEL


@pytest.mark.parametrize("variables, message", [
    ({"LOGEN_LLM_PROFILE": "fiit"}, "needs LOGEN_FIIT_API_KEY"),
    ({"LOGEN_LLM_PROFILE": "fiit", "LOGEN_FIIT_API_KEY": "  "}, "needs LOGEN_FIIT_API_KEY"),
    ({"LOGEN_LLM_PROFILE": "fiit", "LOGEN_FIIT_API_KEY": KEY, "LOGEN_LLM_BASE_URL": "http://x"}, "use one of them"),
    ({"LOGEN_LLM_PROFILE": "fiit", "LOGEN_FIIT_API_KEY": KEY, "LOGEN_LLM_API_KEY": "other"}, "use one of them"),
    ({"LOGEN_LLM_PROFILE": "openai"}, "'groq' or 'fiit'"),
    ({"LOGEN_LLM_TIMEOUT_S": "0"}, "greater than 0"),
])
def test_wrong_setup_is_a_clear_error_without_the_key(env, variables, message):
    with pytest.raises(ValidationError) as error:
        env(**variables)
    assert message in str(error.value) and KEY not in str(error.value)


def test_wrong_setup_stops_the_api_at_start(env, monkeypatch):
    env()
    monkeypatch.setenv("LOGEN_LLM_PROFILE", "fiit")  # no key
    get_settings.cache_clear()
    with pytest.raises(ValidationError, match="needs LOGEN_FIIT_API_KEY"):
        create_app(ServiceSettings(_env_file=None))


class _Answer:
    def __init__(self):
        message = type("Message", (), {"content": "ok"})()
        self.choices = [type("Choice", (), {"message": message})()]


class _FakeApi:
    """Records each request exactly as the OpenAI client would send it."""
    def __init__(self):
        self.requests, self.chat, self.completions = [], self, self

    def create(self, **request):
        self.requests.append(request)
        return _Answer()


def test_timeout_is_sent_only_when_set():
    api = _FakeApi()
    client = OpenAICompatibleClient("x", "k", "http://x", client=api, sleep=lambda s: None)
    messages = [{"role": "user", "content": "hi"}]
    client.chat(messages, "m", 0.2, max_retries=1)
    client.chat(messages, "m", 0.2, max_retries=1, timeout_s=90)
    assert "timeout" not in api.requests[0]  # unchanged request without the setting
    assert api.requests[1]["timeout"] == 90


def test_timeout_setting_reaches_the_client(env, monkeypatch):
    from lo_pipeline.llm import service
    api = _FakeApi()
    env(GROQ_API_KEY="gsk-x", LOGEN_LLM_MODEL="m", LOGEN_LLM_TIMEOUT_S="120")
    monkeypatch.setattr(service, "_client_for_model",
                        lambda model: (OpenAICompatibleClient("x", "k", "http://x", client=api, sleep=lambda s: None), model))
    service._openai_call([{"role": "user", "content": "hi"}])
    assert api.requests[0]["timeout"] == 120


@pytest.mark.parametrize("variables, profile, provider, model, evaluation", [
    ({"GROQ_API_KEY": KEY, "LOGEN_LLM_MODEL": "qwen/qwen3.8-27b"}, "groq", "Groq", "qwen/qwen3.8-27b",
     list(DEFAULT_EVAL_MODELS)),
    ({"LOGEN_LLM_PROFILE": "fiit", "LOGEN_FIIT_API_KEY": KEY}, "fiit", "llm.fiiture.sk", FIIT_MODEL,
     list(FIIT_EVAL_MODELS)),
])
def test_info_shows_profile_and_models_but_no_key(env, variables, profile, provider, model, evaluation):
    env(**variables)
    response = TestClient(create_app(ServiceSettings(_env_file=None))).get("/v1/info")
    assert response.status_code == 200 and KEY not in response.text
    assert response.json()["models"] == {"profile": profile, "llm_provider": provider, "llm": model,
                                         "eval": evaluation, "embeddings": "all-MiniLM-L6-v2"}
