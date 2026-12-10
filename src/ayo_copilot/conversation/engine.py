"""The turn engine: one user message in, one reply out, the case updated atomically.

A turn loads the case, works on an in-memory snapshot (tool handlers change it, so exit
criteria see what the turn accepted so far), calls the model until it answers without
tool calls, and commits everything in one transaction at the end. Nothing is written
before the commit and no transaction is open during model or embedding calls: when a call
fails, the exception propagates and the user can resend the message.

- **Phase hops.** After an accepted `propose_transition` the next call runs under the new
  phase's prompt and tools, so the reply opens the new phase. At most `MAX_PHASE_HOPS`
  per turn; the turn's earlier tool exchange is dropped on a hop (decision 19).
- **Caps.** At most `MAX_TOOL_ROUNDS` model calls; `TURN_TIMEOUT_SECONDS` is checked
  before every call after the first. A capped turn replies with the fallback and still
  commits what was accepted.
- **Retrieval.** Once per phase per turn, in the phases of `RETRIEVAL_PHASES`: at the start
  and after a hop into such a phase, with the query built from the snapshot at that
  moment. A failed embedding lets the turn continue without knowledge (the prompt says
  so); the trace records `retrieval_error`. The selected chunks' documents bring their
  cards (F2), read after the search; the log counts them.
- **Catalog.** With `RETRIEVAL_CATALOG`, calls in the retrieval phases get the catalog of
  the documents with a card (F3), read once per turn when first needed.

Logs and traces carry ids, phases, counts, tool names, tokens and durations, never the
messages, tool arguments, results or retrieved text.
"""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from psycopg_pool import ConnectionPool

from ayo_copilot.cards.store import CatalogEntry, read_card_fields, read_catalog
from ayo_copilot.config import Settings
from ayo_copilot.conversation.case import CaseSnapshot, Phase, TurnChanges
from ayo_copilot.conversation.context import (
    Knowledge,
    build_messages,
    build_system_prompt,
    catalog_document_ids,
)
from ayo_copilot.conversation.prompt_files import PromptSet
from ayo_copilot.conversation.query import build_query
from ayo_copilot.conversation.reply import compose_reply
from ayo_copilot.conversation.retrieval import per_document_limit, pool_size, select_chunks
from ayo_copilot.conversation.store import TurnCommit, commit_turn, load_snapshot
from ayo_copilot.conversation.tools import (
    SEARCH_TOOL,
    ToolOutcome,
    execute_tool,
    search_done,
    search_knowledge_tool,
    search_refused,
    tools_for_phase,
    validate_search,
)
from ayo_copilot.db.conversations import (
    ModelCallTrace,
    RetrievedTrace,
    ToolCallTrace,
    TraceRecord,
)
from ayo_copilot.ingestion.embedding import Embedder, EmbeddingError
from ayo_copilot.llm.provider import LLMProvider
from ayo_copilot.llm.types import LLMResponse, Message, ToolCall, ToolSpec
from ayo_copilot.search import search

logger = logging.getLogger(__name__)

# `turn_traces.retrieval_error`: a fixed code, never the error's message.
RETRIEVAL_EMBEDDING_FAILED = "embedding_failed"


class CaseClosed(Exception):
    """The case is closed: it is read-only and takes no new messages."""


@dataclass(frozen=True)
class TurnResult:
    """What a committed turn produced. The reply and the changes are customer content."""

    problem_id: UUID
    reply: str = field(repr=False)
    phase_before: Phase
    phase_after: Phase
    version: int
    turn_no: int
    capped: bool
    # Every tool call of the turn, in order: name and outcome only.
    tools_used: tuple[ToolCallTrace, ...]
    changes: TurnChanges = field(repr=False)


@dataclass
class _Retrieval:
    """Every retrieval of a turn: chunks in first-seen order, and whether one failed."""

    retrieved: dict[UUID, RetrievedTrace] = field(default_factory=dict)
    # Documents whose card reached the prompt this turn (F2): the log's `cards=` count.
    cards: set[str] = field(default_factory=set)
    error: str | None = None
    # `search_knowledge` calls run this turn (RETRIEVAL_MODE=model).
    searches: int = 0
    # Every search of the turn, summed (T23); None until one runs. A failed embedding
    # counts its time as embedding.
    embed_ms: float | None = None
    search_ms: float | None = None

    def timed(self, embed_ms: float, search_ms: float) -> None:
        self.embed_ms = (self.embed_ms or 0.0) + embed_ms
        self.search_ms = (self.search_ms or 0.0) + search_ms


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _sum_tokens(values: Sequence[int | None]) -> int | None:
    """The sum of the reported counts; None when no call reported one."""
    known = [value for value in values if value is not None]
    return sum(known) if known else None


