# EXCERPT: source `backend/app/services/llm_fallback.py` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). Kept: the docstring, the circuit breaker and the dispatch. Cut: the three call methods, which only wrap their arguments into the dispatch (marked). Hostnames, internal paths and logins redacted.
"""Automatic LLM provider fallback — the wrapper and its circuit breaker.

Design: ``docs/superpowers/specs/2026-10-22-llm-provider-fallback-design.md``
(§2.3 wrapper, §2.5 breaker, §2.9 log lines). :class:`FallbackLlmClient`
wraps the slot's primary client and, when the primary raises an
:class:`~app.services.llm_errors.LlmClientError`, answers the same request
with the admin-chosen fallback model. The factory
(:func:`app.services.llm_models.get_llm_client`) decides when to build one.

Per call (§2.3): with the primary's breaker closed, the primary is tried —
success closes the breaker, an ``LlmClientError`` is logged and answered by
the fallback with the SAME arguments except ``model_override`` (always
``None`` at the fallback, so one provider's model id can never reach the
other's API). A failing fallback re-raises the FALLBACK's exception, raised
inside the handler so the primary's error stays on ``__context__``. With the
breaker OPEN the order flips: the fallback first and, if it raises an
``LlmClientError``, the primary as a last resort (capped timeout) — its answer
closes the breaker; if it fails too, the PRIMARY's exception propagates with
the fallback's on ``__context__``. Either way a wrapped call has tried both
providers before it raises, so callers never add a same-provider retry.
Downstream behaviour of a final failure is unchanged (the worker retries, the
sync grader shows the retry card, explain shows the quiet line, search
answers 503). Any non-client error propagates unchanged: a programming error
is not an outage. The wrapper does not log the final failure — the caller
already logs it.

The breaker (§2.5) is process-local state keyed by the PRIMARY model id,
opened only by an ``unavailable`` failure (§2.4): at once for an HTTP
408/429/5xx or a transport error (a Vertex token-refresh failure included), on
the SECOND consecutive timeout
(:class:`~app.services.llm_errors.LlmClientTimeoutError`) of that model within
``LLM_FALLBACK_COOLDOWN_S`` — one slow answer is not an outage; a primary
success, a trip and a close reset the count. While open it puts the fallback
first for ``LLM_FALLBACK_COOLDOWN_S`` from the trip — failures while open never
extend that deadline; after it the next call probes the primary (half-open),
and a failed probe re-trips at once. A success closes the breaker only when
its call started at or after the latest trip. Content failures fall back for
that call and leave the breaker alone. Every new log line is
WARNING (INFO is not emitted in prod; spec §2.9 / deviation D1).

Attribution (§2.7): ``provider`` / ``model`` / ``mock_mode`` always describe
the client that handled the LAST call — the primary before any call, else
whichever client answered (or failed last). ``used_fallback`` is reset to
False at the start of every call and set True only once the fallback call has
returned an answer — a fallback that raised leaves it False.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from app.core.config import settings
from app.services.llm_errors import (
    LlmClientError,
    LlmClientTimeoutError,
    is_unavailable,
)

logger = logging.getLogger(__name__)

__all__ = [
    "FallbackLlmClient",
    "any_breaker_open",
    "breaker_open",
    "record_primary_failure",
    "record_success",
    "reset_breakers",
]


# --------------------------------------------------------------------- #
# Circuit breaker (spec §2.5) — process-local, keyed by primary model id
# --------------------------------------------------------------------- #
#: ``model_id -> monotonic deadline`` from a trip until the next success. The
#: breaker is OPEN while ``_now()`` is before the deadline; once it has passed
#: and no success has closed it yet the model is HALF-OPEN (the next call
#: probes the primary, and any availability failure re-trips it at once).
_open_until: Dict[str, float] = {}
#: ``model_id -> monotonic time of its latest trip``. Kept after the close: a
#: success only closes the breaker when its call STARTED at or after this
#: time, so an answer from a call begun before the trip cannot undo it.
_last_trip: Dict[str, float] = {}
#: ``model_id -> consecutive timeouts`` while the breaker is closed. The
#: breaker trips on the :data:`TIMEOUTS_TO_TRIP`-th; a trip, a close and a
#: success forget the count.
_consecutive_timeouts: Dict[str, int] = {}
#: ``model_id -> monotonic time of the last counted timeout``. A timeout more
#: than ``LLM_FALLBACK_COOLDOWN_S`` after the previous one starts a new count.
_last_timeout_at: Dict[str, float] = {}
_lock = threading.Lock()

#: Timeouts in a row that open the breaker (spec §2.5). A non-timeout
#: availability failure (408/429/5xx, transport) opens it at once.
TIMEOUTS_TO_TRIP = 2

#: The clock, module-level so tests can monkeypatch it.
_now: Callable[[], float] = time.monotonic


def breaker_open(model_id: str) -> bool:
    """True while ``model_id`` is skipped (its breaker is open)."""
    with _lock:
        return _now() < _open_until.get(model_id, 0.0)


def any_breaker_open() -> bool:
    """True when ANY primary in this process is on its breaker (§2.8.1).

    Best-effort extra for the ``slow`` wait hint: the replica answering the
    poll may not be the one grading.
    """
    now = _now()
    with _lock:
        return any(deadline > now for deadline in _open_until.values())


def _forget_timeouts_locked(model_id: str) -> None:
    _consecutive_timeouts.pop(model_id, None)
    _last_timeout_at.pop(model_id, None)


def record_primary_failure(model_id: str, exc: BaseException) -> None:
    """Apply the trip rule (§2.5) to one failure of the primary ``model_id``.

    * A content failure (not ``unavailable``) changes nothing.
    * While the breaker is OPEN a failure changes nothing either — in
      particular it does not push the deadline forward, so under steady
      failing traffic the half-open probe still comes one cooldown after the
      trip (the last-resort primary call of the open state lands here).
    * HALF-OPEN (deadline passed, no success since the trip): any
      availability failure, a timeout included, re-trips at once — the probe
      failed.
    * CLOSED: a timeout counts towards :data:`TIMEOUTS_TO_TRIP`; it is
      "consecutive" only when the previous counted timeout of that model was
      at most ``LLM_FALLBACK_COOLDOWN_S`` ago, otherwise the count restarts at
      1. Two calls in flight at once against one slow provider can therefore
      both count and trip it — accepted: they are two slow answers. Any other
      availability failure trips at once.

    A trip sets a new deadline, stamps the trip time and forgets the timeout
    count; count and breaker change under one lock hold.
    """
    if not is_unavailable(exc):
        return
    with _lock:
        now = _now()
        deadline = _open_until.get(model_id)
        if deadline is not None and now < deadline:
            return  # open: never extend
        half_open = deadline is not None
        if isinstance(exc, LlmClientTimeoutError) and not half_open:
            previous = _last_timeout_at.get(model_id)
            if (previous is not None
                    and now - previous <= settings.LLM_FALLBACK_COOLDOWN_S):
                count = _consecutive_timeouts.get(model_id, 0) + 1
            else:
                count = 1
            _consecutive_timeouts[model_id] = count
            _last_timeout_at[model_id] = now
            if count < TIMEOUTS_TO_TRIP:
                return
        _open_until[model_id] = now + settings.LLM_FALLBACK_COOLDOWN_S
        _last_trip[model_id] = now
        _forget_timeouts_locked(model_id)
    logger.warning(
        "llm_fallback: %s unavailable; calls go to the fallback for %ds",
        model_id, settings.LLM_FALLBACK_COOLDOWN_S,
    )


def record_success(model_id: str, started_at: float) -> None:
    """A primary call that started at ``started_at`` (``_now()``) answered.

    Forgets ``model_id``'s timeouts and closes its breaker if it had tripped
    (WARNING once on the close) — unless the call started BEFORE the latest
    trip: such a stale answer says nothing about the provider since, and is
    ignored entirely.
    """
    with _lock:
        if started_at < _last_trip.get(model_id, float("-inf")):
            return
        _forget_timeouts_locked(model_id)
        if model_id not in _open_until:
            return
        del _open_until[model_id]
    logger.warning("llm_fallback: %s answered again; breaker closed", model_id)


def reset_breakers() -> None:
    """Forget every trip and timeout count. Tests only."""
    with _lock:
        _open_until.clear()
        _last_trip.clear()
        _consecutive_timeouts.clear()
        _last_timeout_at.clear()


# --------------------------------------------------------------------- #
# The wrapper (spec §2.3)
# --------------------------------------------------------------------- #
class FallbackLlmClient:
    """Answers with the fallback client when the primary raises a client error.

    Identical call signatures to the three vendor clients; the grading worker,
    the graders, explain and search call it exactly as they called the plain
    client. Plain clients have no :data:`has_fallback`, so callers probe with
    ``getattr(client, "has_fallback", False)``.
    """

    has_fallback = True

    def __init__(self, primary: Any, fallback: Any, *, slot: str) -> None:
        # Primary timeout cap (§2.6): a hanging primary must leave the
        # fallback its own budget. All three clients keep ``timeout_s`` on the
        # instance, which also covers ``generate_grade`` (no per-call timeout).
        primary.timeout_s = min(primary.timeout_s,
                                settings.LLM_FALLBACK_PRIMARY_TIMEOUT_S)
        self._primary = primary
        self._fallback = fallback
        self._slot = slot
        self._answered_by = primary
        self.used_fallback = False

    # Read-only attribution (§2.7): the client that handled the LAST call.
    @property
    def provider(self) -> str:
        return self._answered_by.provider

    @property
    def model(self) -> Optional[str]:
        return self._answered_by.model

    @property
    def mock_mode(self) -> bool:
        # Always a real bool (graders.py tests ``is not True``).
        return bool(self._answered_by.mock_mode)

# [... lines 240-339 cut: generate_grade / generate_text / generate_structured: each builds a primary and a fallback call and hands them to the dispatch below ...]

    # ------------------------------------------------------------------ #
    # Shared dispatch
    # ------------------------------------------------------------------ #
    def _with_fallback(self, primary_call: Callable[[], Any],
                       fallback_call: Callable[[], Any]) -> Any:
        """Both providers, in breaker order; the first answer wins.

        Breaker closed: primary, then the fallback on a client error — a
        failing fallback re-raises ITS ``LlmClientError`` inside the handler,
        so the primary's error stays on ``__context__``. Breaker open: the
        fallback, then the primary as a last resort (§2.5) — a failing primary
        re-raises ITS error, with the fallback's on ``__context__``. Either
        order costs at most the fallback's budget plus the capped primary
        timeout (§2.6).
        """
        primary = self._primary
        self.used_fallback = False
        self._answered_by = primary
        if breaker_open(primary.model):
            return self._fallback_first(primary_call, fallback_call)
        started_at = _now()
        try:
            result = primary_call()
        except LlmClientError as exc:
            logger.warning(
                "llm_fallback: %s primary %s failed (%s: %s); answering with %s",
                self._slot, primary.model, type(exc).__name__,
                str(exc)[:300], self._fallback.model,
            )
            record_primary_failure(primary.model, exc)
            return self._answer_with_fallback(fallback_call)
        record_success(primary.model, started_at)
        return result

    def _fallback_first(self, primary_call: Callable[[], Any],
                        fallback_call: Callable[[], Any]) -> Any:
        """The open-breaker order: fallback, then the primary as a last resort.

        No log line while the fallback answers: it would repeat on every call
        for the whole cooldown (§2.5).
        """
        primary = self._primary
        try:
            return self._answer_with_fallback(fallback_call)
        except LlmClientError as exc:
            logger.warning(
                "llm_fallback: %s fallback %s failed (%s: %s) while %s is on "
                "its breaker; trying the primary",
                self._slot, self._fallback.model, type(exc).__name__,
                str(exc)[:300], primary.model,
            )
            self._answered_by = primary
            started_at = _now()
            try:
                result = primary_call()
            except LlmClientError as primary_exc:
                # Propagates with the fallback's error on __context__ (raised
                # inside this handler). The breaker stays open with its
                # deadline unchanged: a failure while open never extends it.
                record_primary_failure(primary.model, primary_exc)
                raise
        record_success(primary.model, started_at)
        return result

    def _answer_with_fallback(self, fallback_call: Callable[[], Any]) -> Any:
        self._answered_by = self._fallback
        result = fallback_call()
        # Only an ANSWER from the fallback counts (§2.7); a raise leaves False.
        self.used_fallback = True
        return result
