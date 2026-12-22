# Changelog

All notable changes to eq-chatbot-core will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [4.5.0] - 2026-12-22

### Added

- Mistral's own API (`base_url` on `mistral.ai`): every chat request, streaming included, carries `watermarking: true`. `extra_body={"watermarking": False}` switches it off.

### Changed

- Anthropic and LangDock's `anthropic` backend no longer send `temperature`: on Claude models that still accept one it can cost the text watermark (EU AI Act Art. 50(2)). The argument is still accepted; `extra_body={"temperature": …}` forces a value. `list_models()` reports `supports_temperature: False` for Claude, `check_model()` lists `temperature` in `adjustments`.

## [4.4.0] - 2026-12-15

### Added

- `LLMResponse` and `StreamChunk` carry `cache_read_tokens` and `cache_creation_tokens`. The Anthropic provider fills them from `usage.cache_read_input_tokens` / `usage.cache_creation_input_tokens` (non-streaming and streaming); every other provider leaves them at 0. `input_tokens` stays what the provider reports, which with prompt caching is the uncached remainder only: the whole prompt is the sum of the three.
- Anthropic: when a system message carries `cache_control`, the last tool definition gets the same hint. The tool list then has its own cache breakpoint and is read from the cache even when the system prompt changed between requests. Requests without `cache_control` are sent exactly as before.

## [4.3.5] - 2026-12-08

### Fixed

- `extract_markdown()` now returns the answers typed into PDF form fields. They live in widget annotations, which markitdown/pdfminer never reads, so a filled-in questionnaire used to come back as its questions only. The values are read with PyMuPDF and appended as a `## Filled-in form fields` section: one `### <label>` per filled field, followed by its value, in page and reading order. The label is the paragraph right above the field (a section heading or intro in the same text block is cut off at a numbered question or a sentence end), a label tight to the left on the field's line wins, then the field tooltip, then the field name. A ticked checkbox or radio button reports the option text beside it. Empty, unticked, hidden (annotation flags Hidden/NoView) and password fields are skipped; equal names with different values are all kept; one unreadable widget no longer drops the whole form; an XFA form whose values live only in its XFA data raises a warning. Multi-line values come through whole and cannot open a Markdown heading of their own. Caps: `MAX_FORM_WIDGETS` (20000 inspected), `MAX_FORM_FIELDS` (1000 reported), `MAX_FORM_VALUE_CHARS` (20000), `MAX_FORM_TOTAL_CHARS` (500000); pages without widgets are not text-extracted.

## [4.3.4] - 2026-12-04

### Changed

- `utils/pdf.py` and `services/document_extractor.py` import PyMuPDF as `pymupdf` instead of the deprecated `fitz` alias, which emits a deprecation warning on every import. No behaviour or dependency change; the floor `pymupdf>=1.28.2` already provides the new name. mypy: `untyped_calls_exclude = ["pymupdf"]`, because the real module exposes partial annotations that `--strict` rejects, while the `fitz` alias was seen as `Any`.

## [4.3.3] - 2026-12-04

### Changed

- Pilot: the type checker `ty` (pinned to `ty==1.1.0`) runs next to mypy over `src/`. mypy `--strict` stays the hard CI gate; the new CI step `uv run ty check` is advisory and never fails the job. Configuration lives in `[tool.ty]` in `pyproject.toml`.
- Typing only, found by ty and clean under both checkers now: the three `list_models()` implementations that sort their result declare it as `list[dict[str, Any]]`; `param_learning.exploring()` returns `Generator[None]` instead of `Iterator[None]`; `capability_catalog.CAPABILITY_KEYS` is a tuple of the new literal type `CapabilityKey`, which removes a `type: ignore`.
- `PrivatemodeProvider` falls back to the local proxy address when a subclass sets `DEFAULT_BASE_URL` to `None`. Nothing changes for the provider itself.

## [4.3.2] - 2026-11-24

### Security

- The SSRF transports now connect to the address they checked. `build_pinned_transport()`, `build_pinned_transport_for_url()` and `build_validating_transport()` resolved the hostname, checked the answer and then let the HTTP library resolve it a second time for the connect; a DNS server answering with a public address first and an internal one a moment later (DNS rebinding with TTL 0) got past the check. The check now also runs inside the connection pool's network backend, and the socket is opened to the addresses that passed it. TLS still verifies the hostname. Affects every provider, the embedders, the MCP HTTP clients and the capability catalog; no API change. `tests/unit/test_connect_pinning.py` reproduces the attack with real sockets against a local server, for httpx2 and httpx.
- `build_pinned_transport_for_url()` applies the policy to every host, not only to the one in the URL it was built for. A request to another host was passed through unchecked before.
- `wrap_external_content()` can no longer be closed from inside: the fence is longer than the longest run of backticks in the content (a fixed three-backtick fence let a tool result end the data block and continue as instructions), and `source` is reduced to letters, digits and `: _ . -`, cut to 64 characters (it is usually a tool name, which a remote MCP server chooses, and it could forge the header line).
- `[image]` extra: `Pillow>=13.0.0,<14.0` (was `>=12.3.0,<13.0`). pip-audit lists 42 advisories against Pillow 12.3.0, all fixed only in 13.0.0, and the old ceiling kept the fix out. `fit_to()` decodes PNG, JPEG and WebP only; other formats raise Pillow's `UnidentifiedImageError`.

### Changed

- Dependency floors raised to the locked release: `openai>=3.58.0`, `anthropic>=1.17.0`, `httpx2>=2.16.2`, `pydantic>=2.14.4`, `click>=8.5.1`; extras `qdrant-client>=1.20.0`, `sentence-transformers>=6.3.0`, `puremagic>=2.3.0`, `markitdown>=0.1.9`, `websockets>=17.4`, `fastapi>=0.165.0`, `sse-starlette>=3.7.1`; dev `pytest>=9.2.0`, `pytest-asyncio>=1.5.0`, `ruff>=0.17.6`, `mypy>=2.4.1` (pre-commit hook moved with it), `pre-commit>=4.7.0`. Ceilings unchanged. The lock refresh also clears the advisories against certifi, soupsieve and opentelemetry-api. Unit suite (2105 tests) and the live tests for Anthropic, OpenAI, LangDock (all three backends), Mammouth, Melious and OpenAI Realtime pass on these versions.
- A transport from `utils/url_validation` raises `RuntimeError` at construction if the HTTP library's connection pool has no network backend to guard, instead of returning a transport that would not check the connect step.
- The docstring of the injection normaliser no longer claims that NFKD maps Cyrillic look-alikes to ASCII; it does not, and `docs/security.md` now says that the injection helpers are heuristics.

### Removed

- `.planning/` and `tests/reports/latest.md` are no longer versioned (both carried local paths; this repository is mirrored to GitHub). pytest still writes the report locally.

## [4.3.1] - 2026-11-17

### Fixed

- The provider's own error text is no longer lost. Since `openai` 3.38.0 the SDK formats an `APIStatusError` from `error.message` alone, so a gateway that answers with a plain string (`{"error": "…"}`) or with `detail` instead of `message` left only `Error code: 500`. The OpenAI-compatible providers now append the body text when the SDK message lacks it and leave the message alone when it is already there.

## [4.3.0] - 2026-10-12

### Added

- Built-in web search: `web_search=True` on `chat_completion` / `stream_completion`. Anthropic and LangDock's `anthropic` backend add Anthropic's server-side search tool (`anthropic_shared.WEB_SEARCH_TOOL`, `web_search_20250305`, at most 5 searches per request); the provider runs and bills the search. Every other provider ignores the flag. `supports_native_web_search()` says which provider has one. Verified live 12.10.2026 with claude-haiku-5-5, directly and through LangDock.
- `check_model(..., web_search=True)` and `ModelCheck.web_search`: where the provider has a built-in search, one more request with it switched on (the model is not asked to search). `"refused"` usually means the account has web search switched off.
- `LangDockProvider.agent_info()`: the agent's name, model and switches (web search, image generation, extended thinking, canvas, knowledge, number of actions) from LangDock's Agent Get API; instructions, description and owner are left out.

### Fixed

- LangDock agent answers no longer contain source markers such as `【toolu_vrtx_…-0】`, also when a marker is split across deltas, and text written after a tool step starts a new paragraph instead of running into the previous sentence ("…belegt sind.Impressum und …").

## [4.2.1] - 2026-10-12

### Fixed

- LangDock's `anthropic` backend now converts a tool call history to the Messages API format, as `AnthropicProvider` always did: an assistant message with `tool_calls` becomes `tool_use` blocks, a `tool` message becomes a user message with a `tool_result` block. Before, the history was passed through unchanged, so every request after the model's first tool call was refused with HTTP 400 (`messages[n].content`: expected string or array, received null). A chat with a Claude model through LangDock failed as soon as the model used a tool. The conversion moved to `anthropic_shared.convert_messages`; `AnthropicProvider._convert_messages` keeps its name and delegates. Verified live 12.10.2026 against LangDock with claude-haiku-5-5.

## [4.2.0] - 2026-10-12

### Added

- `BaseLLMProvider.check_model(model, *, temperature, max_tokens, tools, vision, probe_limit, **kwargs)` finds out what a model accepts before a chat needs it, with a few small streamed requests shaped like a chat turn (system and user message, the caller's temperature and extra arguments, an output limit of at most `CHECK_MAX_TOKENS` = 256): plain text, then with one function tool, then with a 32x32 PNG, then `probe_output_limit`. Returns a `ModelCheck` (per step `ok` / `refused` / `error` / `skipped`, the adjustments the model needs, the limits the provider named, and the provider's message per failed step, secrets scrubbed). Adjustments learned earlier are forgotten first, so a re-check notices a model the provider has changed. Never raises for a provider's answer. A connection test without tools passed while every chat turn with tools failed (12.10.2026); this check sends what the chat sends.
- Exploring unrecognised rejections (`param_learning.exploring()`, active only inside `check_model`): a rejection no rule recognises is answered by a bounded search — the unchanged request once more (a gateway may have hit a bad upstream; nothing is learned when it then passes), then each candidate adjustment alone. Candidates the error text names come first; without a name only harmless ones are tried (drop `temperature`, drop `stream_options`, `reasoning_effort="none"` with tools). Renaming `max_tokens` or dropping a configured `reasoning_effort` needs the name. Authentication, rate-limit, overload, server and network errors stop the search at once. Never active for a conversation or for the output-limit probe. Verified live 12.10.2026: with the 4.1.1 rule removed, the check found `reasoning_with_tools` for gpt-6-luna on its own.
- `learned_adjustments(model)` / `seed_adjustments(model, names)` on every provider, and `param_learning.learned_adjustments` / `seed_adjustments` / `forget_adjustments`: persist what was learned and restore it after a restart, so the first request is right.
- `param_learning.is_rejection(error)`: whether an error is the provider refusing the request as sent (HTTP 400/422 or a stream error event), following a `ProviderError` to the SDK error it was raised from. Overload, rate-limit, context-length and server errors relayed in the body are not rejections.
- Learnable `stream_usage`: drops `stream_options` for servers that refuse to report token usage in a stream.