def _sum_cost(values: Sequence[float | None]) -> float | None:
    known = [value for value in values if value is not None]
    return float(sum(known)) if known else None


class TurnEngine:
    """Runs turns. Thread-safe: it holds no per-turn state (FastAPI runs sync endpoints in
    a thread pool). `now` gives an aware datetime (today is taken in `APP_TIMEZONE`);
    `monotonic` measures the turn for the timeout and the trace."""

    def __init__(
        self,
        pool: ConnectionPool,
        llm: LLMProvider,
        embedder: Embedder,
        settings: Settings,
        prompts: PromptSet,
        *,
        now: Callable[[], datetime] = _utc_now,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._pool = pool
        self._llm = llm
        self._embedder = embedder
        self._settings = settings
        self._prompts = prompts
        self._now = now
        self._monotonic = monotonic
        self._timezone = ZoneInfo(settings.app_timezone)

    def today(self) -> date:
        return self._now().astimezone(self._timezone).date()

    def handle_turn(self, problem_id: UUID, user_text: str) -> TurnResult:
        """Run one turn of the case with this user message (already validated by the
        channel) and commit it. Raises `CaseNotFound`, `CaseClosed`, `CaseChanged` (another
        turn committed first: nothing is written) or the provider's `LLMError`."""
        if not user_text.strip():
            raise ValueError("user_text must not be empty")
        settings = self._settings
        started = self._monotonic()
        today = self.today()
        snapshot = load_snapshot(
            self._pool, problem_id, message_limit=settings.context_max_messages
        )
        if snapshot.case.state == "closed":
            raise CaseClosed
        phase_before: Phase = snapshot.case.state
        changes = TurnChanges()
        retrieval = _Retrieval()
        outcomes: list[ToolOutcome] = []
        responses: list[LLMResponse] = []
        call_phases: list[Phase] = []
        texts: list[str | None] = []
        hops = 0
        hopped_from: Phase | None = None
        capped = False
        catalog: list[CatalogEntry] | None = None  # read on first need

        knowledge = self._retrieve(snapshot, user_text, retrieval)
        base_messages = build_messages(
            snapshot.events, snapshot.case.state, user_text, settings.context_max_messages
        )
        exchange: list[Message] = []
        while True:
            if responses and self._monotonic() - started > settings.turn_timeout_seconds:
                capped = True
                break
            phase: Phase = snapshot.case.state
            shows_catalog = settings.retrieval_catalog and phase in settings.retrieval_phases
            if shows_catalog and catalog is None:
                catalog = read_catalog(self._pool, self._tenants(snapshot))
            # R7: the documents a search may be narrowed to, the ones the catalog lists.
            catalog_ids = catalog_document_ids(catalog) if shows_catalog and catalog else ()
            tools = self._tools(phase, catalog_ids)
            response = self._llm.complete(
                system=build_system_prompt(
                    self._prompts,
                    snapshot,
                    today=today,
                    timezone_name=settings.app_timezone,
                    knowledge=knowledge,
                    field_max_chars=settings.field_max_chars,
                    phase_changed_from=hopped_from,
                    search_tool=self._searchable(phase),
                    catalog=catalog if shows_catalog else None,
                ),
                messages=[*base_messages, *exchange],
                tools=tools,
                model=settings.llm_model_by_phase.get(phase),
            )
            responses.append(response)
            call_phases.append(phase)
            texts.append(response.text)
            if not response.tool_calls:
                break
            exchange.append(
                Message(role="assistant", content=response.text, tool_calls=response.tool_calls)
            )
            for call in response.tool_calls:
                if call.name == SEARCH_TOOL:
                    outcome, knowledge = self._search_call(
                        call, snapshot, retrieval, knowledge, tools
                    )
                else:
                    outcome = execute_tool(
                        snapshot, changes, call, allow_transition=hops < settings.max_phase_hops
                    )
                outcomes.append(outcome)
                exchange.append(
                    Message(role="tool", content=outcome.content(), tool_call_id=call.id)
                )
            if snapshot.case.state != phase:
                if snapshot.case.state == "closed":
                    break  # a closed case gets no further call: the turn ends here
                hops += 1
                hopped_from = phase
                exchange = []
                knowledge = self._retrieve(snapshot, user_text, retrieval)
                base_messages = build_messages(
                    snapshot.events, snapshot.case.state, user_text, settings.context_max_messages
                )
            if len(responses) >= settings.max_tool_rounds:
                capped = True
                break

        reply = compose_reply(texts, capped=capped, closed=snapshot.case.state == "closed")
        duration_ms = round((self._monotonic() - started) * 1000)
        trace = _trace(settings, responses, call_phases, outcomes, retrieval, capped, duration_ms)
        committed = commit_turn(
            self._pool,
            TurnCommit(
                snapshot=snapshot,
                phase_before=phase_before,
                user_message=user_text,
                reply=reply,
                changes=changes,
                trace=trace,
            ),
        )
        logger.info(
            "turn committed problem=%s turn=%d phase=%s->%s llm_calls=%d tools=%s"
            " tokens=%s retrieved=%d retrieval_error=%s capped=%s duration_ms=%d embed_ms=%s"
            " search_ms=%s cards=%d catalog=%d",
            problem_id,
            committed.turn_no,
            phase_before,
            snapshot.case.state,
            trace.llm_calls,
            [o.name if o.ok else f"{o.name}:{o.error_code}" for o in outcomes],
            trace.total_tokens,
            len(trace.retrieved),
            trace.retrieval_error,
            capped,
            duration_ms,
            "-" if trace.embed_ms is None else trace.embed_ms,
            "-" if trace.search_ms is None else trace.search_ms,
            len(retrieval.cards),
            len(catalog or ()),
        )
        return TurnResult(
            problem_id=problem_id,
            reply=reply,
            phase_before=phase_before,
            phase_after=snapshot.case.state,
            version=committed.version,
            turn_no=committed.turn_no,
            capped=capped,
            tools_used=trace.tool_calls,
            changes=changes,
        )

    def _retrieve(
        self, snapshot: CaseSnapshot, user_text: str, retrieval: _Retrieval
    ) -> Knowledge | None:
        """Knowledge for the case's current phase: None when the phase does not retrieve,
        `failed` when the embedder could not be reached. Database errors propagate."""
        settings = self._settings
        if settings.retrieval_mode != "engine":
            return None
        if snapshot.case.state not in settings.retrieval_phases:
            return None
        return self._search(snapshot, build_query(snapshot, user_text), retrieval)

    def _search(
        self,
        snapshot: CaseSnapshot,
        query: str,
        retrieval: _Retrieval,
        doc_ids: Sequence[str] = (),
    ) -> Knowledge:
        """One search over the case's tenant and the common one, R1's selection applied, with
        the selected documents' cards; `failed` when the embedder could not be reached.
        With `doc_ids` (R7) only inside those documents, the chunks shared among them
        (`per_document_limit`). Database errors propagate."""
        settings = self._settings
        tenants = self._tenants(snapshot)
        started = self._monotonic()
        try:
            outcome = search(
                self._pool,
                self._embedder,
                settings,
                query=query,
                top_k=pool_size(settings.retrieval_top_k),
                tenants=tenants,
                doc_ids=list(doc_ids) or None,
                min_similarity=settings.retrieval_min_similarity,
            )
        except EmbeddingError:
            logger.warning(
                "retrieval failed problem=%s phase=%s: continuing without knowledge",
                snapshot.case.id,
                snapshot.case.state,
            )
            retrieval.error = RETRIEVAL_EMBEDDING_FAILED
            retrieval.timed((self._monotonic() - started) * 1000, 0.0)
            return Knowledge(failed=True)
        retrieval.timed(outcome.embed_ms, outcome.search_ms)
        selected = select_chunks(
            outcome.results,
            top_k=settings.retrieval_top_k,
            max_per_document=per_document_limit(
                settings.retrieval_top_k, settings.retrieval_max_per_document, len(doc_ids)
            ),
        )
        for result in selected:
            retrieval.retrieved.setdefault(
                result.hit.chunk_id,
                RetrievedTrace(
                    chunk_id=result.hit.chunk_id,
                    similarity=result.similarity,
                    doc_id=result.hit.doc_id,
                ),
            )
        cards = read_card_fields(self._pool, list(dict.fromkeys(r.hit.doc_id for r in selected)))
        retrieval.cards.update(cards)
        return Knowledge(results=selected, cards=cards)

    def _tenants(self, snapshot: CaseSnapshot) -> list[str]:
        """The case's tenant and the common one, once each."""
        return list(dict.fromkeys([snapshot.case.tenant, self._settings.common_tenant]))

    def _searchable(self, phase: Phase) -> bool:
        settings = self._settings
        return settings.retrieval_mode == "model" and phase in settings.retrieval_phases

    def _tools(self, phase: Phase, catalog_ids: Sequence[str] = ()) -> list[ToolSpec]:
        tools = list(tools_for_phase(phase))
        if self._searchable(phase):
            tools.append(search_knowledge_tool(catalog_ids))
        return tools

    def _search_call(
        self,
        call: ToolCall,
        snapshot: CaseSnapshot,
        retrieval: _Retrieval,
        knowledge: Knowledge | None,
        tools: Sequence[ToolSpec],
    ) -> tuple[ToolOutcome, Knowledge | None]:
        """Run the model's `search_knowledge` call: the outcome for the tool message, and
        the knowledge the next call sees (earlier results of this phase kept, new ones
        added without duplicates). The query is never logged."""
        phase = snapshot.case.state
        if not self._searchable(phase):
            detail = f"{SEARCH_TOOL} is not available in phase {phase}"
            return search_refused("tool_not_offered", detail), knowledge
        (spec,) = [tool for tool in tools if tool.name == SEARCH_TOOL]
        request = validate_search(call, spec)
        if isinstance(request, ToolOutcome):
            return request, knowledge
        limit = self._settings.retrieval_max_searches
        if retrieval.searches >= limit:
            detail = f"at most {limit} searches per turn"
            return search_refused("search_limit", detail, request), knowledge
        retrieval.searches += 1
        found = self._search(snapshot, request.query, retrieval, request.documents)
        if found.failed:
            detail = "the knowledge base could not be searched this time"
            return search_refused("search_failed", detail, request), knowledge or found
        earlier = knowledge.results if knowledge is not None else ()
        earlier_cards = knowledge.cards if knowledge is not None else {}
        seen = {result.hit.chunk_id for result in earlier}
        added = [result for result in found.results if result.hit.chunk_id not in seen]
        merged = tuple(
            replace(result, rank=rank) for rank, result in enumerate([*earlier, *added], 1)
        )
        cards = {**earlier_cards, **found.cards}
        return search_done(request, len(found.results)), Knowledge(results=merged, cards=cards)


def _trace(
    settings: Settings,
    responses: Sequence[LLMResponse],
    call_phases: Sequence[Phase],
    outcomes: Sequence[ToolOutcome],
    retrieval: _Retrieval,
    capped: bool,
    duration_ms: int,
) -> TraceRecord:
    usages = [response.usage for response in responses]
    models = list(dict.fromkeys(r.model for r in responses if r.model))
    return TraceRecord(
        prompts_version=settings.prompts_version,
        llm_calls=len(responses),
        duration_ms=duration_ms,
        model=",".join(models) or None,
        prompt_tokens=_sum_tokens([u.prompt_tokens for u in usages]),
        completion_tokens=_sum_tokens([u.completion_tokens for u in usages]),
        total_tokens=_sum_tokens([u.total_tokens for u in usages]),
        cost=_sum_cost([u.cost for u in usages]),
        tool_calls=tuple(
            ToolCallTrace(
                o.name,
                o.ok,
                o.error_code,
                target=o.target,
                missing=o.missing,
                argument_errors=o.argument_errors,
                query=o.query,
                documents=o.documents,
            )
            for o in outcomes
        ),
        retrieved=tuple(retrieval.retrieved.values()),
        retrieval_error=retrieval.error,
        capped=capped,
        calls=tuple(
            ModelCallTrace(
                phase=phase,
                model=response.model,
                provider=response.upstream_provider,
                latency_ms=response.latency_ms,
                attempts=response.attempts,
                finish_reason=response.finish_reason,
                prompt_tokens=response.usage.prompt_tokens,
                cached_tokens=response.usage.cached_tokens,
                completion_tokens=response.usage.completion_tokens,
                reasoning_tokens=response.usage.reasoning_tokens,
                cost=response.usage.cost,
                generation_id=response.generation_id,
                tool_calls=len(response.tool_calls),
            )
            for phase, response in zip(call_phases, responses, strict=True)
        ),
        embed_ms=None if retrieval.embed_ms is None else round(retrieval.embed_ms),
        search_ms=None if retrieval.search_ms is None else round(retrieval.search_ms),
    )
