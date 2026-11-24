"""Test model registry with fallback chains.

Single source of truth for which models the integration tests should use.
Each provider declares a primary model plus a fallback chain ordered by
ascending cost (cheapest first). The resolver in conftest.py validates the
primary against the live ``provider.list_models()`` response and walks the
fallback chain when the primary is unavailable.

This file is committed to the repository on purpose so model choices live
under version control. API keys and behaviour flags stay in tests/.env.test.

Conventions
-----------
- ``primary`` MUST be the cheapest available model in the chain.
- ``fallbacks`` are ordered by ascending cost.
- Update the registry when the test report shows a "WARN: primary deprecated"
  row in the Models In Use section. The fallback chain prevents test breakage
  in the meantime, but a fallback means action is required.
- ``cost_hint`` is a free-form label shown in the Markdown test report to keep
  model choices cost-aware (e.g. ``"$0.15 / $0.60 per 1M tok"``). For gateways
  or deployment-dependent models, use ``"gateway"`` /
  ``"deployment-dependent"``. It is documentation only — the library does not
  calculate costs.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelChain:
    """A primary model with an ordered fallback chain.

    Attributes:
        primary: Model id used by default. MUST be cheapest available.
        fallbacks: Models tried (in order) when ``primary`` is unavailable.
            Ordered by ascending cost.
        cost_hint: Free-form pricing label rendered in the Markdown test
            report. e.g. ``"$0.15 / $0.60 per 1M tok"`` or ``"gateway"``.
        notes: Free-form rationale (model rotation cadence, caveats).
    """

    primary: str
    fallbacks: tuple[str, ...] = ()
    cost_hint: str = ""
    notes: str = ""

    @property
    def candidates(self) -> tuple[str, ...]:
        """Primary first, then fallbacks — the order the resolver tries."""
        return (self.primary, *self.fallbacks)


# Keys map to fixtures and report rows in conftest.py.
# Two-level keys (e.g. "langdock.anthropic") denote sub-backends within
# a provider that share the same API key but draw from different model
# namespaces.
MODELS: dict[str, ModelChain] = {
    "openai": ModelChain(
        primary="gpt-5.6-luna",
        fallbacks=("gpt-5.6-sol", "gpt-5.6-terra"),
        cost_hint="$0.15 / $0.60 per 1M tok",
        notes="Cheapest tier; gpt-4.1-nano ($0.10/$0.40) would be cheaper "
        "but is positioned as fallback because gpt-4o-mini has wider "
        "feature support (e.g. response_format json_object).",
    ),
    "anthropic": ModelChain(
        primary="claude-sonnet-5-5",
        fallbacks=("claude-sonnet-5", "claude-opus-5-5"),
        cost_hint="$2.00 / $10.00 per 1M tok",
        notes="Only the Claude 5 generation is used — everything from 4.x down is "
        "deliberately out, per the policy of running current models only. Sonnet 5.5 "
        "is the cheapest current model of that generation; sonnet-5 (same price, "
        "verified live 23.08.2026) is the safe fallback, opus-5-5 ($4/$20) the last "
        "resort. Fable (5 / 5.1, $10/$50) is the most expensive tier and stays out "
        "of the test chain. Chain changed 29.09.2026, not yet verified live.",
    ),
    "langdock.openai": ModelChain(
        primary="gpt-6-luna",
        fallbacks=("gpt-6-sol", "gpt-6.1-terra"),
        cost_hint="LangDock gateway (see langdock.com pricing)",
        notes="LangDock rotates GPT slugs aggressively — on 23.08.2026 the whole "
        "catalogue turned over WITHIN one test session, and by 24.11.2026 the "
        "named 5.6 tier (sol/terra/luna) was gone again, so every entry of the "
        "old chain 400d at once. The gateway now answers with gpt-6-luna, "
        "gpt-6-sol, gpt-6-astra, gpt-6.1-sol, gpt-6.1-terra and gpt-6.2-sol; "
        "everything older is switched off, so the chain must never reach back to "
        "a 5.x predecessor. Luna stays primary as the successor of the model the "
        "workspace agent used. Primary verified live 24.11.2026; the fallbacks "
        "are taken from the gateway's own list and were not exercised. Cost "
        "ordering within the tier is unverified.",
    ),
    "langdock.anthropic": ModelChain(
        primary="claude-haiku-5-5",
        fallbacks=("claude-sonnet-5-5-default", "claude-opus-5-5-default"),
        cost_hint="LangDock gateway (see langdock.com pricing)",
        notes="LangDock uses the '-default' suffix for stable Anthropic aliases. "
        "On 24.11.2026 the gateway answers with Opus 5.5, Sonnet 5.5, Haiku 5.5 "
        "and Fable 5.2; the 5.0 generation of 23.08.2026 is gone. Haiku is "
        "primary as the cheapest of the generation (captain's choice, verified "
        "live 24.11.2026). It is entered WITHOUT the suffix on purpose: the "
        "gateway answers 'claude-haiku-5-5-default' too, but list_models() "
        "only carries 'claude-haiku-5-5', and the resolver takes a primary "
        "that is not listed for withdrawn and silently moves to the fallback. "
        "Sonnet answered live the same day; the Opus fallback is taken from "
        "the gateway's list and was not exercised. Fable stays excluded on purpose: on "
        "23.08.2026 the LangDock model settings flagged claude-fable-5-default "
        "with 'Erweiterte Datenspeicherung' (extended data retention), which "
        "breaks the zero-retention property the rest of the workspace is "
        "selected for. Whether Fable 5.2 carries the same flag was not checked.",
    ),
    "langdock.google": ModelChain(
        primary="gemini-3.8-flash",
        fallbacks=(),
        cost_hint="LangDock gateway (see langdock.com pricing)",
        notes="The Google backend does NOT speak the OpenAI wire format — it "
        "posts to LangDock's Gemini endpoint and converts parts itself, so it "
        "needs its own live coverage. Still no fallback: on 24.11.2026 the "
        "gateway answers with gemini-3.8-flash (verified live that day) and "
        "gemini-4-argon, which was not tried and is the larger model; every "
        "other id answers 'Invalid model, available models are: …'. "
        "list_models() is live and reflects the workspace, "
        "so the resolver stays correct on its own — a listing that briefly "
        "disagreed on 23.08.2026 was a propagation lag while the workspace "
        "settings were being changed, not a catalogue-vs-entitlement split.",
    ),
    "openrouter": ModelChain(
        primary="mistralai/mistral-nemo",
        fallbacks=("meta-llama/llama-3.1-8b-instruct", "openai/gpt-4o-mini"),
        cost_hint="$0.02 / $0.03 per 1M tok",
        notes="Picked the cheapest model that passes the test "
        "contract (simple completion + ACKNOWLEDGED system message). "
        "mistral-nemo is 12B and tokenizes English compactly. Avoid reasoning "
        "models like deepseek/deepseek-v4-flash here; they cost more and "
        "burn most of max_tokens on internal reasoning_content.",
    ),
    "mammouth": ModelChain(
        primary="gpt-5.6-luna",
        fallbacks=("gpt-5.6-sol", "gpt-5.6-terra"),
        cost_hint="~$0.05 / $0.40 per 1M tok (gateway, passthrough)",
        notes="Mammouth is a unified gateway; its rates follow the upstream "
        "provider rates approximately. gpt-5.4-nano "
        "is the newer / cheaper-input GPT nano variant, verified to pass the "
        "test contract (simple completion + ACKNOWLEDGED). gpt-5-nano is "
        "skipped: Mammouth metadata reports supports_reasoning=False but the "
        "model burns through max_tokens=20 with empty content, suggesting "
        "the catalog flag is wrong for that variant.",
    ),
    "local": ModelChain(
        primary="phi-4-mini",
        fallbacks=("nvidia/nemotron-3-nano",),
        cost_hint="$0 (local)",
        notes="Match what is downloaded in your local LM Studio / Ollama.",
    ),
    "litellm": ModelChain(
        primary="qwen3.6-35b-a3b",
        fallbacks=(),
        cost_hint="gateway (deployment-dependent)",
        notes="OpenAI-compatible gateway with no fixed endpoint. Primary matches "
        "the chat model of the LiteLLM proxy it was set up against; override per deployment via "
        "LITELLM_TEST_MODEL. The resolver validates against the gateway's "
        "list_models(), so set this to a model your endpoint actually serves.",
    ),
    "ionos": ModelChain(
        primary="meta-llama/Meta-Llama-3.1-8B-Instruct",
        fallbacks=("mistralai/Mistral-Nemo-Instruct-2407", "meta-llama/Llama-3.3-70B-Instruct"),
        cost_hint="~$0.16 per 1M tok (EU-hosted, Berlin/de-txl)",
        notes="IONOS AI Model Hub — OpenAI-compatible EU gateway. Primary is the "
        "cheapest 8B chat model; override via IONOS_TEST_MODEL. The resolver "
        "validates against the live /v1/models response. Requires IONOS_API_KEY "
        "(base_url defaults to the official IONOS endpoint).",
    ),
    "melious": ModelChain(
        primary="nemotron-3-nano-30b-a3b",
        fallbacks=("gpt-oss-120b", "deepseek-v3.1"),
        cost_hint="not published by the API (sovereign EU gateway, 30B MoE / 3B active)",
        notes="Melious.ai — OpenAI-compatible sovereign EU gateway (60+ open-weight "
        "models). Primary is the captain-chosen 'nemotron-3-nano-30b-a3b' (19.08.2026), "
        "replacing 'minimax-428b-m3' which the gateway had silently retired — the "
        "resolver was falling back on every run and printing an ACTION warning. "
        "Verified live against /v1/models (73 entries) before the change; override "
        "via MELIOUS_TEST_MODEL. The resolver validates against the live /v1/models "
        "response and walks the fallback chain if the primary is unavailable. "
        "Primary + fallback ids verified live against /v1/models (71-model catalog). "
        "Requires MELIOUS_API_KEY (base_url defaults to the official Melious endpoint).",
    ),
    "privatemode": ModelChain(
        primary="kimi-latest",
        fallbacks=("gpt-oss-120b",),
        cost_hint="local proxy (confidential computing, EU)",
        notes="Privatemode.ai — end-to-end encrypted via a LOCAL privatemode-proxy "
        "container; there is no public API to reach directly. The primary uses the "
        "'-latest' alias on purpose: the vendor retires concrete model ids over time. "
        "Override via PRIVATEMODE_TEST_MODEL. Tests skip unless the proxy answers at "
        "PRIVATEMODE_BASE_URL (default http://localhost:8080/v1).",
    ),
}


# ---------------------------------------------------------------------------
# Retired overrides from tests/.env.test (removed 19.08.2026)
# ---------------------------------------------------------------------------
# Until 3.1.0 these values overrode the primaries above via <PROVIDER>_TEST_MODEL
# in tests/.env.test. That file was dropped when credentials moved to
# ~/.config/eq-chatbot/config.toml; the overrides are preserved here so nothing
# is lost, but deliberately NOT applied — they date from 21.06.2026 and conflict
# with the reasoning recorded in the entries above:
#
#   openai      gpt-5.4-mini               (registry: gpt-4o-mini, chosen for
#                                           wider feature support)
#   openrouter  deepseek/deepseek-v4-flash (registry explicitly warns against
#                                           this model — reasoning tokens eat
#                                           max_tokens and cost more)
#   mammouth    gpt-4.1-mini               (already listed above as a FALLBACK,
#                                           not as the verified primary)
#   melious     gpt-oss-20b                (registry primary is the
#                                           captain-chosen minimax-428b-m3)
#   local       liquid/lfm2.5-1.2b         (depends on what is downloaded
#                                           locally — machine-specific)
#
# To reinstate one, set <PROVIDER>_TEST_MODEL in the environment, or promote it
# to `primary` above and update the accompanying rationale.
#
# Verified live on 19.08.2026: the melious primary 'minimax-428b-m3' was no longer
# offered by the gateway, so the resolver fell back on every run. The retired
# override ('gpt-oss-20b') was closer to reality than the entry that called itself
# the chosen default — a reminder that a primary nobody re-checks goes stale
# silently. Replaced with 'nemotron-3-nano-30b-a3b' (captain's choice), verified
# against the live 73-model catalog together with both fallbacks.

# Test behaviour constants (formerly env vars in .env.test).
# These are not secrets and benefit from version control.
#
# 300 tokens is calibrated for reasoning-heavy models: gemma-4-e4b can
# consume 95+ tokens on internal reasoning for a one-word prompt, leaving
# the visible "content" empty if max_tokens is below ~200. 300 gives
# breathing room for reasoning + actual response. Cost stays negligible
# (~$0.002 per integration run on gpt-4o-mini).
TEST_MAX_TOKENS = 300
TEST_TIMEOUT = 30
