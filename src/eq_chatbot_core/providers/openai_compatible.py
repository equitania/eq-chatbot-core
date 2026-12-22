"""
Shared implementation for providers speaking the OpenAI Chat Completions API.

Several gateways (IONOS AI Model Hub, Melious.ai, LiteLLM/vLLM proxies) expose an
endpoint that is wire-compatible with OpenAI and are therefore driven by the same
``openai`` SDK code. Before this base class existed, each provider carried a
byte-identical copy of ``chat_completion`` / ``stream_completion`` /
``list_models`` / ``_handle_error`` — which meant every hardening fix had to be
applied N times and was, in practice, applied inconsistently.

Subclasses configure behaviour through class attributes and normally only need to
declare those; override a method solely where the gateway genuinely differs.

Example:
    class MyGatewayProvider(OpenAICompatibleProvider):
        PROVIDER_NAME = "mygateway"
        DEFAULT_BASE_URL = "https://api.example.com/v1"
"""

import itertools
import logging
from collections.abc import Iterator
from typing import Any, ClassVar, TypeVar
from urllib.parse import urlsplit

from eq_chatbot_core.providers import param_learning
from eq_chatbot_core.providers.base import (
    AuthenticationError,
    BaseLLMProvider,
    ContextLengthError,
    LLMResponse,
    OverloadedError,
    ProviderError,
    RateLimitError,
    StreamChunk,
    ToolDefinition,
    normalize_tools,
)
from eq_chatbot_core.providers.stream_accumulator import ToolCallAccumulator
from eq_chatbot_core.providers.temperature_constraints import clamp_temperature
from eq_chatbot_core.utils.secret_scrub import scrub_secrets

_logger = logging.getLogger(__name__)

# Mistral marks generated text (EU AI Act Art. 50(2)) only when a request asks for
# it, for every text model: docs.mistral.ai/inference/watermarking. Other endpoints
# reject or ignore the parameter, so the endpoint's host decides, not the model.
MISTRAL_DOMAIN = "mistral.ai"

_Self = TypeVar("_Self", bound="OpenAICompatibleProvider")


def _prime_stream(stream: Any) -> Iterator[Any]:
    """Read the first chunk now, so an error event at the start of a stream raises here.

    Returns an iterator over that chunk and the rest. The stream is closed when
    the first read fails, so a retry does not leave a connection open.
    """
    iterator = iter(stream)
    read: list[Any] = []
    try:
        while True:
            chunk = next(iterator)
            read.append(chunk)
            # While a model is checked (param_learning.exploring), read on to the
            # first chunk that carries an answer: some gateways report a refusal
            # after an empty opening chunk, and only a refusal inside the retry
            # loop can be explored.
            if not param_learning.is_exploring() or _carries_answer(chunk):
                break
    except StopIteration:
        pass
    except BaseException:
        close = getattr(stream, "close", None)
        if close is not None:
            close()
        raise
    return itertools.chain(read, iterator)


def _carries_answer(chunk: Any) -> bool:
    for choice in getattr(chunk, "choices", None) or ():
        delta = getattr(choice, "delta", None)
        if (
            getattr(choice, "finish_reason", None)
            or getattr(delta, "content", None)
            or getattr(delta, "tool_calls", None)
        ):
            return True
    return False