### Fixed

- A model that reasons by default and refuses function tools while it does now works with tools. OpenAI answered every `/chat/completions` request with tools for such a model with HTTP 400 ("Function tools with reasoning_effort are not supported ... set reasoning_effort to 'none'") — even when no `reasoning_effort` was sent, so a chat that always sends tools failed on every turn while a connection test without tools succeeded. The rejection is now recognised (learnable `reasoning_with_tools`): the request is resent once with `reasoning_effort="none"`, and once that succeeded it is remembered for the endpoint and model. It applies to requests with tools only; without tools the model keeps reasoning. Verified live 12.10.2026. (Prepared as 4.1.1, never released; shipped with 4.2.0.)

### Changed

- While a model is checked, a stream is read on to the first chunk that carries an answer before it leaves the retry loop, so a refusal after an empty opening chunk can be explored too.

## [4.1.0] - 2026-10-12

### Added

- `BaseLLMProvider.probe_output_limit(model)` asks the provider for a model's output limit without generating text: one streaming request with an output limit far above any real one (`PROBE_MAX_TOKENS`, 10,000,000). The provider rejects it and names the limit ("This model supports at most 16384 completion tokens", "max_tokens: N > 128000, which is the maximum allowed number of output tokens"), which costs nothing. Returns `None` when the provider accepts the request (the stream is closed after the first chunk) or rejects it without a number (Melious); raises `ProviderError` on authentication, rate-limit and network errors. Implemented for every OpenAI-wire provider, Anthropic, and LangDock's `openai` backend; other backends return what was learned. Verified live 12.10.2026: OpenAI gpt-4o 16384, gpt-4.1-mini 32768, gpt-6-luna 128000; Anthropic claude-haiku-5-5 128000.
- `BaseLLMProvider.learned_limits(model)` returns the limits a rejection or probe stated for this endpoint and API key (`max_output_tokens`, `context_length`). The memory is process-wide and never persisted — callers that want to keep the values store them.
- `param_learning.stated_limits()`, `allowed_output()`, `cap_output()`, `remember_limits()`, `learned_limits()` and `LIMIT_KEYS`.

### Changed

- A request rejected because its output limit is too large is resent once, capped to the limit the rejection states, and the limit is remembered: later requests to that model are capped before they are sent. A context rejection that names the request's input tokens (vLLM, older OpenAI wording) is resent with the room the context leaves; that room is not remembered as the model's output limit. A context rejection about the input itself still raises `ContextLengthError`, and the stated context length is remembered.
- `list_models()` fills `max_output_tokens` / `context_length` from learned limits where the endpoint reports none; a reported value is kept.
- `param_learning.call_with_learning()` takes `cap` (default `True`); `cap=False` is for the probe, whose oversized request must reach the provider.

## [4.0.3] - 2026-10-09

### Changed

- Dependency floors raised to the current release, per the project policy that floors track the locked version: `openai>=3.26.1` (3.26.1 only fixes custom voice creation parameters), `anthropic>=1.12.1` (1.12.0 adds model lifecycle fields, a `line` field and new capabilities to `/v1/models` — additive; no request parameter removed), `pydantic>=2.14.0`, `fastapi>=0.143.0` (`[server]`). Ceilings unchanged. No code change; unit suite, mypy `--strict`, ruff and pip-audit green against the new versions.

## [4.0.2] - 2026-10-08

### Fixed

- Parameter learning remembers a rejection only after the adjusted request succeeded. Before, it was marked on the first rejection: when the retry then failed for an unrelated reason (401, 5xx, timeout) or the adjustment was itself refused, the parameter stayed switched off for that endpoint and model for the life of the process.
- A rejection sent as an error event at the start of a stream is now retried and learned. OpenRouter and LiteLLM answer HTTP 200 and report the rejection inside the stream; the SDK raises without a status, so the 400 check never matched and every streamed call failed. The first chunk is now read inside the retry loop (`openai_compatible._prime_stream`); nothing has been yielded at that point, so output is never duplicated.
- Recognised rejection shapes widened: HTTP 422 (some gateways), OpenRouter's wrapped upstream body under `metadata.raw`, and Azure's "Unrecognized request argument supplied: <param>", which names the parameter unquoted and with `param: null`. Without the last one, LangDock's `openai` backend failed hard on every non-reasoning model once `reasoning_effort` was set.
- `list_models()` of IONOS, Melious, LiteLLM, Privatemode, Local and Mammouth now carries every `METADATA_KEYS` key (value `None` when unknown), as the 4.0 contract promised; before, most keys were missing. Local and the shared base class now also report a learned temperature rejection.
- The Anthropic model list (Anthropic and LangDock's `anthropic` backend) follows pagination instead of returning only the first 100 models.
- `stream_completion()` of the OpenAI-wire providers raises `ModelNotSpecifiedError` at the call, not on the first `next()`.

### Changed

- The learning memory is keyed per endpoint **and API key** (`param_learning.scope()`; a 16-hex-digit SHA-256 fingerprint, never the key itself). A shared gateway can route one model name to different backends per virtual key; one key's rejection no longer applies to all others. Providers pass the scope via `BaseLLMProvider._learning_scope()`.
- `param_learning.learn_from_rejection()` no longer marks the parameter itself; `call_with_learning()` does, after `send()` returned.

## [4.0.1] - 2026-10-07

### Fixed

- The source distribution ships only `src/`, README, LICENSE, CHANGELOG, RELEASE_NOTES and `pyproject.toml`. Hatch ignores `MANIFEST.in`, so the 4.0.0 sdist packed the whole working tree (local tool settings, planning notes, test reports, uncommitted files). The wheel was not affected; 4.0.0 is yanked on PyPI.

## [4.0.0] - 2026-10-07

### Removed (breaking)

- Built-in default models: `DEFAULT_MODEL` on every provider and the module-level `DEFAULT_MODEL` aliases (`ionos_provider`, `melious_provider`, `litellm_provider`, `privatemode_provider`), `OpenAIProvider.DEFAULT_IMAGE_MODEL`, `OpenRouterProvider.DEFAULT_IMAGE_MODEL`, `litellm_provider.DEFAULT_TTS_MODEL`, `DEFAULT_TTS_VOICE`, `DEFAULT_STT_MODEL`, the per-backend defaults of `LangDockProvider`, the default of `LangDockAgentManager.create_agent(model=...)`, the default models of `OpenAIRealtimeConfig` and `GeminiLiveConfig`.
- Name lists: `MODEL_TEMPERATURE_CONSTRAINTS`, `DEFAULT_TEMP_CONSTRAINTS`, `get_temperature_constraints()` (`providers/temperature_constraints.py`; `strip_provider_prefix()` stays), `OpenAIProvider.NEW_API_MODELS`, `CHAT_MODEL_PREFIXES`, `MODEL_CONTEXT_LENGTHS`, `LangDockProvider.REASONING_MODELS`, `MODEL_CONTEXT_LENGTHS`, `MammouthProvider.REASONING_MODEL_PREFIXES`, `OpenRouterProvider.REASONING_MODEL_PREFIXES`, `OpenAIEmbedder.MODELS`, `ContextWindowManager.MODEL_LIMITS`, the encoding map in `estimate_tokens()`.
- The bundled capability snapshot (`data/capability_catalog.json`, `data/capability_overrides.json`) and `CapabilityCatalog.from_snapshot()`.

### Changed (stage 2: no model IDs in source)

- `ModelNotSpecifiedError(ProviderError)` is raised when neither the call nor the provider instance names a model (chat, stream, image, TTS, STT, embedders). Every provider constructor takes `model=`; OpenAI and OpenRouter take `image_model=`; LiteLLM takes `tts_model=`, `tts_voice=`, `stt_model=`. New `resolve_model()` on every provider. LangDock's `agent` backend needs no model.
- `clamp_temperature(temperature, *, maximum=2.0)` and `apply_anthropic_temperature(params, temperature)` lost their model argument and apply provider-level ranges only; `apply_anthropic_temperature` now returns `None` (was `bool`).
- Parameter learning also covers `reasoning_effort` and, for `temperature`, Anthropic and LangDock's anthropic backend (Anthropic's "deprecated" wording and error envelope are recognised).
- `OpenAIProvider` always sends `max_completion_tokens`; every other OpenAI-wire provider sends `max_tokens` and learns otherwise. `reasoning_effort` is sent whenever set.
- `OpenAIProvider.generate_image()` no longer sets `response_format` by model name: models that answer with a URL need `response_format="b64_json"` from the caller; without base64 data a `ProviderError` says so.
- `list_models()` returns every model the provider lists; values the provider does not report are `None`. Listing failures raise `ProviderError` instead of returning `[]`.
- Embedders: `dimensions` may be passed, else it is read from the first response; a mismatch raises `ValueError`. `HybridRetriever.ensure_collection()` raises when the size is unknown.
- `estimate_tokens(text, model=None)` always uses `cl100k_base`; the `model` argument is ignored and defaults to `None`.
- `ContextWindowManager(..., context_length=None)`: without it 128000 is assumed and a WARNING is logged; zero or negative values raise.
- `CapabilityCatalog.from_remote()` returns an empty catalog (WARNING logged) when the fetch fails.
- CLI: model from `--model`, else the config file, else a message and exit code 1. `image` and `listing-assets` read the new config key `image_model` instead of the chat `model`. Server mode: the request's `model` (or `provider_extra`), else HTTP 400 (streams too, before the stream starts).
- `tests/unit/test_no_model_ids_in_source.py` fails on any model ID under `src/`.

