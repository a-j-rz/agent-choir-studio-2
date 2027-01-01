"""The one place that says which model and reasoning effort each role uses (Decisions H1).

Nothing else may name a model or an effort. Call sites ask `role_config(role)`; traces record
`config_snapshot()` at run start, so every run says what it actually ran with.
It is also the one place that names the local embedding model (Decisions B4).
"""

from types import MappingProxyType
from typing import Any, Literal, Mapping

from pydantic import BaseModel, ConfigDict

# Exactly the values the Responses API accepts for reasoning.effort. A typo below fails at import.
Effort = Literal["none", "low", "medium", "high", "xhigh", "max"]


class RoleConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    model: str
    reasoning_effort: Effort


class ModelPrice(BaseModel):
    """List price in USD per 1M tokens.

    Cached reads and cache writes are both slices of input, priced instead of the input rate,
    never on top of it. Reasoning is a slice of output.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    input: float  # uncached input that is not written to the cache
    cached_input: float  # input read from the cache
    cache_write: float  # input written to the cache
    output: float  # reasoning tokens are part of output and billed at this rate


# Every seat starts here; a seat is promoted only on trace evidence (Decisions H1, H3).
LUNA = "gpt-6-luna"
TERRA = "gpt-6.1-terra"
SOL = "gpt-6.2-sol"
ASTRA = "gpt-6.3-astra"

# Checked against OpenAI's model page 2026-11-12 (Decisions H3). Prices drift; re-check on change.
# Re-checked 2026-11-25, before the Host's first live call: prices unchanged; structured outputs,
# the Responses API and `medium` reasoning effort all supported.
# Re-checked 2026-11-30 for the Editor model test (5d): Luna unchanged. Terra (6.1) is one tier
# above Luna, Sol (6.2) two; both priced, neither assigned to a role. gpt-6-sol is superseded and
# removed. Sol 6.2 rejects reasoning effort "none".
PRICES: Mapping[str, ModelPrice] = MappingProxyType(
    {
        LUNA: ModelPrice(input=0.10, cached_input=0.01, cache_write=0.125, output=0.50),
        TERRA: ModelPrice(input=1.00, cached_input=0.05, cache_write=1.25, output=5.00),
        SOL: ModelPrice(input=2.00, cached_input=0.10, cache_write=2.50, output=10.00),
        # P12-A_01b (S2): the solo arm's top rung only; assigned to no seat. OpenAI's model page, the
        # copy of 2026-12-20.
        ASTRA: ModelPrice(input=8.00, cached_input=0.40, cache_write=10.00, output=40.00),
    }
)

# Built when the module loads, so an invalid value stops the server before any run starts.
# MappingProxyType makes the mapping read-only; frozen=True makes each entry read-only.
ROLES: Mapping[str, RoleConfig] = MappingProxyType(
    {
        "figure": RoleConfig(model=LUNA, reasoning_effort="low"),
        # P10-I: a figure's turns after round 1, where there are others to contest. Of 16 turns with an
        # error planted in what another had said, it objected in 14 on Terra, none on Luna as "figure" is,
        # and in no clean turn on either. Price re-checked 2026-12-16: unchanged.
        "figure_ring": RoleConfig(model=TERRA, reasoning_effort="low"),
        "oracle": RoleConfig(model=LUNA, reasoning_effort="low"),
        "host": RoleConfig(model=LUNA, reasoning_effort="medium"),
        # 7c: the Host's intervention check after a ring round; the triage role's model and effort.
        "host_intervention": RoleConfig(model=LUNA, reasoning_effort="medium"),
        "researcher": RoleConfig(model=LUNA, reasoning_effort="medium"),
        "editor": RoleConfig(model=LUNA, reasoning_effort="high"),
        "detective": RoleConfig(model=LUNA, reasoning_effort="high"),
        # Offline build tooling only (Horizon coverage); never part of a figure run.
        "builder": RoleConfig(model=LUNA, reasoning_effort="medium"),
        # Offline concept normalisation (epistemic/normalise.py); never part of a figure run.
        "normaliser": RoleConfig(model=LUNA, reasoning_effort="medium"),
        # Stage 3: confirms a chooser's pick against that one sense alone; offline only.
        "normaliser_confirm": RoleConfig(model=LUNA, reasoning_effort="medium"),
        # Persona Dossiers (Decisions O75): the writer, offline build tooling only; never part of
        # a figure run. Sol's price ($2 / $10 per 1M tokens) re-checked against OpenAI's pricing
        # 2026-12-13 (H3).
        "dossier_writer": RoleConfig(model=SOL, reasoning_effort="high"),
        # V2.1: new wording for the comments an asker ticks, in a run of its own after a run with a document.
        "writer": RoleConfig(model=LUNA, reasoning_effort="medium"),
        # V2.1: says what is in one picture of a document, in a run of its own before the question is asked.
        "describer": RoleConfig(model=LUNA, reasoning_effort="medium"),
    }
)
# Roles that work beside a run, never in one. A run's own snapshot leaves them out: it says what that run ran with.
BESIDE_A_RUN = ("writer", "describer")
WRITER_RUN_CAP_USD = 0.10  # set on the Writer's trace alone, source "writer"
WRITER_TIMEOUT_S = 600  # as the Editor's: it reads a whole document in one call
ASKING_WAIT_S = 30 * 60  # how long the Writer's questions may be answered, from the end of the run that asked them

DESCRIBER_RUN_CAP_USD = 0.10  # set on the describer's trace alone, source "describer"
DESCRIBER_AT_ONCE = 4
DESCRIBER_MAX_PICTURES = 60
IMAGE_DETAIL = "original"  # the picture's own size, as document.pictures sends it
# For the page's estimate alone. An image costs a token for each 32 px square it covers, times a multiplier. OpenAI's
# images guide, read 2026-12-31, gives 1.2 for gpt-6-astra and gpt-5.6-luna and does not list gpt-6-luna: assumed the same.
IMAGE_PATCH_PX, IMAGE_TOKENS_PER_PATCH = 32, 1.2
DESCRIBER_OTHER_TOKENS = (800, 700)  # guessed: the prompt and the schema in, the description and its reasoning out


# P12-A_01b (S2): the solo arm (run_deliberation --replay-host ID --arm adopted --solo NAME): the four
# seated figures alone and blind, as a token-ring's round 1, on this model for the figure's own calls
# alone (their Oracle stays on its role's). It assigns no seat: ROLES is unchanged.
SOLO: Mapping[str, RoleConfig] = MappingProxyType(
    {
        "terra": RoleConfig(model=TERRA, reasoning_effort="low"),
        "astra": RoleConfig(model=ASTRA, reasoning_effort="low"),
    }
)


class EmbeddingConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    model_id: str
    revision: str  # a full Hub commit SHA, never a branch name
    dimensions: int
    max_tokens: int
    pooling: Literal["cls"]  # anything else fails at import
    normalise: bool
    query_instruction: str  # prefixed to queries only, never to passages


# Decisions B4. Each field is asserted against the loaded model in retrieval/vectors.py.
EMBEDDING = EmbeddingConfig(
    model_id="BAAI/bge-small-en-v1.5",
    revision="5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    dimensions=384,
    max_tokens=512,
    pooling="cls",
    normalise=True,
    query_instruction="Represent this sentence for searching relevant passages: ",
)


class RetrievalConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rrf_k: int  # each list adds 1/(rrf_k + rank) to an item's merged score (Decisions B2)
    candidate_depth: int  # how far down each of BM25 and vector RRF looks
    results_per_search: int  # merged results the model sees per search
    searches_per_turn: int  # per figure per turn
    opens_per_turn: int  # passages returned by open_passage / open_context, per turn
    context_window_max: int  # neighbours each side that open_context may return
    preview_chars: int  # characters of text shown per search result


# Corpus-tool limits per figure per turn (docs/HOW_IT_WORKS.md).
RETRIEVAL = RetrievalConfig(
    rrf_k=60,
    # Decided from the 2e depth measurement: with 8 results per search, RRF gives each list
    # ~4 slots unless items appear in both; deeper lists add consensus items that crowd out
    # single-method catches ("mastering my thoughts": 2 catches survive at depth 8, 1 at 15,
    # 0 at 30).
    candidate_depth=8,
    results_per_search=8,
    searches_per_turn=4,
    opens_per_turn=8,
    context_window_max=2,
    preview_chars=200,
)


class OracleConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    requests_per_turn: int  # per figure per turn, separate from corpus budgets
    where_encountered_max_chars: int  # the figure's own words, cut to this before sending
    # A concept is a term, not a question (Decisions L4(2)): longer than this, or with a "?", is
    # refused before any call. The longest term in the Horizon tree is four words ("High
    # Commissioner for Refugees", 245 terms); six leaves room without admitting a sentence.
    concept_max_words: int


# The Oracle's per-turn limits (Decisions C5, L4).
ORACLE = OracleConfig(requests_per_turn=3, where_encountered_max_chars=300, concept_max_words=6)


# Exa search (Decisions C1, as settled 2026-12-02). Search only: page contents are never requested.
# Price checked against exa.ai/docs/reference/pricing 2026-12-02 ($7 per 1k, up to 10 results).
# Re-check before the first live call (H3).
EXA_SEARCH_URL = "https://api.exa.ai/search"
EXA_SEARCH_TYPE = "auto"
EXA_NUM_RESULTS = 10
EXA_PRICE_PER_REQUEST_USD = 0.007
# Exa rate limit: 10 requests per second (owner, Exa dashboard, 2026-12-02). Exa sent no rate-limit headers in 7a stage 2.

RESEARCH_MAX_QUERIES = 3          # per run, across all gaps
RESEARCH_MAX_FETCHES_PER_QUERY = 2
RESEARCH_MAX_FETCHES = 6
RESEARCH_MAX_CLAIMS_PER_GAP = 3
RESEARCH_EXTRACT_MIN_WORDS = 8
RESEARCH_EXTRACT_MAX_WORDS = 60
RESEARCH_PAGE_TEXT_MAX_CHARS = 120_000   # ~30k tokens; cut with a visible marker
RESEARCH_FETCH_MAX_BYTES = 5_000_000
RESEARCH_FETCH_TIMEOUT_S = 20
RESEARCH_MAX_ROUND_TRIPS = 12
# Bot challenges (7a.5): lower-cased phrases, matched case-insensitively, only on page text shorter
# than RESEARCH_CHALLENGE_MAX_CHARS (a real article that mentions a captcha is not a challenge).
RESEARCH_CHALLENGE_MARKERS = ("checking your browser", "cookies must be enabled", "enable cookies",
                              "verify you are human", "are you a robot", "captcha",
                              "just a moment", "access denied")
RESEARCH_CHALLENGE_MAX_CHARS = 10_000

# The token-ring intervention (7c; host.intervention), moved here in 8a so the snapshot records it.
INTERVENTION_MAX_ROUND_TRIPS = 1  # the Host's check: no tools, one round trip
INTERVENTION_SUBSTRATE_VERSION = 2  # the pre-panel substrate is 1; the appended one is 2


class CallsConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    timeout_s: float  # per request, passed to the client explicitly: the default for every role
    role_timeout_s: dict[str, float]  # per-role overrides of timeout_s (Decisions L5(4))
    retry_wait_s: float  # before the one retry after a timeout or a connection error
    # 10d: before each retry when the server answers that it is busy (5xx, or a 429 other than
    # insufficient_quota); as many retries as there are waits.
    busy_retry_waits_s: tuple[float, ...]
    max_retry_wait_s: float  # a Retry-After longer than its step is used, capped at this
    # 8b (D1): a run stops (budget_exhausted) once its estimated spend reaches this, model calls
    # and searches counted alike. A run may set its own (run_deliberation --run-cap) on its trace.
    # $0.20 until P10-I: a whole chat with four rounds, the later ones on Terra, was estimated at 17 to 19 cents.
    run_cap_usd: float
    # P11-A (S1): the provider keeps no stored response, but by default its abuse-monitoring logs can hold the
    # content for up to 30 days. False: every request says store false and asks for its
    # reasoning items' encrypted_content, which call_model sends back verbatim on the next trip.
    store_responses: bool


# Retries, every one logged, for every role (Decisions K9, amended in 10d):
# a busy server up to three, so a minute in all; a timeout one, since it has already cost 180 s or 600.
# The Editor starts at 600 s: 0fe6's took 94.5 s on 12,133 input tokens, and a ring's input is
# several times that (L5(4)). The Detective reads a whole run in one call: 600 s too (6f.3).
CALLS = CallsConfig(timeout_s=180, role_timeout_s={"editor": 600, "detective": 600},
                    retry_wait_s=2,
                    busy_retry_waits_s=(5, 15, 40),
                    max_retry_wait_s=60,
                    run_cap_usd=0.50,
                    store_responses=False)

# P12-A_01b (S2): a solo run's spend cap, set on its trace with source "solo" (never through the
# fault_injection annotation). Terra's is the default cap.
SOLO_RUN_CAP_USD: Mapping[str, float] = MappingProxyType({"terra": CALLS.run_cap_usd, "astra": 2.00})
assert set(SOLO_RUN_CAP_USD) == set(SOLO), "every solo model has a run cap"


class PauseConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    timeout_s: float  # how long a run waits for the asker before it aborts (Decisions K8)


# The in-run pause (5e): the run waits in memory; on timeout it aborts, the reason recorded.
PAUSE = PauseConfig(timeout_s=900)


class NormaliseConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    shortlist_k: int  # senses the embedding shortlist hands the chooser
    prompt_path: str  # the chooser's frozen prompt, relative to the repo root
    confirm_prompt_path: str  # stage 3: the confirmer's frozen prompt, relative to the repo root
    precision_min: float  # pass rule: precision of picks at or above this
    none_min: float  # pass rule: none rate at or above this
    sample_size: int  # test items drawn from the held-out pool
    stratum_cap: int  # most items taken from any one stem-status stratum


# Concept normalisation (offline tooling beside the stem matcher, never inside a run).
NORMALISE = NormaliseConfig(shortlist_k=8, prompt_path="prompts/normaliser.md",
                            confirm_prompt_path="prompts/normaliser_confirm.md",
                            precision_min=0.9, none_min=0.9, sample_size=120, stratum_cap=40)


def role_config(role: str) -> RoleConfig:
    """The config for one role. An unknown role raises; there is no silent default."""
    try:
        return ROLES[role]
    except KeyError:
        raise KeyError(f"unknown role {role!r}; known roles: {', '.join(ROLES)}") from None


def timeout_for(role: str, run_overrides: Mapping[str, float] | None = None) -> float:
    """The request timeout for one role: the run's own override (8b: run_deliberation
    --role-timeout, held on the trace; CALLS is never changed), else the config's, else the
    default."""
    if run_overrides and role in run_overrides:
        return run_overrides[role]
    return CALLS.role_timeout_s.get(role, CALLS.timeout_s)


def price_for(model: str) -> ModelPrice:
    """The price of one model. A model with no price raises; cost is never silently zero."""
    try:
        return PRICES[model]
    except KeyError:
        raise KeyError(f"no price for model {model!r}; priced models: {', '.join(PRICES)}") from None


# Every role must have a price, checked at import: a promoted seat without one fails here.
for _role, _cfg in ROLES.items():
    price_for(_cfg.model)
for _cfg in SOLO.values():  # and every solo model
    price_for(_cfg.model)
# 7c: the intervention check runs on exactly what the Host's triage call runs on.
assert ROLES["host_intervention"] == ROLES["host"], "host_intervention must match host"
# An override for a role that does not exist is a typo: fail at import.
assert set(CALLS.role_timeout_s) <= set(ROLES), set(CALLS.role_timeout_s) - set(ROLES)


def config_snapshot() -> dict[str, dict[str, Any]]:
    """A plain-dict copy of the whole config, safe to JSON-encode into a trace.

    Each role carries its model's prices, so a summary records the rates its cost estimates used.
    """
    return {
        "roles": {
            role: {**cfg.model_dump(), "usd_per_1m_tokens": price_for(cfg.model).model_dump()}
            for role, cfg in ROLES.items() if role not in BESIDE_A_RUN
        },
        "embedding": EMBEDDING.model_dump(),
        "retrieval": RETRIEVAL.model_dump(),
        "oracle": ORACLE.model_dump(),
        "calls": CALLS.model_dump(mode="json"),  # the waits as a list, as a trace holds them
        "pause": PAUSE.model_dump(),
        "normalise": NORMALISE.model_dump(),
        # 8a (Decisions M9): every EXA_* and RESEARCH_* constant, by name, read now (so a patched
        # value is what is recorded); tuples as lists. A public endpoint and limits only: no key.
        "research": {name: list(value) if isinstance(value, tuple) else value
                     for name, value in sorted(globals().items())
                     if name.startswith(("EXA_", "RESEARCH_"))},
        "intervention": {"INTERVENTION_MAX_ROUND_TRIPS": INTERVENTION_MAX_ROUND_TRIPS,
                         "INTERVENTION_SUBSTRATE_VERSION": INTERVENTION_SUBSTRATE_VERSION},
        # P12-A_01b (S2): the solo arm's models (with their prices) and run caps; no seat
        "solo": {name: {**cfg.model_dump(), "usd_per_1m_tokens": price_for(cfg.model).model_dump(),
                        "run_cap_usd": SOLO_RUN_CAP_USD[name]} for name, cfg in SOLO.items()},
    }
