"""Requests keep the text watermark of the model (EU AI Act Art. 50(2)).

Chat text carries no metadata: the watermark is set by the model while it writes.
The library's part is to request it where it is off by default (Mistral) and not
to send what can suppress it (sampling parameters on the Messages API).
"""

import pytest

from eq_chatbot_core.providers.anthropic_provider import AnthropicProvider
from eq_chatbot_core.providers.langdock_provider import LangDockProvider
from eq_chatbot_core.providers.litellm_provider import LiteLLMProvider
from eq_chatbot_core.providers.local_provider import LocalLLMProvider
from eq_chatbot_core.providers.openai_provider import OpenAIProvider
from tests.wire_server import Reply, anthropic_message_body, anthropic_stream_events, chat_body, stream_events

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("clean_param_memory")]
MSG = [{"role": "user", "content": "x"}]
CHAT = ("POST", "/v1/chat/completions")
MISTRAL_HOSTS = [
    "https://api.mistral.ai/v1",
    "https://api.eu.mistral.ai/v1",
    "https://API.Mistral.AI/v1",
    "https://api.mistral.ai./v1",
]


def _anthropic(wire_server):
    return AnthropicProvider(api_key="k", base_url=wire_server.root_url, max_retries=0), "/v1/messages"


def _langdock(wire_server):
    provider = LangDockProvider(api_key="k", base_url=wire_server.root_url, max_retries=0, backend="anthropic")
    return provider, "/anthropic/eu/v1/messages"


both = pytest.mark.parametrize("make", [_anthropic, _langdock], ids=["anthropic", "langdock-anthropic"])


# --- Messages API: no sampling parameter unless the caller insists -------------


@both
@pytest.mark.parametrize("call", [{}, {"temperature": 0.0}, {"temperature": 1.4}], ids=["default", "zero", "high"])
def test_messages_api_gets_no_temperature(wire_server, make, call):
    provider, path = make(wire_server)
    wire_server.expect("POST", path, Reply(body=anthropic_message_body("hallo")))
    assert provider.chat_completion(MSG, model="m", max_tokens=50, **call).content == "hallo"
    (sent,) = [r.json for r in wire_server.requests]
    assert not {"temperature", "top_p", "top_k"} & sent.keys()
    assert sent["max_tokens"] == 50


@both
def test_messages_api_stream_gets_no_temperature(wire_server, make):
    provider, path = make(wire_server)
    wire_server.expect("POST", path, Reply(sse=anthropic_stream_events(["hal", "lo"])))
    chunks = list(provider.stream_completion(MSG, model="m", temperature=0.3))
    assert "".join(c.content for c in chunks) == "hallo"
    assert "temperature" not in wire_server.requests[0].json


@both
def test_explicit_extra_body_temperature_still_reaches_the_api(wire_server, make):
    """The way out for a caller that needs a temperature more than the watermark."""
    provider, path = make(wire_server)
    wire_server.expect("POST", path, Reply(body=anthropic_message_body()))
    provider.chat_completion(MSG, model="m", extra_body={"temperature": 0.2})
    assert wire_server.requests[0].json["temperature"] == 0.2


@both
def test_check_model_reports_that_temperature_is_not_sent(wire_server, make):
    provider, path = make(wire_server)
    wire_server.expect("POST", path, Reply(sse=anthropic_stream_events(["OK"])))
    check = provider.check_model("m", temperature=0.7, tools=False, vision=False, probe_limit=False)
    assert check.text == "ok"
    assert check.adjustments == ["temperature"]


@both
def test_restored_check_result_does_not_block_a_forced_temperature(wire_server, make):
    """A consumer stores ``check.adjustments`` and seeds them after a restart."""
    provider, path = make(wire_server)
    provider.seed_adjustments("m", ["temperature"])
    wire_server.expect("POST", path, Reply(sse=anthropic_stream_events(["OK"])))
    list(provider.stream_completion(MSG, model="m", extra_body={"temperature": 0.2}))
    assert wire_server.requests[0].json["temperature"] == 0.2


def test_langdock_openai_backend_keeps_the_temperature(wire_server):
    wire_server.expect("POST", "/openai/eu/v1/chat/completions", Reply(sse=stream_events(["OK"])))
    provider = LangDockProvider(api_key="k", base_url=wire_server.root_url, max_retries=0, backend="openai")
    check = provider.check_model("m", temperature=0.7, tools=False, vision=False, probe_limit=False)
    assert check.adjustments == []
    assert wire_server.requests[0].json["temperature"] == 0.7


# --- Mistral: the watermark is off unless every request asks for it ------------


def _params(provider, **kwargs):
    return provider._build_params(MSG, "m", 0.7, None, None, **kwargs)


@pytest.fixture
def no_dns(monkeypatch):
    monkeypatch.setattr("eq_chatbot_core.utils.url_validation.validate_url", lambda url, **kwargs: url)


@pytest.mark.usefixtures("no_dns")
@pytest.mark.parametrize("provider_cls", [OpenAIProvider, LiteLLMProvider])
@pytest.mark.parametrize("base_url", MISTRAL_HOSTS)
def test_mistral_endpoint_is_asked_for_the_watermark(provider_cls, base_url):
    assert _params(provider_cls(api_key="k", base_url=base_url))["extra_body"] == {"watermarking": True}


@pytest.mark.usefixtures("no_dns")
def test_caller_extra_body_is_kept_and_not_mutated():
    own = {"safe_prompt": True}
    provider = OpenAIProvider(api_key="k", base_url=MISTRAL_HOSTS[0])
    assert _params(provider, extra_body=own)["extra_body"] == {"safe_prompt": True, "watermarking": True}
    assert own == {"safe_prompt": True}


@pytest.mark.usefixtures("no_dns")
def test_caller_can_switch_the_watermark_off():
    provider = OpenAIProvider(api_key="k", base_url=MISTRAL_HOSTS[0])
    assert _params(provider, extra_body={"watermarking": False})["extra_body"] == {"watermarking": False}


@pytest.mark.usefixtures("no_dns")
@pytest.mark.parametrize(
    "base_url",
    [
        "https://api.openai.com/v1",
        "https://notmistral.ai/v1",
        "https://mistral.ai.example.com/v1",
        "https://gw.example.com/mistral.ai/v1",
    ],
)
def test_other_endpoints_do_not_get_the_parameter(base_url):
    assert "extra_body" not in _params(OpenAIProvider(api_key="k", base_url=base_url))


@pytest.mark.parametrize("stream", [False, True], ids=["chat", "stream"])
def test_watermarking_travels_at_the_top_level_of_the_body(wire_server, monkeypatch, stream):
    monkeypatch.setattr("eq_chatbot_core.providers.openai_compatible.MISTRAL_DOMAIN", "127.0.0.1")
    wire_server.expect(*CHAT, Reply(sse=stream_events(["OK"])) if stream else Reply(body=chat_body()))
    provider = LocalLLMProvider(base_url=wire_server.base_url, max_retries=0)
    if stream:
        list(provider.stream_completion(MSG, model="m"))
    else:
        provider.chat_completion(MSG, model="m")
    assert wire_server.requests[0].json["watermarking"] is True