### Upgrading from 3.x

- Pass `model=` per call or to the provider constructor; without it calls raise `ModelNotSpecifiedError`. Same for `generate_image` (`image_model=`), `text_to_speech` (`tts_model=`, `tts_voice=`), `transcribe` (`stt_model=`) and the embedders.
- `list_models()` returns all provider models; `None` means unknown. Treat `supports_temperature is None` as "allowed — the library adapts".
- Removed constants and functions: see "Removed" above.
- Embedders: pass `dimensions` when creating a vector collection before the first embed call.
- The bundled capability snapshot is gone; offline the catalog is empty.
- `ContextWindowManager`: pass `context_length=` (for example from `list_models()`), else 128000 is assumed.
- Realtime: pass `model=` to `OpenAIRealtimeConfig` / `GeminiLiveConfig`.
- Image generation with a URL-returning model: pass `response_format="b64_json"`.

### Changed (stage 1: shared base class)

- Mammouth, Local, OpenAI, OpenRouter and LangDock's `openai` backend now run on the shared `OpenAICompatibleProvider` base class (new module `providers/param_learning.py`; hooks `_build_params`, `_token_param`, `_default_headers`, `_client_kwargs`, `list_models`, `_error_from_message`; class switches `_validate_default_url`, `STREAM_INCLUDE_USAGE`). Provider modules shrank: mammouth 467 -> 110 lines, local 520 -> 164, openai 496 -> 243, openrouter 597 -> 262, langdock 2188 -> 2073.
- `temperature` / `max_tokens` rejections are retried once per parameter (temperature dropped; `max_tokens` becomes `max_completion_tokens`) and learned per endpoint and model for the whole process. OpenRouter's `list_models()` pre-seeds only "temperature unsupported" and never re-enables a parameter.
- Errors are mapped by HTTP status: 429 `RateLimitError` (with `retry_after`), 401/403 `AuthenticationError` (403 is new), 503/529 `OverloadedError`, 400 with code `context_length_exceeded` or a context-length phrase `ContextLengthError`. The bare word "token" no longer means context length (Local keeps its own body-error rule).

### Behaviour notes

- Mammouth, OpenRouter and Local now use the OpenAI SDK, with different error message wording. For Mammouth and OpenRouter the SDK retries on 429/5xx and also on timeouts and connection errors, so a timed-out request is re-sent up to `max_retries` times. Local does not retry (as before): `max_retries` is kept as an attribute but a timed-out local generation is never re-sent.
- Mammouth and OpenRouter now request `stream_options.include_usage`, so streamed responses report token counts.
- `LocalLLMProvider` now clamps temperature to the provider-level range 0–2 (previously sent unchecked).
- Clients are closed on garbage collection again.
- For LangDock the status-based error mapping applies to the `openai` backend only; the anthropic, google and agent backends keep their previous mapping.
- `client` returns an `openai.OpenAI` for Mammouth, OpenRouter and Local.
- `OpenAIProvider().base_url` is the effective URL instead of `None`.
- Local's private `_handle_error` lost its `response=` parameter.
- A 200 response that carries an `error` body raises a typed `ProviderError`.

### Tests

- Wire tests run against a real local server (`tests/wire_server.py`). More than 130 obsolete mocked tests are marked xfail as deletion candidates, pending approval; none were deleted.

### Known

- OpenRouter live tests are unverified: the configured key returns 401 on chat.
- Local live tests are unverified: no LM Studio / Ollama was running.
- LangDock's former `openai` default model is no longer offered; resolved by stage 2 (no default models).
- OpenAI rejects function tools on `gpt-5.6-*` with HTTP 400 unless `reasoning_effort="none"` (API restriction, independent of this change).

## [3.3.0] - 2026-09-08

### Added

- **MCP client for the Streamable HTTP transport** (`mcp/streamable_http.py`,
  `StreamableHTTPMCPClient`, factory `get_mcp_client(transport="http", ...)`). Until now the
  library only spoke the HTTP+SSE transport of the 2024-11-05 spec (`GET /sse` plus a
  server-announced POST URL). Current server SDKs - .NET, TypeScript, Python - offer Streamable
  HTTP (spec 2025-03-26 and later) for remote operation: one POST endpoint such as
  `http://host:5100/mcp`, answered with JSON or with an SSE stream. Against such a server the
  old client ran into a connect timeout before it ever sent `initialize`. The new client reads
  both answer shapes, carries a server-assigned `Mcp-Session-Id`, re-initialises once when the
  server reports the session as gone (HTTP 404), and sends `MCP-Protocol-Version` after the
  negotiation; stateless servers need none of that. `list_tools()` follows `nextCursor`
  pagination; a tool reporting `isError: true` comes back as `success=False` with its text.
  Same public surface as the SSE client, so callers switch without code changes. Verified
  live against the official Python SDK 1.x in both modes (stateful with SSE answers, stateless
  with JSON answers). `sse` and `stdio` are unchanged; the docs had promised
  `transport="http"` all along, which the factory never accepted.
- **LAN mode for both HTTP transports** - `allow_private_ranges=True` on `get_mcp_client()`,
  `MCPClient` and `StreamableHTTPMCPClient`. The SSRF check of the server URL always ran in
  strict mode for MCP servers: private addresses, loopback and unresolvable hostnames were
  rejected, so an MCP server on the company intranet was unreachable by construction even
  though `validate_url()` has had a LAN mode for local LLM servers for a long time. In LAN
  mode private and loopback targets become reachable and a hostname only the on-prem resolver
  knows is accepted without an IP pin; link-local (cloud-metadata endpoint), reserved and
  multicast addresses stay blocked. The SSE client applies the same mode to the POST URL it
  receives in the `endpoint` event. Strict remains the default.

Tests: 1913 unit tests (52 new in `tests/unit/test_mcp_streamable_http.py`), mypy --strict clean.

## [3.2.1] - 2026-08-24

### Fixed

- **`.xlsx` conversion failed with an error about pandas.** The `[docs]` extra pulls
  `markitdown[xlsx]`, which asks for a bare `openpyxl` and a bare `pandas` - no version on
  either. The floor `openpyxl>=3.1.5` exists only inside pandas' own `excel` extra, and
  markitdown does not request that extra, so nothing in the chain ever states it. A resolver
  is therefore free to leave an older `openpyxl` in place, and Odoo pins exactly 3.1.2, so the
  combination is not hypothetical - it is the normal case inside an Odoo install. Every
  spreadsheet ended in:

      XlsxConverter threw ImportError with message: Pandas requires version '3.1.5' or
      newer of 'openpyxl' (version '3.1.2' currently installed).

  Downstream that surfaces as "no text could be extracted", which names neither the library
  nor the version. The `[docs]` extra now declares `openpyxl>=3.1.5,<4.0.0` itself.

  Only `.xlsx` was affected - `.docx` goes through mammoth, `.pptx` through python-pptx and
  `.pdf` through pymupdf, none of which route via pandas. Verified against all ten supported
  extensions after the change.

## [3.2.0] - 2026-08-23

### Breaking

- **`anthropic` floor raised to >= 1.0.0; `httpx` is no longer a core dependency.**
  The Anthropic SDK moved to `httpx2` in 1.0.0 and now rejects an `httpx` client outright
  (`TypeError: Expected an instance of httpx2.Client`). Since `pyproject.toml` allowed
  `<2.0.0`, a `pip install -U` would have silently broken the Anthropic provider. Both SDK
  clients run on `httpx2` now, and the separate `httpx>=0.27,<1` dependency is gone — it
  existed solely because of that one incompatibility.

  The same SDK release **removed** `temperature`, `top_p` and `top_k` from `messages.create()`
  and `messages.stream()`; passing one is a `TypeError`, not a warning. The SDK notes call this
  "some minor breaking changes" — in practice every temperature-setting call failed. The new
  helper `providers.temperature_constraints.apply_anthropic_temperature()` clamps the value and
  routes it into `extra_body`. **Never write `params["temperature"]` for an Anthropic call again.**

### Fixed

- **GPT-5 temperature support is not uniform — every call to `gpt-5`, `gpt-5.5` and the whole
  current `gpt-5.6` tier failed with HTTP 400.** The constraint table carried a single permissive
  `gpt-5` prefix declaring the entire family temperature-capable. Measured live on 23.08.2026:
  `gpt-5` and `gpt-5-mini` refuse ("Only the default (1) value is supported"), `gpt-5.1`/`5.2`/`5.4`
  accept, `gpt-5.5` and `gpt-5.6` refuse again. The generic prefix now says **no** and the
  accepting generations are listed individually, so an untested future generation inherits "no
  temperature" — omitting it never breaks, sending it does.

- **`get_temperature_constraints()` fell through to the permissive default for a prefixed model.**
  `openai/gpt-5.6-luna` matched no entry, got 0.0-2.0, and was therefore sent a parameter the model
  rejects. The function now strips the provider prefix itself instead of trusting every caller to.

- **LangDock agents really stream now.** `_agent_stream_completion` sent `"stream": false` and
  yielded the finished answer as a single chunk — no streaming, and LangDock aborts non-streaming
  requests after 100 seconds with HTTP 524, which an agent with tools or knowledge search reaches
  easily. Both agent paths now go through `_agent_request_events()` and the AI SDK 5 data-stream
  protocol; the synchronous path streams internally and assembles the answer itself. The parser
  splits on the `data: ` marker rather than on line boundaries (LangDock glues events together) and
  skips unparseable blocks instead of letting one kill a running answer.

- **The LangDock Google backend was entirely broken.** `list_models()` served a hand-maintained
  catalogue (`gemini-2.5-flash`, `gemini-2.5-pro`) the gateway had retired — including the backend
  default model, so every call without an explicit model ended in 400. The list now comes live from
  the same endpoint the error came from. On top of that the streaming path silently yielded
  **nothing**: the parser looks for SSE lines, but without `?alt=sse` LangDock answers with a JSON
  array — no match, no chunks, no error. The parameter is now set.

