"""
Unit tests for Anthropic provider.

All tests use mocked responses - no real API calls.
"""

import sys
from unittest.mock import MagicMock

import pytest

# Mock the anthropic module before importing provider
mock_anthropic_module = MagicMock()
sys.modules["anthropic"] = mock_anthropic_module

from eq_chatbot_core.providers.anthropic_provider import AnthropicProvider
from eq_chatbot_core.providers.base import (
    AuthenticationError,
    ContextLengthError,
    ProviderError,
    RateLimitError,
)

# =============================================================================
# Fixtures
# =============================================================================


def _assert_pinned_http_client(call_kwargs):
    """The SDK client must be routed through the DNS-rebinding-aware transport."""
    http_client = call_kwargs["http_client"]
    transport = http_client._transport
    assert type(transport).__name__ == "_RevalidatingHostTransport", (
        f"expected pinned transport, got {type(transport).__name__}"
    )


@pytest.fixture
def mock_anthropic_response():
    """Create a mock Anthropic message response."""
    response = MagicMock()
    response.model = "claude-sonnet-4-20250514"
    response.content = [MagicMock(type="text", text="Test response")]
    response.usage = MagicMock(input_tokens=10, output_tokens=5)
    response.stop_reason = "end_turn"
    response.model_dump.return_value = {"id": "test", "model": "claude-sonnet-4-20250514"}
    return response


@pytest.fixture
def mock_anthropic_stream():
    """Create mock streaming events."""

    class StreamContext:
        def __init__(self):
            self.events = []
            # Message start with input tokens
            msg_start = MagicMock()
            msg_start.type = "message_start"
            msg_start.message = MagicMock()
            msg_start.message.usage = MagicMock(input_tokens=10)
            self.events.append(msg_start)

            # Content deltas
            for text in ["Hello", " ", "World", "!"]:
                delta = MagicMock()
                delta.type = "content_block_delta"
                delta.delta = MagicMock(text=text)
                self.events.append(delta)

            # Message delta with output tokens
            msg_delta = MagicMock()
            msg_delta.type = "message_delta"
            msg_delta.usage = MagicMock(output_tokens=5)
            self.events.append(msg_delta)

            # Message stop
            msg_stop = MagicMock()
            msg_stop.type = "message_stop"
            self.events.append(msg_stop)

        def __enter__(self):
            return iter(self.events)

        def __exit__(self, *args):
            pass

    return StreamContext


@pytest.fixture
def mock_models_list():
    """Create mock models list response."""
    models = MagicMock()
    models.data = [
        MagicMock(id="claude-sonnet-4-20250514", display_name="Claude 4 Sonnet", created_at="2025-05-14"),
        MagicMock(id="claude-3-5-sonnet-20241022", display_name="Claude 3.5 Sonnet", created_at="2024-10-22"),
        MagicMock(id="claude-3-5-haiku-20241022", display_name="Claude 3.5 Haiku", created_at="2024-10-22"),
        MagicMock(id="claude-3-opus-20240229", display_name="Claude 3 Opus", created_at="2024-02-29"),
    ]
    # The SDK page is iterated (that follows pagination), not read via `.data`.
    models.__iter__.side_effect = lambda: iter(models.data)
    return models


# =============================================================================
# Provider Initialization Tests
# =============================================================================


