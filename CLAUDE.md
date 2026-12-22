# CLAUDE.md

Standalone Python library for LLM chatbot integration: one API across OpenAI, Anthropic, LangDock, OpenRouter and others, plus realtime voice, a localhost HTTP/SSE sidecar (`eq-chatbot serve`), RAG, MCP client and security helpers. Extracted from the v18-chatbot Odoo project for independent PyPI publishing. Provider usage, CLI, RAG, MCP, security and testing are documented in `docs/`.

## Commands

```bash
uv venv && source .venv/bin/activate.fish
uv pip install -e ".[dev,pdf,security]"
pytest tests/unit/ -v                  # fast, mocked
SKIP_LIVE_TESTS=true pytest tests/ -v  # everything without live API calls
ruff check src/ && ruff format src/ --check && mypy src/
python -m build && twine check dist/*
```

Coverage gate: any `--cov` run fails below `fail_under` in `[tool.coverage.report]` (`pyproject.toml`). The baseline is measured with the CI extras set; raise it when coverage rises, never lower it. Markers: `unit`, `integration` (real API calls), `local` (LM Studio/Ollama), `expensive` (skipped in CI), `slow`. Details: `docs/testing.md`.

## Providers

- `get_provider(name, ...)` from `eq_chatbot_core.providers` is the single entry point. All providers subclass `BaseLLMProvider`.
- There is no default model. Pass `model=` per call or to `get_provider(..., model=...)` (images: `image_model=`; LiteLLM audio: `tts_model=`, `tts_voice=`, `stt_model=`); otherwise calls raise `ModelNotSpecifiedError` (a `ProviderError`). `resolve_model()` order: call model, then constructor model, then the error. LangDock's `agent` backend is the exception: the agent's model is configured in LangDock.
- Never add a model ID, family prefix or model-specific value to `src/`. `tests/unit/test_no_model_ids_in_source.py` fails on it. Tests take models from `tests/model_registry.py`.
- Every OpenAI-wire provider (OpenAI, Mammouth, OpenRouter, Local, IONOS, Melious, LiteLLM, Privatemode, LangDock's `openai` backend) inherits `OpenAICompatibleProvider`. Do not give a provider its own request, stream or error code: subclass and override a hook (`_build_params`, `_token_param`, `_default_headers`, `_client_kwargs`, `list_models`, `_error_from_message`).
- Whether a model accepts `temperature`, wants `max_completion_tokens` or takes `reasoning_effort` is learned at runtime (`providers/param_learning.py`; for Anthropic `providers/anthropic_shared.py`). Never add a model to a list to fix it. `list_models()` reports what the provider says; unknown is `None`.
- `privatemode` needs the local `privatemode-proxy` on port 8080. `lm_studio` defaults to localhost:1234, `ollama` to localhost:11434. `ionos` and `melious` have a default `base_url`; `litellm` is given one (OpenAI-compatible gateway).

## HTTP clients and dependencies

- Every outbound HTTP client (providers, embedders, MCP) goes through `utils/url_validation.py`. Pass `http_client=httpx2.Client(transport=build_pinned_transport_for_url(url))` instead of letting an SDK build its own client, which follows redirects and re-resolves DNS unchecked (SSRF / DNS rebinding).
- One HTTP client library: `httpx2` (Pydantic's maintained continuation of httpx) carries this library's own requests, the OpenAI SDK and, since anthropic 1.0.0, the Anthropic SDK. The separate `httpx<1` dependency is gone. anthropic 1.0.0 rejects an httpx client with `TypeError: Expected an instance of httpx2.Client`, so the anthropic floor must never drop below 1.0.0. `build_pinned_transport_for_url()` still takes an `http=` argument and works against either module, so one guard covers a future SDK that diverges again.
- anthropic 1.0.0 also removed `temperature`, `top_p` and `top_k` from `messages.create()` and `messages.stream()`. Never write `params["temperature"]` for an Anthropic call. Since 4.5.0 the library sends Claude no temperature at all, because it can cost the text watermark (EU AI Act Art. 50(2)); a caller can force one through `extra_body`. `tests/unit/test_text_watermark_wire.py` guards this and `watermarking: true` for Mistral's own API.
- Dependency floors track the current release (`uv lock --upgrade`, then raise every floor to the locked version); ceilings stay at the next major. qdrant-client is not core, it lives in `[rag]`.
- The mypy floor in `pyproject.toml` and the `rev:` of the mypy hook in `.pre-commit-config.yaml` move together. CI type-checks `src/` only.

## Tests

- Unit tests mock SDK clients at module level before importing the provider: set `sys.modules["openai"] = MagicMock()` first, then import `OpenAIProvider`.
- API keys come from `~/.config/eq-chatbot/config.toml` (`[providers.<name>].api_key`), the same file the CLI uses. `conftest.py` mirrors them into `<NAME>_API_KEY` at import; a real environment variable wins. `tests/.env.test` was removed in 3.1.0 because it lived inside the repository, so the keys were one `git add -f` from publication.
- `SKIP_LIVE_TESTS=true` skips integration tests, `SKIP_LOCAL_TESTS=true` skips local-server tests, `<PROVIDER>_TEST_MODEL` overrides a model choice (defaults in `tests/model_registry.py`).