- **Google and Codestral errors swallowed their own cause.** Both logged the response body and then
  called `raise_for_status()`, so the caller saw only "Client error '400 Bad Request'" while the
  actual reason — a retired model, a missing entitlement — sat in a log line. The shared
  `_raise_http_error()` now appends the body without losing the typed mapping (401 stays
  `AuthenticationError`, 429 `RateLimitError`).

- **The Agent API's HTTP 400 is translated.** It covers three entirely different cases: agent
  unknown, agent not shared with the API key, or no model resolvable at all. The last happens when
  the agent's model is set to "Auto" in LangDock — the auto-router works only in the chat UI, and a
  top-level `model` demonstrably does not override it. The message now names the remedy in plain
  words.

### Changed

- **Every default model raised to the current generation.** Four were unusable or outdated:
  `anthropic` pointed at `claude-sonnet-4-20250514` and `melious` at `minimax-428b-m3` — both
  withdrawn — while `openai`, `mammouth` and `openrouter` still named `gpt-4o`. Now:
  `gpt-5.6-luna`, `claude-sonnet-5`, `openai/gpt-5.6-luna`, `nemotron-3-nano-30b-a3b`. Three of
  LangDock's four backend defaults were dead (`gpt-4o`, `claude-sonnet-4-20250514`,
  `gemini-2.5-flash`).

  A default model is the one unavoidable constant — everything else is resolved live. The new live
  guards `TestProviderDefaultsAreLive` and `TestLangDockDefaultsAreLive` fail the moment a provider
  stops serving one, and additionally check that it actually answers: being listed is not enough.

- **Dependency floors raised to the current release** (21 entries), among them
  `sentence-transformers` 3 -> 6, `websockets` 13 -> 17.0.1, `pytest-asyncio` 0.24 -> 1.4,
  `pytest` 8 -> 9.1.1, `mypy` 1.15 -> 2.3.1, `pytest-cov` 6 -> 7.1, `qdrant-client` 1.12 -> 1.19,
  `fastapi` 0.115 -> 0.141, `uvicorn` 0.32 -> 0.52. An old floor is an open vulnerability waiting
  for a fresh install. The suite runs green on all new majors without a code change.

- **Live coverage now spans all LangDock backends.** Only `openai` and `anthropic` were tested;
  the Google backend speaks an entirely different protocol and was never touched live — which is
  precisely why its defect went unnoticed. The Codestral path has no coverage any more: Mistral is
  not of interest via LangDock.

**Test suite:** 1858 unit tests, 51 live tests (0 failures), mypy `--strict` clean.

## [3.1.1] - 2026-08-20

### Fixed

- **An HTTP error during an OpenRouter stream no longer hides the real cause.**
  `OpenRouterProvider._handle_http_error` called `error.response.json()` on a response
  whose body had not been read yet. On a streamed request that raises
  `httpx2.ResponseNotRead`, which is not a `ValueError` and so escaped the
  `except (ValueError, KeyError)` clause: the caller received "Attempted to access
  streaming response content, without having called `read()`" instead of "OpenRouter
  returned 504". The handler now pulls the body in first — the same guard the Mammouth
  provider already had — and also catches the two httpx2 stream errors. Found by a live
  504 from OpenRouter on 20.08.2026; covered by `tests/unit/test_openrouter_error_handling.py`
  (no network), which fails on three of four cases without the fix.

## [3.1.0] - 2026-08-19

### Changed

- **Test credentials moved out of the repository.** `tests/.env.test` is gone.
  `conftest.py` now mirrors `[providers.<name>].api_key` / `.base_url` from
  `~/.config/eq-chatbot/config.toml` — the file the CLI and library already read
  — into `<NAME>_API_KEY` / `<NAME>_BASE_URL` at import time. A real environment
  variable still wins, so CI can inject secrets without any file.

  The old file lived *inside* this repository. It held seven production keys and
  was protected by a single `.gitignore` line; one `git add -f`, one directory
  move or one backup tool reaching into `tests/` would have exposed them. It
  also meant maintaining the same keys twice, since the CLI never read it.

  Two names predate the mapping convention and are special-cased:
  `[providers.lm_studio].base_url` -> `LM_STUDIO_URL`,
  `[providers.ollama].base_url` -> `OLLAMA_URL`.

  Behaviour switches (`SKIP_LIVE_TESTS`, `SKIP_LOCAL_TESTS`, now defaulting to
  `false` in code) and model overrides (`<PROVIDER>_TEST_MODEL`) are not secrets
  and stay plain environment variables with defaults in
  `tests/model_registry.py`. The five overrides the retired file carried are
  recorded there as a comment rather than applied: they date from 2026-06-21 and
  contradict the rationale written next to the current primaries — the
  OpenRouter one (`deepseek/deepseek-v4-flash`) is the very model that entry
  warns against.

### Fixed

- **Realtime clients could never send on websockets >= 14.**
  `BaseRealtimeWebsocketClient.is_connected` read
  `not getattr(ws, "closed", True)`. websockets 14 removed the boolean `closed`
  attribute in favour of a `state` enum, so from that version on the missing
  attribute fell through to the `True` default and the property was permanently
  `False` — every `send_json()` raised "Cannot send: WebSocket is not connected"
  against a healthy socket, and session initialisation aborted immediately.
  The whole realtime layer (OpenAI, Gemini Live, ElevenLabs) was unusable with
  any currently installable websockets version; the dependency pin allows
  `>=13.0,<18.0`, and 16.0 resolves by default.

  The defensive default is what hid it: instead of an `AttributeError` naming
  the real cause, callers saw a plausible-looking connection error. `is_connected`
  now resolves the OPEN sentinel once at import (mirroring the existing
  `_CONNECT_HEADERS_KWARG` detection) and supports both APIs. Regression test:
  `tests/unit/test_websocket_is_connected.py`, using stand-ins for both socket
  shapes so it needs no network and holds on either version.

- **Live tests failed instead of skipping when a gateway was unusable.**
  `litellm_resolved_model` and `ionos_resolved_model` checked only whether a key
  was configured, so an unreachable or unauthorised endpoint produced four hard
  failures per provider. A permanently red suite is a suite nobody reads — the
  same blindness that let `MockLLMResponse` lack `total_tokens` for months. Both
  now probe with `list_models()` and skip on failure, matching
  `privatemode_resolved_model`.

- **Melious test model was stale.** `tests/model_registry.py` named
  `minimax-428b-m3` as the primary, which the gateway no longer offers — every
  run silently fell back to `gpt-oss-120b` and printed an ACTION warning.
  Replaced with `nemotron-3-nano-30b-a3b`, verified against the live 73-model
  catalog along with both fallbacks. Its `cost_hint` records that the API
  publishes no pricing, rather than carrying an invented figure.

### Added

- **`tests/unit/test_list_models_schema.py`** — pins which keys each provider's
  `list_models()` reports, and in particular which it does *not*.

  This closes a real gap. `OpenAICompatibleProvider.list_models()` returns only
  `id`, `name`, `created`, `owned_by` and `provider`; the four providers built
  on it (LiteLLM, IONOS, Melious, Privatemode) therefore report nothing about
  tool support. A consumer that reads the missing key as "supported" sends tool
  schemas to a model that cannot use them, and the provider rejects the whole
  request — which is exactly what happened downstream in the Odoo integration
  (fixed in eq_chatbot 19.0.1.21.0 with a runtime probe). The live suites had
  working keys for seven providers and still missed it, because no test asserted
  anything about this field.

  The tests need no credentials, run in CI, and make the current gaps explicit:
  widening one requires updating this file, and closing one becomes visible.

## [3.0.0] - 2026-08-19

### Breaking

- **Cost calculation removed with no replacement.** `services/cost_service.py`
  (`PRICING`, `DEFAULT_PRICING`, `calculate_cost()`, `get_model_pricing()`,
  `estimate_monthly_cost()`), `services/pricing_catalog.py` (`PricingCatalog`),
  the `utils/pricing.py` compatibility shim, the bundled
  `data/model_prices.json` snapshot and `scripts/update_pricing_snapshot.py`
  are gone. The re-exports `eq_chatbot_core.services.PRICING` /
  `.calculate_cost` and their lazy `eq_chatbot_core.utils` counterparts are gone
  with them, so the PEP 562 `__getattr__` shim in `utils/__init__.py` is no
  longer needed.

  The feature never worked reliably: some providers report prices in
  `list_models()`, others report nothing, and the rates in the bundled tables
  went stale between releases — so the numbers were a mix of accurate, missing
  and silently wrong. Providers bill for their own APIs and every one of them
  shows actual spend in its own dashboard, which is authoritative where this
  library could only estimate.

  Migration: read the provider's own billing page. Consumers that guarded the
  import (`try: from eq_chatbot_core.services.pricing_catalog import
  PricingCatalog / except ImportError:`) degrade silently and need no change.

- **Per-model cost fields removed from `list_models()`.** `openrouter_provider`
  no longer emits `input_cost_per_token`, `output_cost_per_token`,
  `image_cost_per_token`, `input_cost_per_1k`, `output_cost_per_1k`;
  `mammouth_provider` no longer emits `input_cost_per_million`,
  `output_cost_per_million`, `input_cost_per_1k`, `output_cost_per_1k`.
  Capabilities, limits and temperature constraints are unchanged.

- **`CapabilityCatalog` no longer carries pricing.** `ModelCapabilities` drops
  `input_per_1k` / `output_per_1k`, the catalog drops the `currency` attribute,
  and the bundled `data/capability_catalog.json` no longer contains `pricing`
  blocks. Capability flags and context/output limits are unchanged.