@pytest.mark.unit
class TestAnthropicProviderInit:
    """Test Anthropic provider initialization."""

    def test_init_with_custom_params(self):
        """Test initialization with custom parameters."""
        # Loopback URL keeps the SSRF guard's validate_url hermetic (no DNS).
        provider = AnthropicProvider(
            api_key="sk-ant-test-key",
            base_url="http://localhost:8080",
            timeout=120.0,
            max_retries=5,
        )

        assert provider.base_url == "http://localhost:8080"
        assert provider.timeout == 120.0
        assert provider.max_retries == 5

    def test_ssrf_metadata_blocked(self):
        with pytest.raises(ValueError):
            AnthropicProvider(api_key="sk-ant-test-key", base_url="http://169.254.169.254")

    def test_private_range_blocked(self):
        with pytest.raises(ValueError):
            AnthropicProvider(api_key="sk-ant-test-key", base_url="http://10.0.0.5")

    def test_non_http_scheme_blocked(self):
        with pytest.raises(ValueError):
            AnthropicProvider(api_key="sk-ant-test-key", base_url="file:///etc/passwd")

    def test_lazy_client_initialization(self):
        """Test that client is lazily initialized."""
        provider = AnthropicProvider(api_key="sk-ant-test-key")
        assert provider._client is None

    def test_client_property_creates_client(self):
        """Test that accessing client creates the Anthropic instance."""
        mock_anthropic_class = MagicMock()
        mock_anthropic_module.Anthropic = mock_anthropic_class

        provider = AnthropicProvider(api_key="sk-ant-test-key")
        provider._client = None

        _ = provider.client

        kwargs = mock_anthropic_class.call_args.kwargs
        _assert_pinned_http_client(kwargs)
        assert {k: v for k, v in kwargs.items() if k != "http_client"} == {
            "api_key": "sk-ant-test-key",
            "base_url": AnthropicProvider.DEFAULT_BASE_URL,
            "timeout": 60.0,
            "max_retries": 2,
        }

    def test_client_reuses_instance(self):
        """Test that client is only created once."""
        mock_anthropic_class = MagicMock()
        mock_anthropic_module.Anthropic = mock_anthropic_class

        provider = AnthropicProvider(api_key="sk-ant-test-key")
        provider._client = None

        _ = provider.client
        _ = provider.client
        _ = provider.client

        mock_anthropic_class.assert_called_once()


# =============================================================================
# System Prompt Extraction Tests
# =============================================================================