class OpenAICompatibleProvider(BaseLLMProvider):
    """
    Base class for OpenAI-wire-compatible providers driven by the ``openai`` SDK.

    Class attributes:
        PROVIDER_NAME: Value returned by :attr:`provider_name`.
        DEFAULT_BASE_URL: Endpoint used when the caller passes no ``base_url``.
            Set to ``None`` for gateways that have no meaningful default and must
            receive an explicit endpoint (e.g. a self-hosted LiteLLM proxy).
        ALLOW_PRIVATE_RANGES: Passed to the SSRF guard. ``False`` for fixed public
            cloud endpoints; ``True`` for gateways that may legitimately live on a
            LAN. Cloud-metadata and link-local targets stay blocked either way.
        MISSING_BASE_URL_MESSAGE: Error text raised when ``DEFAULT_BASE_URL`` is
            ``None`` and the caller supplied no ``base_url``.
        _validate_default_url: Validate ``DEFAULT_BASE_URL`` at construction too.
            ``False`` for providers that never did a DNS lookup for their
            built-in default; the pinned transport validates it on first use.

    Extension hooks (override only where the gateway genuinely differs):
        ``_token_param``, ``_default_headers``, ``_client_kwargs``,
        ``_error_from_message``.
    """

    PROVIDER_NAME: ClassVar[str] = ""
    DEFAULT_BASE_URL: ClassVar[str | None] = None
    ALLOW_PRIVATE_RANGES: ClassVar[bool] = False
    # Ask for token usage in streams. Off for servers that reject the option.
    STREAM_INCLUDE_USAGE: ClassVar[bool] = True
    MISSING_BASE_URL_MESSAGE: ClassVar[str] = (
        "This provider requires an explicit base_url; there is no default endpoint."
    )
    # Validate DEFAULT_BASE_URL at construction too. True keeps the behaviour of
    # the providers that already inherit this class; providers that never did a
    # DNS lookup for their built-in default set it False.
    _validate_default_url: ClassVar[bool] = True

    def __init__(
        self,
        api_key: str,
        base_url: str | None = None,
        timeout: float = 60.0,
        max_retries: int = 2,
        model: str | None = None,
    ):
        """
        Initialize the provider.

        Args:
            api_key: API key sent as ``Authorization: Bearer <api_key>``.
            base_url: OpenAI-compatible endpoint. Falls back to
                ``DEFAULT_BASE_URL``; required when that is ``None``.
            timeout: Request timeout in seconds.
            max_retries: Number of retries on transient failures.
            model: Model used when a call passes none (there is no built-in default).

        Raises:
            ValueError: If ``base_url`` is missing/empty with no default
                available, or if it fails URL validation.
        """
        # Initialize the client attribute BEFORE validation so close()/__del__
        # stay safe if the SSRF guard below raises.
        self._client: Any = None  # Lazy initialization

        effective_base_url = base_url or self.DEFAULT_BASE_URL
        if not effective_base_url or not effective_base_url.strip():
            raise ValueError(self.MISSING_BASE_URL_MESSAGE)

        # SSRF guard: a caller-supplied base_url is validated now. A built-in
        # default costs no DNS round-trip until the client is created — the
        # pinned transport validates it then. Imported lazily (import cycle).
        if base_url or self._validate_default_url:
            from eq_chatbot_core.utils.url_validation import validate_url

            validate_url(effective_base_url, allow_private_ranges=self.ALLOW_PRIVATE_RANGES)

        super().__init__(api_key, effective_base_url, timeout, max_retries, model)
        # Keep the validated URL under a non-optional type: the base attribute
        # is `str | None`, but construction fails above when it would be empty.
        self._effective_base_url: str = effective_base_url

    @property
    def provider_name(self) -> str:
        return self.PROVIDER_NAME

    @property
    def client(self) -> Any:
        """Lazy initialization of the OpenAI-compatible client."""
        if self._client is None:
            try:
                from openai import OpenAI
            except ImportError as e:
                raise ImportError("OpenAI package not installed. Install with: pip install openai") from e

            # Route the SDK through an httpx client whose transport re-checks DNS
            # on every connect. Without it the constructor's validate_url() only
            # covers one point in time and an attacker-controlled hostname can
            # re-resolve to an internal address before the socket opens.
            import httpx2

            from eq_chatbot_core.utils.url_validation import build_pinned_transport_for_url

            self._client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=self.timeout,
                max_retries=self._sdk_max_retries(),
                default_headers=self._default_headers() or None,
                http_client=httpx2.Client(
                    transport=build_pinned_transport_for_url(
                        self._effective_base_url,
                        allow_private_ranges=self.ALLOW_PRIVATE_RANGES,
                    ),
                    timeout=self.timeout,
                ),
                **self._client_kwargs(),
            )
        return self._client

    def _sdk_max_retries(self) -> int:
        """Retry count handed to the OpenAI SDK (it retries 429/5xx, timeouts and connection errors)."""
        return self.max_retries

    def _default_headers(self) -> dict[str, str]:
        """Extra HTTP headers for every request (e.g. OpenRouter attribution)."""
        return {}

    def _client_kwargs(self) -> dict[str, Any]:
        """Extra keyword arguments for the ``openai.OpenAI`` constructor."""
        return {}

    def _token_param(self, model: str) -> str:
        """Initial guess for the output-limit parameter name.

        Runtime learning (``param_learning``) corrects a wrong guess; this only
        saves the first failed request where a provider already knows better.
        """
        return "max_tokens"

    def _build_params(
        self,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float,
        max_tokens: int | None,
        tools: list[dict[str, Any]] | None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Assemble the request payload shared by chat and streaming calls."""
        params: dict[str, Any] = {
            "model": model,
            "messages": messages,
        }

        # Provider-level range only. A model that takes no temperature rejects
        # it once and is remembered (see _create / param_learning).
        params["temperature"] = clamp_temperature(temperature)

        if max_tokens:
            params[self._token_param(model)] = max_tokens

        if tools:
            params["tools"] = tools

        params.update(kwargs)
        if self._is_mistral_endpoint():
            # The caller's extra_body wins, so ``{"watermarking": False}`` switches it off.
            params["extra_body"] = {"watermarking": True, **(params.get("extra_body") or {})}
        return params

    def _is_mistral_endpoint(self) -> bool:
        """Whether requests go to Mistral's own API (any region)."""
        host = (urlsplit(self._effective_base_url).hostname or "").lower().rstrip(".")
        return host == MISTRAL_DOMAIN or host.endswith(f".{MISTRAL_DOMAIN}")

    def _create(self, params: dict[str, Any]) -> Any:
        """``chat.completions.create`` that learns unsupported parameters.

        A rejection naming ``temperature``, ``max_tokens`` or ``reasoning_effort`` as unsupported is retried
        with that parameter adjusted — at most once per parameter — and the fact
        is remembered for this endpoint and model (see ``param_learning``).

        For streaming, the first chunk is read inside the retry loop: gateways
        such as OpenRouter and LiteLLM answer HTTP 200 and report the rejection as
        an error event in the stream. Nothing has been yielded at that point, so
        a retry never duplicates output.
        """

        def send() -> Any:
            response = self.client.chat.completions.create(**params)
            return _prime_stream(response) if params.get("stream") else response

        return param_learning.call_with_learning(
            send,
            self._learning_scope(self._effective_base_url),
            params,
            provider=self.provider_name,
            logger=_logger,
        )

    def _limit_scope(self) -> str | None:
        return self._learning_scope(self._effective_base_url)

    def probe_output_limit(self, model: str | None = None) -> int | None:
        """Ask for the output limit with an oversized streaming request (see the base class).

        Streaming, so that a provider which accepts the request is cut off after
        the first chunk instead of generating up to ``PROBE_MAX_TOKENS``.
        """
        model = self.resolve_model(model)
        known = super().probe_output_limit(model)
        if known:
            return known
        params = self._build_params([{"role": "user", "content": "OK"}], model, 0.7, self.PROBE_MAX_TOKENS, None)
        params["stream"] = True
        opened: list[Any] = []

        def send() -> Any:
            response = self.client.chat.completions.create(**params)
            opened.append(response)
            return _prime_stream(response)

        try:
            param_learning.call_with_learning(
                send,
                self._limit_scope() or "",
                params,
                provider=self.provider_name,
                logger=_logger,
                cap=False,
            )
        except Exception as error:
            return self._probe_outcome(model, error)
        finally:
            for response in opened:
                close = getattr(response, "close", None)
                if close is not None:
                    close()
        _logger.info("%s: model %s accepted the probe's output limit; limit stays unknown", self.provider_name, model)
        return None

    def chat_completion(
        self,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        tools: "list[ToolDefinition] | list[dict[str, Any]] | None" = None,
        *,
        web_search: bool = False,
        **kwargs: Any,
    ) -> LLMResponse:
        """Send a chat completion request to the gateway."""
        model = self.resolve_model(model)
        # Accept ToolDefinition instances as the base class promises; the
        # request payload below needs plain OpenAI-format dicts.
        tools = normalize_tools(tools)

        try:
            params = self._build_params(messages, model, temperature, max_tokens, tools, **kwargs)

            response = self._create(params)

            # getattr: the SDK builds response models without validation, so a body
            # lacking `choices` yields an object without that attribute at all.
            if not getattr(response, "choices", None):
                # Local servers (LM Studio, Ollama) answer 200 with an `error`
                # body instead of choices, e.g. on context overflow.
                error = (getattr(response, "model_extra", None) or {}).get("error")
                if error:
                    message = error.get("message") if isinstance(error, dict) else None
                    if message is None:
                        message = str(error)
                    message = scrub_secrets(str(message))
                    body_dict = error if isinstance(error, dict) else {}
                    if _is_context_overflow(body_dict, message):
                        raise ContextLengthError(message, self.provider_name)
                    raise self._error_from_message(message)
                raise ProviderError(message="Response contained no choices", provider=self.provider_name)

            choice = response.choices[0]
            tool_calls = []

            if choice.message.tool_calls:
                tool_calls = [
                    {
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in choice.message.tool_calls
                ]

            # Note: reasoning models may also return a non-standard
            # `reasoning_content` field. It is preserved in raw_response below but
            # intentionally NOT merged into `content` (the answer != the thinking).
            return LLMResponse(
                content=choice.message.content or "",
                model=response.model,
                input_tokens=response.usage.prompt_tokens if response.usage else 0,
                output_tokens=response.usage.completion_tokens if response.usage else 0,
                finish_reason=choice.finish_reason,
                tool_calls=tool_calls,
                raw_response=response.model_dump() if hasattr(response, "model_dump") else None,
            )

        except ProviderError:
            raise
        except Exception as e:
            raise self._handle_error(e) from e

    def stream_completion(
        self,
        messages: list[dict[str, Any]],
        model: str | None = None,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        tools: "list[ToolDefinition] | list[dict[str, Any]] | None" = None,
        *,
        web_search: bool = False,
        **kwargs: Any,
    ) -> Iterator[StreamChunk]:
        """Stream a chat completion response from the gateway.

        Not a generator itself: a missing model raises ``ModelNotSpecifiedError``
        at the call, not on the first ``next()``.
        """
        model = self.resolve_model(model)
        # Accept ToolDefinition instances as the base class promises; the
        # request payload below needs plain OpenAI-format dicts.
        tools = normalize_tools(tools)
        return self._stream(messages, model, temperature, max_tokens, tools, **kwargs)

    def _stream(
        self,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float,
        max_tokens: int | None,
        tools: list[dict[str, Any]] | None,
        **kwargs: Any,
    ) -> Iterator[StreamChunk]:
        """The streaming generator behind ``stream_completion``."""
        try:
            params = self._build_params(messages, model, temperature, max_tokens, tools, **kwargs)
            params["stream"] = True
            if self.STREAM_INCLUDE_USAGE:
                params["stream_options"] = {"include_usage": True}

            stream = self._create(params)

            final_input_tokens = 0
            final_output_tokens = 0
            finish_reason: str | None = None
            tool_calls_acc = ToolCallAccumulator()

            # Content / tool deltas are streamed as they arrive (never marked
            # final). The authoritative final chunk is emitted AFTER the loop so
            # that trailing usage-only frames are always reflected — some gateways
            # send `finish_reason` and the usage totals in SEPARATE chunks, with
            # usage arriving last.
            for chunk in stream:
                if hasattr(chunk, "usage") and chunk.usage:
                    final_input_tokens = chunk.usage.prompt_tokens or 0
                    final_output_tokens = chunk.usage.completion_tokens or 0

                if not chunk.choices:
                    continue

                choice = chunk.choices[0]
                delta = choice.delta

                if choice.finish_reason is not None:
                    finish_reason = choice.finish_reason

                # Only the answer content is streamed as `content`; the optional
                # non-standard `reasoning_content` delta is not folded in.
                content = delta.content or ""

                tool_call_delta = None
                if delta.tool_calls:
                    for tc in delta.tool_calls:
                        tool_call_delta = {
                            "index": tc.index,
                            "id": tc.id,
                            "function": {
                                "name": tc.function.name if tc.function else None,
                                "arguments": tc.function.arguments if tc.function else None,
                            },
                        }
                    tool_calls_acc.add(delta.tool_calls)

                if content or tool_call_delta is not None:
                    yield StreamChunk(
                        content=content,
                        is_final=False,
                        finish_reason=None,
                        tool_call_delta=tool_call_delta,
                    )

            complete_tool_calls = tool_calls_acc.result()

            yield StreamChunk(
                content="",
                is_final=True,
                finish_reason=finish_reason,
                tool_calls=complete_tool_calls,
                input_tokens=final_input_tokens,
                output_tokens=final_output_tokens,
            )

        except ProviderError:
            raise
        except Exception as e:
            raise self._handle_error(e) from e

    def list_models(self) -> list[dict[str, Any]]:
        """
        List models advertised by the gateway.

        Returns all models from the OpenAI-compatible ``/v1/models`` endpoint
        without provider-specific name filtering. The endpoint reports no
        capabilities, so every ``METADATA_KEYS`` value is ``None`` (unknown) unless
        a rejection was learned.
        """
        try:
            models = self.client.models.list()

            result: list[dict[str, Any]] = []
            for model in models.data:
                result.append(
                    {
                        "id": model.id,
                        "name": model.id,
                        "created": getattr(model, "created", None),
                        "owned_by": getattr(model, "owned_by", None),
                        "provider": self.provider_name,
                        **param_learning.model_metadata(self._learning_scope(self._effective_base_url), model.id),
                    }
                )

            result.sort(key=lambda m: m["id"])
            return result

        except Exception as e:
            raise self._handle_error(e) from e

    def _error_from_message(self, message: str) -> ProviderError:
        """Typed error for a provider message that carries no HTTP status."""
        return ProviderError(message=message, provider=self.provider_name)

    def _handle_error(self, error: Exception) -> ProviderError:
        """Map an SDK exception to the ProviderError hierarchy by HTTP status.

        Substring matching is a fallback for errors without a status only; the
        bare word "token" is deliberately not a criterion ("max_tokens is not
        supported" is not a context-length problem).
        """
        if isinstance(error, ProviderError):
            return error
        import openai

        provider = self.provider_name
        raw_body = getattr(error, "body", None)
        body: dict[str, Any] = raw_body if isinstance(raw_body, dict) else {}
        message = _with_body_detail(scrub_secrets(str(error)), raw_body)

        if isinstance(error, openai.APIStatusError):
            status = error.status_code
            if status == 429:
                return RateLimitError(message, provider, status_code=429, retry_after=_retry_after(error.response))
            if status in (401, 403):
                return AuthenticationError(message, provider, status_code=status)
            if status in (503, 529):
                return OverloadedError(message, provider, status_code=status)
            if status == 400 and _is_context_overflow(body, message):
                return ContextLengthError(message, provider, status_code=400)
            return ProviderError(message, provider, status_code=status)

        if isinstance(error, openai.APIError):  # error event inside a stream: no status
            if _is_context_overflow(body, message):
                return ContextLengthError(message, provider)
            return self._error_from_message(message)

        lowered = message.lower()
        if "rate limit" in lowered:
            return RateLimitError(message, provider)
        if "context length" in lowered:
            return ContextLengthError(message, provider)
        return ProviderError(message, provider)

    def close(self) -> None:
        """Close the underlying HTTP client, if initialized."""
        if getattr(self, "_client", None) is not None:
            self._client.close()
            self._client = None

    def __del__(self) -> None:
        try:
            self.close()
        except (OSError, RuntimeError):
            pass  # interpreter shutdown

    def __enter__(self: _Self) -> _Self:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def _retry_after(response: Any) -> int | None:
    value = response.headers.get("retry-after") if response is not None else None
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def _with_body_detail(message: str, raw_body: Any) -> str:
    """Append the server's own error text when the SDK message does not carry it.

    Since openai 3.38.0 an APIStatusError formats itself from the server
    message alone: ``Error code: 500 - boom`` for ``{"error": {"message":
    "boom"}}``, but a bare ``Error code: 500`` when the gateway answers with a
    string (``{"error": "plain string failure"}``) or with a body that has no
    ``message``. The text then lives only in ``error.body``; without this the
    caller sees a status code and nothing else. Older SDKs printed the whole
    body, so the check below keeps their message unchanged.
    """
    detail: Any = None
    if isinstance(raw_body, str):
        detail = raw_body
    elif isinstance(raw_body, dict):
        detail = raw_body.get("message") or raw_body.get("detail")
    if not isinstance(detail, str) or not detail.strip():
        return message
    detail = scrub_secrets(detail.strip())
    return message if detail in message else f"{message} - {detail}"


def _is_context_overflow(body: dict[str, Any], message: str) -> bool:
    """OpenAI's code, or the phrasing gateways use when they relay without a code."""
    if body.get("code") == "context_length_exceeded":
        return True
    lowered = message.lower()
    return "context length" in lowered or "context_length" in lowered or "maximum context" in lowered