- **Azure and Vertex AI providers removed.** `get_provider("azure")` and
  `get_provider("vertex")` now raise `ValueError: Unknown provider`. Gone with
  them: `AzureProvider`, `VertexProvider`, the `[azure]` and `[vertex]` extras,
  the `google-genai` dependency, `AZURE_API_KEY` / `AZURE_ENDPOINT` /
  `VERTEX_PROJECT` handling in the CLI and test harness, and the `[providers.azure]`
  / `[providers.vertex]` blocks in the config template.

  Neither is in day-to-day use at Equitania, and both were the only two providers
  carrying a *static* model catalog (37 and 8 hand-maintained entries) that went
  stale between releases while every other provider queries `/v1/models` live.
  Google and Microsoft models stay reachable through `langdock` and `openrouter`,
  which resolve them live; the capability catalog keeps its Gemini and GPT entries
  and only drops the `azure`/`vertex` provider tags and the `azure/…` / `vertex/…`
  aliases. If a customer needs a direct Azure or Vertex connection later, the
  providers can be reintroduced against the current APIs — Azure now has a live
  `GET /openai/v1/models` endpoint that did not exist in usable form when the
  static catalog was written.

  Unaffected: the **Gemini Live realtime provider** (`gemini_live`, including its
  `mode="vertex"` endpoint variant). It speaks WebSocket directly and never used
  `google-genai`.

- **`qdrant-client` moved out of the core dependencies into a new `[rag]` extra.**
  It pulled in grpcio (~37 MB) and protobuf for every install, including ones that
  only ever construct a chat provider. Nothing imports it at module level — the
  retriever takes an already-constructed client and imports `qdrant_client.models`
  inside the two methods that need it — so the move costs nothing but an install
  flag. `HybridRetriever` now raises a pointed `ImportError` naming
  `pip install 'eq-chatbot-core[rag]'`. Install `[rag]` to keep the previous
  behaviour.

- **`NovaSonicStub` removed.** The `nova_sonic` realtime provider was a
  placeholder whose every method raised `NotImplementedError: "available in
  v1.9.0"` — a version long past. `REALTIME_PROVIDERS` is now
  `["openai", "gemini_live", "elevenlabs", "mock"]`.

- **`LangDockExportManager` removed** (with `EXPORT_REPORTS` and
  `_map_status_error`). Orphaned since v1.18.1 dropped the `langdock-export` CLI;
  only its own unit tests still referenced it. `LangDockAgentManager` and
  `LangDockKnowledgeManager` are unaffected — both are still used.

- **`data/capability_overrides.json` is no longer shipped in the wheel.** It is
  generator-side input for the catalog sync tool and no library code reads it. The
  file stays in the repository next to the catalog.

### Added

- **Privatemode.ai provider** (`get_provider("privatemode")`) — end-to-end
  encrypted GenAI built on confidential computing (Edgeless Systems,
  infrastructure Scaleway/EU). Prompts are encrypted client-side and decrypted
  only inside a hardware-isolated Confidential Computing Environment; neither
  the service nor the infrastructure provider can read them.

  Privatemode has no public API. Encryption and remote attestation are performed
  by a `privatemode-proxy` container the operator runs locally; this provider
  speaks plain OpenAI Chat Completions to it (`http://localhost:8080/v1` by
  default) and therefore sets `ALLOW_PRIVATE_RANGES = True` — the endpoint is
  loopback by design. Cloud-metadata and link-local targets stay blocked.

  Because the end-to-end guarantee only holds as far as the hop to the proxy,
  and a wrong `base_url` would fail *silently*, the endpoint is classified at
  construction: HTTPS anywhere and loopback pass; plain HTTP to a private or
  cluster-internal address is allowed with an INFO note (the vendor's documented
  Helm deployment); plain HTTP to a public address raises `ValueError` naming
  the resolved address and the legitimate fixes, overridable via
  `allow_insecure_transport=True`.

  `api_key` is optional (the proxy normally holds it). `cache_salt` and
  `chat_template_kwargs` are accepted as ordinary keyword arguments and routed
  into `extra_body`. No static model catalog is bundled — the vendor retires
  concrete model ids over time, so `list_models()` queries the proxy and the
  default is the `kimi-latest` alias. Registered in the factory, the CLI
  (`PRIVATEMODE_API_KEY`) and `config.toml.example`. 29 unit tests plus a live
  suite that skips when the proxy is not running.

### Removed

- `scripts/update_pricing_snapshot.py`, `tests/unit/test_cost_service.py`,
  `tests/unit/test_pricing_catalog.py`, `tests/unit/test_pricing_shim.py`, and
  the pricing assertions in `test_openrouter.py`, `test_mammouth.py`,
  `test_capability_catalog.py` and `test_security_hardening.py`.
- The `model_prices.json` force-include in `pyproject.toml`.

## [2.1.0] - 2026-08-18

### Breaking

- **Minimum Python is now 3.12** (was 3.10). Aligns the library with the
  interpreter used for Odoo 16 deployments. Python 3.10 reaches end of life on
  2026-10-31; 3.11 is dropped in the same step so there is only one supported
  baseline. Installs on 3.10/3.11 now fail at resolution time instead of
  silently running an untested combination. The CI matrix is 3.12 and 3.13.

### Security

- **DNS rebinding is now blocked for every LLM provider.** `validate_url()` only
  covered the resolution at construction time; the actual requests then went out
  through SDK/httpx clients that re-resolved the hostname unpinned. A caller who
  controls `base_url` — reachable through the server sidecar's `POST /chat`,
  which accepts `base_url` in the request body — could point it at a hostname
  with a near-zero TTL that passed validation as a public address and then
  resolved to `169.254.169.254` or another internal target by the time the
  socket opened, sending the `Authorization` header along with it (TOCTOU SSRF).
  All seven client-constructing providers (`openai`, `anthropic`,
  `openai_compatible` and its `azure`/`ionos`/`litellm`/`melious` subclasses,
  `langdock`, `local`, `mammouth`, `openrouter`) now route through a transport
  that re-checks DNS on every connect.

  The new transport revalidates rather than pinning strictly: an address set
  that diverges from the original resolution is re-run through the same SSRF
  policy and rejected only if it is private/reserved/metadata. Strict pinning
  would have turned the legitimate IP rotation of CDN-fronted provider endpoints
  into hard connection failures in long-lived processes.