@pytest.mark.unit
class TestSystemPromptExtraction:
    """Test system prompt extraction from messages."""

    def test_extract_single_system_prompt(self):
        """Test extracting single system prompt."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        messages = [
            {"role": "system", "content": "You are helpful."},
            {"role": "user", "content": "Hello"},
        ]

        system, filtered = provider._extract_system_prompt(messages)

        assert system == "You are helpful."
        assert len(filtered) == 1
        assert filtered[0]["role"] == "user"

    def test_extract_multiple_system_prompts(self):
        """Test concatenating multiple system prompts."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        messages = [
            {"role": "system", "content": "You are helpful."},
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "Hello"},
        ]

        system, filtered = provider._extract_system_prompt(messages)

        assert "You are helpful." in system
        assert "Be concise." in system
        assert len(filtered) == 1

    def test_no_system_prompt(self):
        """Test when no system prompt exists."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        messages = [
            {"role": "user", "content": "Hello"},
            {"role": "assistant", "content": "Hi!"},
        ]

        system, filtered = provider._extract_system_prompt(messages)

        assert system is None
        assert len(filtered) == 2

    def test_system_prompt_with_cache_control_emits_blocks(self):
        """Test that cache_control hint switches output to content-block list."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        messages = [
            {
                "role": "system",
                "content": "Long FastReport context here.",
                "cache_control": {"type": "ephemeral"},
            },
            {"role": "user", "content": "Hello"},
        ]

        system, filtered = provider._extract_system_prompt(messages)

        # Content-block list, not a plain string — Anthropic prompt-caching shape.
        assert isinstance(system, list)
        assert len(system) == 1
        assert system[0] == {
            "type": "text",
            "text": "Long FastReport context here.",
            "cache_control": {"type": "ephemeral"},
        }
        assert len(filtered) == 1

    def test_mixed_system_prompts_with_partial_cache_control(self):
        """A single cache_control hint on one of several system messages still
        switches the whole emission to content blocks; the un-tagged ones come
        through as plain text blocks. Anthropic caches up to the last tagged
        block in the prefix."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        messages = [
            {"role": "system", "content": "Persona instructions."},
            {
                "role": "system",
                "content": "Knowledge base section.",
                "cache_control": {"type": "ephemeral"},
            },
            {"role": "user", "content": "Hello"},
        ]

        system, filtered = provider._extract_system_prompt(messages)

        assert isinstance(system, list)
        assert len(system) == 2
        # First block: no cache_control key — un-tagged passes through as text only.
        assert system[0] == {"type": "text", "text": "Persona instructions."}
        # Second block carries the hint.
        assert system[1]["cache_control"] == {"type": "ephemeral"}
        assert system[1]["text"] == "Knowledge base section."
        assert len(filtered) == 1


# =============================================================================
# Tool Conversion Tests
# =============================================================================


@pytest.mark.unit
class TestToolConversion:
    """Test OpenAI-style to Anthropic tool conversion."""

    def test_convert_single_tool(self):
        """Test converting a single tool."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        tools = [
            {
                "type": "function",
                "function": {
                    "name": "get_weather",
                    "description": "Get weather for a city",
                    "parameters": {
                        "type": "object",
                        "properties": {"location": {"type": "string"}},
                    },
                },
            }
        ]

        converted = provider._convert_tools_to_anthropic(tools)

        assert len(converted) == 1
        assert converted[0]["name"] == "get_weather"
        assert converted[0]["description"] == "Get weather for a city"
        assert "input_schema" in converted[0]

    def test_convert_multiple_tools(self):
        """Test converting multiple tools."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        tools = [
            {"type": "function", "function": {"name": "tool1", "description": "First tool"}},
            {"type": "function", "function": {"name": "tool2", "description": "Second tool"}},
        ]

        converted = provider._convert_tools_to_anthropic(tools)

        assert len(converted) == 2
        assert converted[0]["name"] == "tool1"
        assert converted[1]["name"] == "tool2"

    def test_convert_none_tools(self):
        """Test that None tools returns None."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        assert provider._convert_tools_to_anthropic(None) is None

    def test_convert_empty_tools(self):
        """Test that empty tools returns None."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        assert provider._convert_tools_to_anthropic([]) is None


# =============================================================================
# Chat Completion Tests
# =============================================================================


@pytest.mark.unit
class TestAnthropicChatCompletion:
    """Test chat completion functionality."""

    def test_simple_completion(self, mock_anthropic_response):
        """Test simple chat completion."""
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_anthropic_response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        response = provider.chat_completion(messages=[{"role": "user", "content": "Hello"}])

        assert response.content == "Test response"
        assert response.model == "claude-sonnet-4-20250514"
        assert response.input_tokens == 10
        assert response.output_tokens == 5
        assert response.finish_reason == "end_turn"

    def test_completion_with_system_prompt(self, mock_anthropic_response):
        """Test completion with system prompt."""
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_anthropic_response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        provider.chat_completion(
            messages=[
                {"role": "system", "content": "You are helpful."},
                {"role": "user", "content": "Hello"},
            ]
        )

        call_args = mock_client.messages.create.call_args
        assert call_args.kwargs["system"] == "You are helpful."
        # System message should be filtered out
        assert len(call_args.kwargs["messages"]) == 1

    def test_completion_with_model(self, mock_anthropic_response):
        """Test completion with specific model."""
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_anthropic_response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        provider.chat_completion(
            messages=[{"role": "user", "content": "Hello"}],
            model="claude-3-5-haiku-20241022",
        )

        call_args = mock_client.messages.create.call_args
        assert call_args.kwargs["model"] == "claude-3-5-haiku-20241022"

    def test_completion_with_temperature(self, mock_anthropic_response):
        """Temperature must reach the SDK through extra_body, never as a kwarg.

        anthropic 1.0.0 removed the parameter from messages.create(); a top-level
        kwarg raises TypeError.
        """
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_anthropic_response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        provider.chat_completion(
            messages=[{"role": "user", "content": "Hello"}],
            # Explicit: the Claude 5 generation (and thus the current default)
            # takes no temperature at all, so the transport path needs a model
            # that still accepts one.
            model="claude-sonnet-4-6",
            temperature=0.5,
        )

        call_args = mock_client.messages.create.call_args
        assert "temperature" not in call_args.kwargs
        assert call_args.kwargs["extra_body"]["temperature"] == 0.5

    def test_completion_claude_opus3_gets_temperature(self, mock_anthropic_response):
        """Test that claude-3-opus receives clamped temperature (max 1.0)."""
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_anthropic_response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        provider.chat_completion(
            messages=[{"role": "user", "content": "Hello"}],
            model="claude-3-opus-20240229",
            temperature=0.5,
        )

        call_args = mock_client.messages.create.call_args
        assert call_args.kwargs["extra_body"]["temperature"] == 0.5

    def test_completion_temperature_clamped_above_max(self, mock_anthropic_response):
        """Test temperature > 1.0 is clamped to 1.0 for Claude models."""
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_anthropic_response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        provider.chat_completion(
            messages=[{"role": "user", "content": "Hello"}],
            model="claude-sonnet-4-5-20250929",
            temperature=1.5,  # Above max, should be clamped to 1.0
        )

        call_args = mock_client.messages.create.call_args
        assert call_args.kwargs["extra_body"]["temperature"] == 1.0

    def test_completion_with_max_tokens(self, mock_anthropic_response):
        """Test completion with max_tokens."""
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_anthropic_response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        provider.chat_completion(
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=100,
        )

        call_args = mock_client.messages.create.call_args
        assert call_args.kwargs["max_tokens"] == 100

    def test_completion_default_max_tokens(self, mock_anthropic_response):
        """Test completion uses default max_tokens."""
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_anthropic_response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        provider.chat_completion(
            messages=[{"role": "user", "content": "Hello"}],
        )

        call_args = mock_client.messages.create.call_args
        assert call_args.kwargs["max_tokens"] == 4096

    def test_completion_with_tools(self):
        """Test completion with tool calls."""
        # Create response with tool use
        # Note: MagicMock's `name` parameter is special - must set as attribute
        response = MagicMock()
        response.model = "claude-sonnet-4-20250514"

        # Create tool_use mock with name as attribute (not constructor param)
        tool_use_mock = MagicMock()
        tool_use_mock.type = "tool_use"
        tool_use_mock.id = "tool_123"
        tool_use_mock.name = "get_weather"
        tool_use_mock.input = {"location": "Paris"}

        response.content = [tool_use_mock]
        response.usage = MagicMock(input_tokens=20, output_tokens=10)
        response.stop_reason = "tool_use"
        response.model_dump.return_value = {}

        mock_client = MagicMock()
        mock_client.messages.create.return_value = response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        tools = [{"type": "function", "function": {"name": "get_weather"}}]

        result = provider.chat_completion(
            messages=[{"role": "user", "content": "Weather in Paris?"}],
            tools=tools,
        )

        assert result.finish_reason == "tool_use"
        assert len(result.tool_calls) == 1
        assert result.tool_calls[0]["function"]["name"] == "get_weather"

    def test_completion_mixed_content(self):
        """Test completion with mixed text and tool content."""
        response = MagicMock()
        response.model = "claude-sonnet-4-20250514"
        response.content = [
            MagicMock(type="text", text="Let me check. "),
            MagicMock(type="text", text="Here is the result."),
        ]
        response.usage = MagicMock(input_tokens=10, output_tokens=8)
        response.stop_reason = "end_turn"
        response.model_dump.return_value = {}

        mock_client = MagicMock()
        mock_client.messages.create.return_value = response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        result = provider.chat_completion(messages=[{"role": "user", "content": "Test"}])

        assert result.content == "Let me check. Here is the result."


# =============================================================================
# Stream Completion Tests
# =============================================================================


@pytest.mark.unit
class TestAnthropicStreamCompletion:
    """Test streaming completion functionality."""

    def test_stream_completion(self, mock_anthropic_stream):
        """Test streaming completion."""
        mock_client = MagicMock()
        mock_client.messages.stream.return_value = mock_anthropic_stream()
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        chunks = list(provider.stream_completion(messages=[{"role": "user", "content": "Hello"}]))

        # Should have content chunks + final
        assert len(chunks) >= 1

        # Combine content
        full_content = "".join(c.content for c in chunks if c.content)
        assert full_content == "Hello World!"

        # Last chunk should be final
        final_chunks = [c for c in chunks if c.is_final]
        assert len(final_chunks) == 1
        assert final_chunks[0].finish_reason == "end_turn"

    def test_stream_includes_usage(self, mock_anthropic_stream):
        """Test streaming includes usage on final chunk."""
        mock_client = MagicMock()
        mock_client.messages.stream.return_value = mock_anthropic_stream()
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        chunks = list(provider.stream_completion(messages=[{"role": "user", "content": "Hello"}]))

        final_chunk = [c for c in chunks if c.is_final][0]
        assert final_chunk.input_tokens == 10
        assert final_chunk.output_tokens == 5

    def test_stream_reports_cache_usage(self, mock_anthropic_stream):
        """Cache reads and writes arrive with message_start and end up on the final chunk."""
        stream = mock_anthropic_stream()
        stream.events[0].message.usage = MagicMock(
            input_tokens=12, cache_read_input_tokens=9000, cache_creation_input_tokens=300
        )
        mock_client = MagicMock()
        mock_client.messages.stream.return_value = stream
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        chunks = list(provider.stream_completion(messages=[{"role": "user", "content": "Hello"}]))

        final_chunk = [c for c in chunks if c.is_final][0]
        assert (final_chunk.input_tokens, final_chunk.cache_read_tokens, final_chunk.cache_creation_tokens) == (
            12,
            9000,
            300,
        )

    def test_stream_without_cache_usage_reports_zero(self, mock_anthropic_stream):
        """A provider answer without cache fields leaves both counters at 0."""
        mock_client = MagicMock()
        mock_client.messages.stream.return_value = mock_anthropic_stream()
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        chunks = list(provider.stream_completion(messages=[{"role": "user", "content": "Hello"}]))

        final_chunk = [c for c in chunks if c.is_final][0]
        assert (final_chunk.cache_read_tokens, final_chunk.cache_creation_tokens) == (0, 0)

    def test_completion_reports_cache_usage_and_marks_the_tool_list(self, mock_anthropic_response):
        """Opting in on the system prompt also gives the tool list its own cache breakpoint."""
        mock_anthropic_response.usage = MagicMock(
            input_tokens=7, output_tokens=5, cache_read_input_tokens=4000, cache_creation_input_tokens=0
        )
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_anthropic_response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        tools = [
            {"type": "function", "function": {"name": "first", "parameters": {"type": "object"}}},
            {"type": "function", "function": {"name": "last", "parameters": {"type": "object"}}},
        ]
        result = provider.chat_completion(
            messages=[
                {"role": "system", "content": "Stable instructions.", "cache_control": {"type": "ephemeral"}},
                {"role": "user", "content": "Hello"},
            ],
            tools=tools,
        )

        assert (result.input_tokens, result.cache_read_tokens, result.cache_creation_tokens) == (7, 4000, 0)
        assert result.total_tokens == 12
        sent = mock_client.messages.create.call_args.kwargs
        assert "cache_control" not in sent["tools"][0]
        assert sent["tools"][-1]["cache_control"] == {"type": "ephemeral"}
        assert sent["system"][0]["cache_control"] == {"type": "ephemeral"}

    def test_tool_list_stays_unmarked_without_opt_in(self, mock_anthropic_response):
        """No cache_control on the system prompt: the request is exactly what it was before."""
        mock_client = MagicMock()
        mock_client.messages.create.return_value = mock_anthropic_response
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        provider.chat_completion(
            messages=[{"role": "system", "content": "Plain."}, {"role": "user", "content": "Hello"}],
            tools=[{"type": "function", "function": {"name": "only", "parameters": {"type": "object"}}}],
        )

        sent = mock_client.messages.create.call_args.kwargs
        assert "cache_control" not in sent["tools"][-1]
        assert sent["system"] == "Plain."

    def test_stream_with_system_prompt(self, mock_anthropic_stream):
        """Test streaming with system prompt."""
        mock_client = MagicMock()
        mock_client.messages.stream.return_value = mock_anthropic_stream()
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        list(
            provider.stream_completion(
                messages=[
                    {"role": "system", "content": "Be helpful"},
                    {"role": "user", "content": "Hello"},
                ]
            )
        )

        call_args = mock_client.messages.stream.call_args
        assert call_args.kwargs["system"] == "Be helpful"


# =============================================================================
# List Models Tests
# =============================================================================


@pytest.mark.unit
class TestAnthropicListModels:
    """Test list_models functionality."""

    def test_list_models(self, mock_models_list):
        """Test listing models from API."""
        mock_client = MagicMock()
        mock_client.models.list.return_value = mock_models_list
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        models = provider.list_models()

        assert len(models) == 4
        model_ids = [m["id"] for m in models]
        assert "claude-sonnet-4-20250514" in model_ids
        assert "claude-3-5-sonnet-20241022" in model_ids

    def test_list_models_sorted_by_date(self, mock_models_list):
        """Test that models are sorted by creation date (newest first)."""
        mock_client = MagicMock()
        mock_client.models.list.return_value = mock_models_list
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None
        models = provider.list_models()

        # First model should be newest (2025-05-14)
        assert models[0]["id"] == "claude-sonnet-4-20250514"


# =============================================================================
# Error Handling Tests
# =============================================================================


@pytest.mark.unit
class TestAnthropicErrorHandling:
    """Test error handling in Anthropic provider."""

    def test_error_scrubs_secret(self):
        """Provider errors must not leak API keys into the message."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        err = provider._handle_error(Exception("500 error for key sk-leakedsecret12345"))
        assert "sk-leakedsecret12345" not in str(err)

    def test_rate_limit_error(self):
        """Test handling of rate limit errors."""
        mock_client = MagicMock()
        mock_client.messages.create.side_effect = Exception("Error code: 429 - Rate limit exceeded")
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None

        with pytest.raises(RateLimitError) as exc_info:
            provider.chat_completion(messages=[{"role": "user", "content": "Hi"}])

        assert exc_info.value.status_code == 429
        assert exc_info.value.provider == "anthropic"

    def test_authentication_error(self):
        """Test handling of authentication errors."""
        mock_client = MagicMock()
        mock_client.messages.create.side_effect = Exception("Error code: 401 - Authentication failed")
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-invalid", model="test-model")
        provider._client = None

        with pytest.raises(AuthenticationError) as exc_info:
            provider.chat_completion(messages=[{"role": "user", "content": "Hi"}])

        assert exc_info.value.status_code == 401
        assert exc_info.value.provider == "anthropic"

    def test_context_length_error(self):
        """Test handling of context length errors."""
        mock_client = MagicMock()
        mock_client.messages.create.side_effect = Exception("prompt is too long: 250000 tokens > 200000 maximum")
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None

        with pytest.raises(ContextLengthError) as exc_info:
            provider.chat_completion(messages=[{"role": "user", "content": "Hi"}])

        assert exc_info.value.provider == "anthropic"

    def test_generic_error(self):
        """Test handling of generic errors."""
        mock_client = MagicMock()
        mock_client.messages.create.side_effect = Exception("Unknown error")
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None

        with pytest.raises(ProviderError) as exc_info:
            provider.chat_completion(messages=[{"role": "user", "content": "Hi"}])

        assert exc_info.value.provider == "anthropic"
        assert type(exc_info.value) is ProviderError

    def test_stream_error_handling(self):
        """Test error handling during streaming."""
        mock_client = MagicMock()
        mock_client.messages.stream.side_effect = Exception("Stream error")
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        provider._client = None

        with pytest.raises(ProviderError):
            list(provider.stream_completion(messages=[{"role": "user", "content": "Hi"}]))

    def test_list_models_error_handling(self):
        """Test error handling in list_models."""
        mock_client = MagicMock()
        mock_client.models.list.side_effect = Exception("Error code: 401")
        mock_anthropic_module.Anthropic.return_value = mock_client

        provider = AnthropicProvider(api_key="sk-ant-invalid", model="test-model")
        provider._client = None

        with pytest.raises(AuthenticationError):
            provider.list_models()


# =============================================================================
# Provider Properties Tests
# =============================================================================


@pytest.mark.unit
class TestAnthropicProviderProperties:
    """Test provider properties and constants."""

    def test_provider_name(self):
        """Test provider_name property."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        assert provider.provider_name == "anthropic"

    def test_default_base_url(self):
        """Test default base URL constant."""
        assert AnthropicProvider.DEFAULT_BASE_URL == "https://api.anthropic.com"

    def test_repr(self):
        """Test string representation."""
        provider = AnthropicProvider(api_key="sk-ant-test", model="test-model")
        repr_str = repr(provider)
        assert "AnthropicProvider" in repr_str
        assert "anthropic" in repr_str