- **`cryptography` floor raised to 50.0.0**, which excludes PYSEC-2026-3552
  (Bleichenbacher oracle in PKCS#7 decryption). The previous `<50.0.0` ceiling
  actively excluded the fixed release, so `pip-audit --strict` — a hard CI gate —
  could not pass. This library only ever uses Fernet, so the vulnerable code path
  was never reachable here, but the pin held shared environments on a vulnerable
  range.

- `h2` moves to 4.4.1 via the refreshed lockfile, clearing PYSEC-2026-3628
  (HTTP/2 request smuggling). HTTP/2 is not enabled anywhere in this codebase.
- **Three request paths still bypassed the new rebinding guard.** The LangDock
  agent backend built its URL from `base_url` but issued it through the
  module-level `httpx.post()`, so the very backend most likely to run against a
  self-hosted gateway was never covered; both the sync and streaming paths now
  go through the pinned client. `LangDockExportManager.download_signed_csv()`
  fetched a URL taken from an API response with `follow_redirects=True`, and
  `CapabilityCatalog.from_remote()` fetches a caller-supplied URL — both now use
  a new `build_validating_transport()`, which re-applies the SSRF policy to every
  host it is asked to connect to. Pinning cannot help there: it only guards hosts
  it already knows, and a redirect can name a fresh one.

### Fixed

- **LangDock's SDK clients were never pinned.** The rebinding guard had been
  applied to its raw httpx client but not to the OpenAI and Anthropic SDK clients
  it builds from the same caller-supplied `base_url`. Both now route through the
  pinned transport.
- **`pip-audit --strict` failed on every version bump.** The project is installed
  editable in CI, so between a bump and its release the package is unresolvable
  on PyPI and `--strict` turns that into a failure — the security job would have
  gone red on this very release. The gate now uses `--skip-editable` without
  `--strict`; a real advisory still fails the build, which was verified against a
  knowingly vulnerable package rather than assumed.
- **A typed `ProviderError` lost its status code.** Every LangDock backend ends
  in a blanket `except Exception` that routes through `_handle_error()`. A
  `ProviderError` raised deliberately inside the `try` — carrying e.g.
  `status_code=429` — was caught by it and flattened into a generic
  `ProviderError` with no status, so callers could not distinguish rate limiting
  from an outage. All ten handlers now re-raise typed errors untouched.
- **`ToolDefinition` never worked with any chat provider.** `BaseLLMProvider`
  advertises `list[ToolDefinition] | list[dict] | None` for
  `chat_completion`/`stream_completion`, but the chat providers passed `tools`
  straight into their request payload — only the *realtime* providers ever
  converted it. A caller taking the base class at its word got a dataclass in
  the JSON serializer. `ToolDefinition.to_chat_tool()` and `normalize_tools()`
  now render the OpenAI Chat Completions shape, and every chat provider
  normalizes at its entry point; the Anthropic and Vertex converters are
  unchanged because they already translate from that shape. This was what
  mypy's 16 `override` errors were pointing at.
- **LangDock violated the base signature in a way that could reorder arguments.**
  `chat_completion`/`stream_completion` inserted `reasoning_effort` as a
  positional parameter ahead of `**kwargs`, so the 6th positional argument meant
  something different there than on every other provider. It is keyword-only now.
- **An empty `candidates` list crashed the Gemini path.** `data.get("candidates",
  [{}])[0]` defaults only when the key is *absent*; Gemini returns
  `"candidates": []` for a safety-blocked response, which raised `IndexError` and
  surfaced as `ProviderError("list index out of range")`. Same pattern fixed for
  Codestral's `choices`.

### Added

- `utils/url_validation.build_pinned_transport_for_url()` — validates a URL and
  returns an httpx transport that re-checks DNS on every connect.
- `utils/url_validation.build_pinned_transport()` — the strict-pinning transport
  previously private to the MCP client, now shared.
- **`py.typed` marker (PEP 561).** The package is checked under `mypy --strict`
  but shipped without the marker, so every downstream consumer saw `Any` and none
  of that typing work was visible outside the repo.
- Test coverage for three previously untested areas: `server/lifecycle.py`
  (22% -> 93%), `utils/pdf.py` (40% -> 88%) and `providers/langdock_provider.py`
  (29% -> 64%), plus rebinding tests covering both the blocked attack and the
  tolerated legitimate IP rotation. The LangDock suite pins down the agent,
  google and codestral paths, the message converters, model listing and the
  manager classes — it is what surfaced the two bugs above.
- `utils/url_validation.build_validating_transport()` — SSRF-checks every host,
  for targets that are not one fixed endpoint.
- `providers/stream_accumulator.ToolCallAccumulator` — the streamed tool-call
  fold that six providers each implemented inline, now shared and tested. It
  normalizes both delta flavours (typed SDK objects and parsed-JSON dicts), so
  the providers keep their own `tool_call_delta` payloads, which differ on
  purpose. Net -125 lines across the six.

### Changed

- `puremagic` floor raised to 2.0 (the 1.x allowance existed only for 3.10/3.11).
- `websockets` ceiling raised to `<18.0`. Note that `google-genai` caps it at
  `<17.0`, so an install combining `[realtime,vertex]` still resolves to 16.x.
- `tomli` dependency removed — `tomllib` is stdlib on every supported version.
- Pre-commit hooks pinned to the versions the project actually uses (ruff 0.16.3,
  mypy 1.19.1, pre-commit-hooks 6.0.0). They were on ruff 0.1.9 / mypy 1.8.0, so
  the hook formatted by different rules than CI verified.
- `utils/pricing.py` documented as a deliberate backward-compatibility shim and
  covered by tests, rather than left as an unexplained 0%-coverage module.
- `twine` floor raised to 7.0.0: hatchling emits Metadata-Version 2.5, which
  twine 6.x rejects outright, so `twine check dist/*` failed on every build.
- `mypy` ceiling raised to `<3.0.0`. 2.3 was verified against this codebase and
  reports the same zero errors as 1.19, so the bound no longer needs to hold a
  major back. The pre-commit hook moves with it.
- **`openai` floor raised to 3.0.0 and the networking moved to `httpx2`.**
  httpx2 is Pydantic's maintained continuation of httpx, which has seen little
  activity; openai 3.x moved to it. This library's own requests — the MCP client,
  LangDock, local, Mammouth, OpenRouter and both catalog fetchers — now go
  through httpx2 as well.

  `httpx` stays a declared dependency and is **not** redundant: the Anthropic SDK
  requires `httpx<1` in every release up to the current 0.122 and rejects an
  httpx2 client, so `anthropic_provider` and the LangDock Anthropic backend keep
  using it. Rather than duplicate the SSRF guard, the transport builders take the
  client library as an argument (`build_pinned_transport_for_url(..., http=httpx)`),
  so one implementation serves both. The split is covered by tests so it cannot
  drift silently.
- **mypy strict is clean: 157 errors -> 0**, and the CI ratchet is replaced by a
  hard gate. Two of those errors were pointing at real defects rather than
  typing noise (see Fixed), the rest were missing annotations on `**kwargs`,
  bare generics, lazy-init attributes typed `None`, and `Any` leaking out of
  `response.json()`.

## [2.0.2] - 2026-08-06

### Fixed

- Do not send `temperature` to Claude models that reject it. Anthropic removed
  the parameter on Claude Opus 4.7 and later; a request carrying it fails with
  `400 "temperature is deprecated for this model"`. The single `"claude"`
  prefix entry in `MODEL_TEMPERATURE_CONSTRAINTS` claimed support for the whole
  family, so every temperature-setting call to those models failed. Explicit
  entries now cover `claude-fable-5`, `claude-mythos-5`,
  `claude-mythos-preview`, `claude-opus-5`, `claude-opus-4-8`,
  `claude-opus-4-7` and `claude-sonnet-5`; `clamp_temperature()` returns `None`
  for them and the providers omit the parameter. Opus 4.6, Sonnet 4.6 and older
  are unchanged.

## [2.0.1] - 2026-07-27

### Fixed

- **SSRF guard no longer rejects IPv4-only endpoints on DNS64/NAT64 networks.**
  A DNS64 resolver synthesizes an AAAA record inside the RFC 6052 well-known
  prefix `64:ff9b::/96` for hosts that only publish an A record. That prefix sits
  inside `::/8`, which Python flags as `is_reserved`, so `validate_url()` rejected
  the synthesized address — and with it every provider without native IPv6
  (Melious, OpenAI, …) with "URL resolves to private/reserved IP". IPv4-mapped
  addresses (`::ffff:0:0/96`) shared the same misclassification.
  `validate_url()` now classifies the embedded IPv4 for both prefixes while still
  pinning the address as resolved, so DNS-rebinding protection is unaffected.
  Rejection messages name both forms: `64:ff9b::a9fe:a9fe (embeds 169.254.169.254)`.

### Security

- NAT64 unwrapping classifies the embedded IPv4 rather than allowing the prefix:
  `64:ff9b::a9fe:a9fe` unwraps to the cloud-metadata endpoint 169.254.169.254 and
  stays blocked in both strict and LAN mode. Covered by regression tests in
  `tests/unit/test_url_validation.py`.

## [2.0.0] - 2026-07-25

### Changed

- **BREAKING — Azure provider migrated off the retired `azure-ai-inference` SDK.**
  Microsoft retires the Azure AI Inference beta SDK on **2026-08-26**; the official
  replacement is the GA OpenAI SDK against the resource's OpenAI `/v1` endpoint.
  `AzureProvider` now derives from `OpenAICompatibleProvider`.
  - `base_url` changes from `https://<res>.services.ai.azure.com/models` to
    `https://<res>.openai.azure.com/openai/v1/`. The old form is rejected at
    construction with a migration hint instead of failing later with a 404.
  - The `[azure]` extra is no longer needed and is kept as an empty no-op so
    existing install commands keep working.
  - `api_version` is obsolete: accepted but ignored, with a `DeprecationWarning`.
  - Model coverage is unchanged — the `/v1` endpoint serves Azure OpenAI models and
    Foundry Models from other providers alike. Reasoning deployments now correctly
    send `max_completion_tokens`. `AzureProvider` gained the shared `model` argument.
- `sse-starlette` ceiling raised to `<4.0.0` and `google-genai` moved to
  `>=2.0.0,<3.0.0`; both verified against the API surface actually used.
- mypy CI baseline lowered 167 → 155.

### Security

- Lock refreshed against the now-hard `pip-audit` gate, which surfaced pins that were
  previously only logged: `python-dotenv` → 1.2.2 (PYSEC-2026-2270, declared floor raised),
  `pyasn1` → 0.6.4 (3 advisories, transitive via `google-auth`), `setuptools` → 83.0.0,
  and behind `[local]`: `torch` → 2.13.0 (incl. CVE-2025-3001), `transformers` → 5.14.1.

### Fixed

- **CI is green again** (it was red before this release). `test_pyproject.py` imported
  `tomllib` at module level behind a `skipif` mark — marks run after the import, so the
  Python 3.10 job died during collection; it now falls back to `tomli`. The CI jobs did not
  install the `[image]` extra, so the two Pillow-dependent CLI tests failed on every Python
  version and the image code paths were never exercised. The mypy baseline was measured with
  Pillow present while CI ran without it; corrected.
- The mypy ratchet no longer reports success when mypy aborts early on a blocking
  syntax/stub error (which would otherwise yield a near-zero, meaningless error count).
- The Azure unit suite no longer begins with `pytest.importorskip("azure.ai.inference")`,
  so it runs always instead of being silently skipped wherever the optional SDK was
  missing — which had hidden the Azure error paths from local test runs.

## [1.20.0] - 2026-07-25

### Security

- **SSRF guard closed on the remaining entry points**: `OpenAIProvider`, `AnthropicProvider`,
  `OpenAIEmbedder` and `MeliousEmbedder` passed a caller-supplied `base_url` into the SDK client
  unvalidated. Since the `[server]` sidecar forwards `ChatRequest.base_url` into `get_provider()`,
  an authenticated caller could reach internal addresses (e.g. `169.254.169.254`). All four now
  call `validate_url(base_url, allow_private_ranges=False)`.
- **Secret scrubbing completed**: the `openai`, `anthropic`, `azure`, `openrouter`, `vertex` and
  `mammouth` error paths now run `scrub_secrets()` like the other five providers already did.
  `server/app.py` scrubs defensively in its own error responses rather than trusting upstream.
- **CVE-excluding dependency floors**: `click>=8.3.3` (CVE-2026-7246), `cryptography>=46.0.7`
  (CVE-2026-26007 / -39892 / -34073), `Pillow>=12.3.0` in `[image]` (CVE-2026-59205 — affects all
  earlier releases, so the previous 12.2.0 floor did not exclude it). `pip-audit` is clean.

### Fixed

- **`AttributeError` during GC after a rejected `base_url`**: the SSRF check ran before the HTTP
  client attribute was assigned in the LangDock, Mammouth, IONOS, LiteLLM and Melious providers,
  so `__del__` raised on instances whose URL was rejected. Client attributes are initialized first.

### Changed

- **`OpenAICompatibleProvider` base class** (`providers/openai_compatible.py`): IONOS, Melious and
  LiteLLM shared byte-identical request/response/error code. Subclasses now declare only their
  constants; LiteLLM keeps its Audio API. Public API unchanged (class names, constructor
  signatures and module-level `DEFAULT_BASE_URL`/`DEFAULT_MODEL` preserved).
- **CI gates**: `pip-audit --strict` is a hard gate instead of advisory; `mypy` is ratcheted
  against a measured baseline so the typing debt cannot grow.

### Documentation

- AGPL-3.0 notice for the `pymupdf` dependency behind the `[pdf]` / `[docs]` extras.

> Note: entries for 1.18.0, 1.18.1 and 1.19.0 are documented in `RELEASE_NOTES.md`
> but were never backfilled into this file.

## [1.17.2] - 2026-07-04

### Security

- **Pillow bumped to `>=12.2.0,<13.0`** (`[image]` extra): the old `<12.0` bound blocked the
  patched 12.2.x line and pinned consumers to a version range with six published CVEs
  (incl. CVE-2026-42311 memory corruption via crafted PSD). Lock refreshed: Pillow 12.3.0,
  msgpack 1.2.1 (GHSA-6v7p-g79w-8964).
- **Consistent secret scrubbing in logs**: `error_handler.py` generic/fallback log lines,
  MCP SSE client URL/error logging and `TimeoutError` message, and the LangDock
  attachment-upload error path now all pass through `scrub_secrets()`/`_scrub()`.
- **SSRF validation for caller-supplied base_urls**: `validate_url()` now also guards the
  Azure provider (always caller-supplied) and LangDock/OpenRouter/Mammouth `base_url`
  overrides; default public endpoints skip the check (no DNS round-trip).

### Fixed

- **Circular import** on fresh `import eq_chatbot_core.services` (`utils/__init__.py`):
  `PRICING`/`calculate_cost` re-export is now lazy (PEP 562), breaking the
  `utils → pricing → cost_service → providers → local_provider → utils` cycle. API unchanged.

## [1.17.1] - 2026-06-23

### Changed

- **`listing-assets --help` examples** (`cli.py`): replaced the abstract `listing.json` snippets
  with a concrete `eq-listing-assets/v1` recipe (a banner with rendered title text + a no-text
  icon) and realistic CLI invocations. Click `\b` no-rewrap blocks keep the inline JSON/commands
  verbatim. Docs-only, no behaviour change. Mirrored into `docs/cli.md` (EN + DE) and
  `usage/AGENT.md`.

## [1.17.0] - 2026-06-22

### Added

- **User config file** (`utils/config.py`, `cli.py`): TOML config at
  `~/.config/eq-chatbot/config.toml` (XDG-aware; `EQ_CHATBOT_CONFIG` override) storing per-provider
  `api_key`/`base_url`/`model`, a global `default_provider` and chat `[defaults]`. Slots into the
  resolution chain after env vars (api_key) / before built-in defaults (base_url, model, provider,
  chat defaults). `--provider` is optional when `default_provider` is set.
- **`eq-chatbot config` command**: `init` (writes a 0600 commented template, `--force` to
  overwrite), `show` (path, permissions, key-masked contents), `path` (resolved path). Template
  bundled as `data/config.toml.example`.
- Plain-text keys with a group/other-readable warning. New dependency `tomli` for Python < 3.11.

## [1.16.0] - 2026-06-22

### Added

- **CLI provider-specific API-key env vars** (`cli.py`): API key resolution is now
  `--api-key` > `<PROVIDER>_API_KEY` > `LLM_API_KEY`. Each cloud provider reads its own variable
  (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `LANGDOCK_API_KEY`, `OPENROUTER_API_KEY`, `MAMMOUTH_API_KEY`,
  `AZURE_API_KEY`, `LITELLM_API_KEY`, `IONOS_API_KEY`, `MELIOUS_API_KEY`), letting users store all
  provider keys on the host and drop `-k`. Cross-provider isolation: a key for one provider never
  satisfies another. New `resolve_api_key()` helper and `PROVIDER_API_KEY_ENV` mapping; generic
  `LLM_API_KEY` fallback preserved. Affects `chat`, `test-provider`, `list-models`, `image`,
  `listing-assets`.

## [1.15.0] - 2026-06-21

### Security

- **LangDock** (`providers/langdock_provider.py`): both `httpx.HTTPError` branches now scrub the
  error text before logging/raising, closing a Bearer-token leak in `Authorization` headers.
- **SSRF / DNS rebinding** (`utils/url_validation.py`): in strict mode an unresolvable hostname is
  now rejected (`ValueError`) instead of silently passing with IP-pinning disabled. LAN mode still
  allows it (no pin) but emits a warning.
- **MCP stdio** (`mcp/client.py`): caller-supplied env is rejected when it contains loader/startup
  code-injection keys (`LD_PRELOAD`, `DYLD_INSERT_LIBRARIES`, `PYTHONSTARTUP`, `BASH_ENV`, …);
  `PYTHONPATH` stays the documented escape hatch.
- **Path traversal** (`utils/image.py`): `save_png()` gains an optional `base_dir` that confines the
  write; the `listing-assets` CLI uses it so an untrusted asset `out` name cannot escape `--dest`.
- **Knowledge export** (`services/knowledge_service.py`): export filenames are `os.path.basename`-d
  before joining the temp dir (defense-in-depth against separators in a model name).
- **Local provider** (`providers/local_provider.py`): connection/timeout error messages scrub
  `base_url` and the underlying exception text.

### Added

- `enforce_rate_limit()` and the optional `AtomicRateLimitStorage` protocol
  (`security/rate_limit.py`) — a race-free check-and-record entry point that prefers an atomic
  backend and documents the TOCTOU window of the non-atomic `check_rate_limit` + `record_usage` path.
- `scan_external_content()` and `wrap_external_content()` (`security/injection.py`) — indirect
  prompt-injection primitives for MCP tool results and retrieved RAG passages.

### Changed

- Dependency bounds: `cryptography` upper bound raised to `<50.0.0`; `azure` and `vertex` extras
  pinned with upper bounds (`azure-ai-inference<2.0.0`, `azure-core<2.0.0`, `google-genai<2.0.0`).

## [1.14.0] - 2026-06-21

### Added

- Text-to-image generation in the provider layer: `ImageResult` dataclass,
  `supports_image_generation` flag and a non-abstract `generate_image()` on `BaseLLMProvider`.
  Implemented for OpenAI (`gpt-image-1` via `/images`, base64 decode) and OpenRouter (image models
  such as `google/gemini-2.5-flash-image` via `chat/completions` with `modalities`). Unsupported
  providers raise `ProviderError`.
- `eq-chatbot image` CLI command — generate a single PNG from a text prompt
  (`-p openai|openrouter`, `--prompt`/`--prompt-file`, `--model`, `--size`, `--fit WxH:mode`, `-o`).
- `eq-chatbot listing-assets` CLI command — batch-generate images from an `eq-listing-assets/v1`
  recipe JSON (`--dest`, `--only`, `--dry-run`, provider/model overrides); built for App-Store
  listing assets (icon/banner/eyecatchers).
- `utils/image.py` (`save_png`, `fit_to` cover/contain/stretch, `parse_size`), backed by Pillow —
  new optional extra `[image]` (`Pillow>=10.0,<12.0`).
- 76 unit tests for the image stack.

## [1.13.0] - 2026-06-21

### Added

- `MeliousEmbedder` (`rag/embedder.py`) — RAG embedding adapter for the Melious.ai sovereign EU
  gateway (OpenAI-compatible). Dynamic model ids/dimensions via `/v1/models`, explicit vector
  `dimensions` (default 1536); `base_url` defaults to `https://api.melious.ai/v1`. Enables Melious
  as an embedding provider for the `eq_chatbot_rag` Odoo add-on.

## [1.12.0] - 2026-06-21

### Added

- Melious.ai provider (`get_provider("melious")`) — sovereign, EU-hosted, OpenAI-compatible
  inference gateway (GDPR-compliant, 60+ open-weight models). Fixed endpoint
  `https://api.melious.ai/v1`, optional `base_url`, default model `minimax-428b-m3`. Chat,
  streaming, tool calls and dynamic model listing; built on the existing `openai` SDK (no new
  dependency). SSRF-guarded `base_url`, shared temperature clamping. 28 unit tests + live suite.

## [1.11.2] - 2026-06-17

### Changed

- Docs: clarified the LangDock document-content limitation (`docs/langdock-export.md` EN+DE,
  `usage/AGENT.md`) — an agent's knowledge lives in a Knowledge Folder (metadata + search only) or
  as attachments (no download endpoint); `langdock-export` backs up the agent definition, system
  prompt and attachment IDs, never the document bytes.

## [1.11.1] - 2026-06-17

### Changed

- `langdock-export` UX: collapse per-agent access-error floods (first 3 + count) and surface a clear
  hint that each agent must be shared with the API key (the `AGENT_API` scope alone grants no
  per-agent access). Documented the sharing prerequisite (EN+DE).

## [1.11.0] - 2026-06-17

### Added

- LangDock backup/export tool — decentralised backup of LangDock agents and knowledge-folder
  metadata. HTTP layer (`LangDockExportManager`) + orchestration (`LangDockBackupExporter`), new
  `eq-chatbot langdock-export` CLI command, agent capability card (`usage/AGENT.md`), 26 unit tests.
  No new runtime dependency (`httpx`/`click` are core).

## [1.10.0] - 2026-06-14

### Added

- IONOS AI Model Hub provider (`get_provider("ionos")`): EU-hosted (Berlin/de-txl),
  OpenAI-compatible inference gateway built on the existing `openai` SDK (no new dependency).
  `base_url` defaults to the official IONOS endpoint; default model
  `meta-llama/Llama-3.3-70B-Instruct`. Includes chat, streaming, tool calls and `list_models()`.
- Curated IONOS pricing in `services/cost_service.py` (EUR/1M rates converted to USD/1K).
- Unit tests (`tests/unit/test_ionos.py`) and live integration tests
  (`tests/integration/test_ionos_live.py`, gated on `IONOS_API_KEY`).

### Fixed

- `litellm` was missing from the `conftest.py` test-report dictionaries; both `litellm`
  and `ionos` are now wired into `_MODULE_GROUPS`, `_RESOLUTION_LABELS` and related maps.

## [1.9.0] - 2026-06-14

### Added

- LiteLLM / OpenAI-compatible gateway provider (`get_provider("litellm")`) with TTS/STT support.

## [1.8.0] - 2026-06-05

### Added

- **Model pricing catalog** (`services/pricing_catalog.py`): `PricingCatalog` resolves
  per-1k-token input/output prices for any model across all supported providers, backed
  by the community LiteLLM pricing database (`model_prices_and_context_window.json`, MIT).
  A snapshot is bundled under `data/model_prices.json` (offline fallback); `from_remote()`
  fetches the live file and degrades gracefully to the snapshot on any network error.
  `lookup(model_id, provider=None)` does exact → normalized → longest-prefix matching with
  optional provider scoping.
- **Normalized live pricing**: `openrouter_provider` and `mammouth_provider` `list_models()`
  now also emit `input_cost_per_1k` / `output_cost_per_1k` so consumers read one consistent
  per-1k field regardless of the provider's native pricing unit.
- `scripts/update_pricing_snapshot.py` to regenerate the bundled snapshot at release time.

### Changed

- `services/cost_service.py`: `get_model_pricing()` now falls back to the broader pricing
  catalog before the generic default, widening coverage. The curated static `PRICING` table
  still takes precedence (no behavioral change for known models); `calculate_cost()` now
  delegates to `get_model_pricing()`.

## [1.2.1] - 2026-02-25

### Fixed

- LangDock Knowledge Manager: Upload endpoint corrected (`/knowledge/{folderId}/upload` → `/knowledge/{folderId}`)
- LangDock Knowledge Manager: List files endpoint corrected (`/knowledge/{folderId}/files` → `/knowledge/{folderId}/list`)
- LangDock Knowledge Manager: Delete endpoint corrected (`/knowledge/{folderId}/files/{fileId}` → `/knowledge/{folderId}/{fileId}`)
- LangDock Knowledge Manager: List response parsing corrected (`.get("data", [])` → `.get("result", [])`)

## [1.2.0] - 2026-02-24

### Added

- New model support in Azure provider: DeepSeek-V3, DeepSeek-R1, MAI-DS-R1, Llama (3.3-70B/3.3-8B/4-Scout/4-Maverick), Grok (3/3-mini), Cohere (Command-A/R+/R), Kimi-K2, codex-mini, o3-pro
- Azure API version parameter (`api_version`, default `2025-04-01-preview`)
- OpenRouter and Mammouth to CLI provider choices and info command

### Changed

- LangDock knowledge export switched from JSON to Markdown format
- Azure provider model catalog expanded (8 → 49 models)
- Temperature constraints: GPT-4.1/GPT-5 min corrected from 1.0 to 0.0 (per OpenAI API docs)

### Fixed

- GPT-4.1 minimum temperature was incorrectly set to 1.0 (should be 0.0 per OpenAI API specification)
- CLI missing OpenRouter and Mammouth providers in choices and help text

## [1.1.0] - 2026-02-13

### Added

- **Azure AI Provider**: New provider for Azure AI Foundry models via `azure-ai-inference` SDK
  - Supports models deployed on Azure AI (GPT-4o, GPT-4.1, O1, O3, O4, Claude, Mistral, Llama, Phi, DeepSeek)
  - AzureKeyCredential authentication with required `base_url` endpoint
  - Chat completion and streaming with tool call support
  - Static model catalog via `list_models()` (Azure has no list API)
  - Temperature clamping via shared constraints module
  - Graceful import: works without `azure-ai-inference` installed (raises ImportError on use)
  - Context manager support (`with get_provider("azure", ...) as provider:`)
  - Factory support: `get_provider("azure", api_key="...", base_url="...")`
  - Optional dependency: `pip install eq-chatbot-core[azure]`
  - 38 unit tests + 5 integration tests
- Azure section in CLI `info` command

### Changed

- Unit test count: 1051 passed (up from 1012)
- Updated CLI `--provider` help text to include `azure`
- Updated factory error messages to list `azure` as available provider

## [1.0.0] - 2026-02-10

### Added

- **Mammouth AI Provider**: New provider for 30+ AI models via unified API
  - Supports OpenAI, Anthropic, Google, Mistral, xAI, DeepSeek, Meta models
  - OpenAI-compatible API (simple model IDs without provider prefix)
  - Temperature clamping, streaming, tool calls, model listing with pricing
  - Factory support: `get_provider("mammouth", api_key="mm-...")`
  - 37 unit tests + integration test suite
- **Shared Temperature Constraints Module** (`temperature_constraints.py`)
  - Single source of truth for model-specific temperature limits
  - Exact match + longest-prefix matching for model ID lookup
  - `clamp_temperature()` — returns `None` for reasoning models (skip parameter)
  - `strip_provider_prefix()` — handles OpenRouter `provider/model` format
  - 31 unit tests covering all constraint lookup and clamping logic

### Changed

- **Unified temperature clamping across all providers** (OpenAI, Anthropic, LangDock, OpenRouter, Mammouth)
  - GPT-4.1/GPT-5.x: enforce min temperature=1.0 (was unclamped)
  - Claude models: enforce max temperature=1.0 (was unclamped)
  - Reasoning models (o1/o3/o4, deepseek-reasoner): temperature parameter omitted entirely
  - Unknown models: safe default 0.0–2.0 range
- All providers now delegate to shared `temperature_constraints` module instead of local logic
- Unit test count: 1012 passed (up from 940)

### Fixed

- **OpenAI provider**: Temperature was always sent to reasoning models (o1/o3/o4), causing API errors
- **Anthropic provider**: Temperature above 1.0 was not clamped, causing API errors
- **LangDock provider**: Temperature not clamped for GPT-4.1/5.x models across all backends
- **OpenRouter provider**: Temperature not clamped for GPT-4.1/5.x models (only reasoning skip existed)

## [0.15.0] - 2026-02-09

### Changed

- Tighten dependency version ranges with upper bounds (openai <3, anthropic <1, httpx <1, etc.)
- Replace python-magic with puremagic (pure Python, no libmagic system dependency)
- Replace black dependency, use ruff format exclusively
- Add twine to dev dependencies, add Python 3.13 classifier
- Update pre-commit config: replace black hook with ruff-format

### Added

- MCP client SSRF protection (private IP blocking, HTTP/HTTPS scheme validation)
- MCP stdio command whitelist (python, node, uvx, uv) and shell metachar validation
- 22 new unit tests for MCP validation (940 total, 0 failures)

### Fixed

- Replace bare `except Exception` handlers with specific catches + logging

## [0.14.0] - 2026-02-07

### Added

- Configurable error messages to ChatbotErrorHandler (i18n-ready)
- MCP client thread-safety (`_pending_lock` for concurrent requests)
- Unicode NFKD normalization to injection detection
- Error handling to retriever (embedder + Qdrant failures)
- Context manager budget validation (ratio sum check)
- Longest-prefix matching to cost service
- Jitter to error handler retry backoff
- 9 new unit test modules (918 tests total, 0 failures)
- TASKS.md tracking document

### Fixed

- Chunker infinite-loop bug when `chunk_overlap >= chunk_size`
- Anthropic tool input serialization (`json.dumps` instead of `str`)

### Changed

- Stricter MIME-type aliases in file validator
- Add SSE parse error logging to OpenRouter provider
- Update pricing table (Feb 2025: Claude 4.x, o3, gpt-4o corrected)
- Raise minimum dependency versions (cryptography>=44, openai>=1.58, etc.)
- Modernize ruff config to `[tool.ruff.lint]` section

## [0.13.0] - 2025-01-22

### Added

- **OverloadedError Exception**: New exception type for transient server overload errors (529/503)
  - Distinct from RateLimitError for better retry handling
  - Used by Anthropic provider for overload_error responses
  - Properly exported from providers module

### Fixed

- **CLI AttributeError**: Fixed CLI `list-models` command crashing
  - Changed `m.model_id` to `m.id` (matching ModelInfo dataclass)
  - Removed non-existent `supports_temperature` and `max_tokens` attributes
  - Fixed token usage display using correct `LLMResponse` attributes
- **README Examples**: Updated code examples to use correct API
  - `response.usage.total_tokens` → `response.total_tokens`
  - `model.model_id` → `model.id`
- **Export Completeness**: Added `OverloadedError` to `__all__` in providers module
- **MANIFEST.in**: Added manifest file to include LICENSE, README, CHANGELOG in sdist

### Changed

- Improved JSON output in `list-models` command with more model metadata
  - Now includes: id, name, provider, supports_vision, supports_tools, supports_streaming, context_length

## [0.12.0] - 2025-01-17

### Added

- **OpenRouter Provider**: Access to 400+ AI models through unified API
  - Supports OpenAI, Anthropic, Google, Meta, Mistral, and many more models
  - Model ID format: `provider/model-name` (e.g., `openai/gpt-4o`, `anthropic/claude-3.5-sonnet`)
  - Reasoning model detection for O1/O3/O4 series (auto-disables temperature)
  - Streaming with tool-call accumulation
  - Dynamic model list with constraints and pricing metadata
  - Vision support detection from input_modalities
  - Pricing extraction (input/output/image costs)
- OpenRouter support in provider factory: `get_provider("openrouter", api_key="...")`
- Comprehensive unit tests for OpenRouter provider (31 tests)

## [0.9.1] - 2025-12-30

### Fixed

- LangDock Provider: Added tool call accumulation for Anthropic backend streaming
  - Handles content_block_start events for tool_use blocks
  - Handles input_json_delta events for tool arguments
  - Returns complete tool_calls on final StreamChunk
- MCP tool execution now works correctly with LangDock Anthropic backend

## [0.9.0] - 2025-12-30

### Added

- `StreamChunk.tool_calls` field for complete tool call data on final streaming chunk
- Tool call accumulation in streaming for all providers:
  - OpenAI Provider: Accumulates tool_call_delta into complete tool_calls
  - LangDock Provider: Same accumulation for OpenAI-compatible streaming
  - Anthropic Provider: Handles content_block_start/input_json_delta events

### Fixed

- Streaming with function calling now properly returns accumulated tool calls
- Tool execution loop can now access complete tool call data from final StreamChunk

## [0.6.0] - 2025-12-29

### Added

- First standalone PyPI release
- CLI tool `eq-chatbot` with commands:
  - `test-provider` - Test LLM provider connections
  - `list-models` - List available models from providers
  - `info` - Show package information
- Click framework for CLI implementation
- MIT License

### Changed

- Extracted from v18-chatbot monorepo to standalone package
- License changed from Proprietary to MIT
- Updated project URLs to GitHub
- Development status changed to Beta

### Previous History

This package was previously developed as part of the v18-chatbot project:

- 0.5.6: LangDock attachment upload URL fix
- 0.5.5: LangDock provider upload_attachment wrapper
- 0.5.4: LangDock Agent file upload support
- 0.5.3: Agent multimodal warning
- 0.5.2: Anthropic provider vision detection fix
- 0.5.1: Gemini multimodal format conversion
- 0.5.0: PDF-to-image conversion, model-based content format
- 0.4.2: Vision support detection improvements
- 0.4.1: File validator false positive fixes
- 0.4.0: Initial providers, security, RAG modules
