# EXCERPT: source `backend/app/services/llm_budget.py` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). 394 lines. Kept: the docstring and the global, family and grading caps. Cut: user-facing messages (Polish), the admin-review cap and the alert helpers (marked). Hostnames, internal paths and logins redacted.
"""The daily LLM call caps: one platform-wide, one per family (issue #3134).

Every provider call a child can trigger is bounded per child — 30 writing
grades per local day (``GEMINI_DAILY_CAP_PER_CHILD``), 150 „✦ Wyjaśnij" turns
per month — but those bounds say nothing about the platform as a whole: after
public indexing, hundreds of throwaway families each staying under the
per-child limits have no ceiling but the provider's own quota, and nobody
hears about it until the invoice. ``premium_usage`` already records exactly
one row per attributable provider call, so counting it since the local day
start is a cap on spend — one call's cost is bounded — with no new metering
and no new index.

Two caps read that one counter. The GLOBAL cap (spec 2026-09-19, ledger row
D1) counts every kind but ``admin_review``. The FAMILY cap (ruling
2026-10-13-llm-family-cap-and-cap-zero, default 60) counts the child-triggered
kinds of one family (``FAMILY_CAP_KINDS``), so five children of one household
cannot pool their per-child budgets into a platform outage. A family past its
cap sees exactly the global-cap state — the same message, the same code, the
same worker refusal — and the switch ``llm_grading_enabled`` (default on)
refuses the children's ``llm_rubric`` grading on top of both caps without
touching „✦ Wyjaśnij", the parent search or admin review.

``0`` is a stored value: for the global and family caps it means DISABLED (no
child LLM call runs that day; the global cap also gates the parent search),
for the admin-review cap it means no limit. Like ``ai_explain_settings``,
nothing here may raise: a hand-edited or half-written row degrades to the
default rather than taking a child's submit down.

The owner's ``/admin/review`` grading screen has its OWN daily cap here too
(``admin_review_*``, issue #1808): it neither counts against nor is gated by
the global counter — operator spend, not a child's — and it raises no
Telegram alert.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import PlatformSetting
from app.models.premium_usage import (
    PREMIUM_KIND_ADMIN_REVIEW,
    PREMIUM_KIND_AI_EXPLAIN,
    PREMIUM_KIND_AI_EXPLAIN_CALL,
    PREMIUM_KIND_LLM_GRADING,
    PremiumUsage,
)
from app.services.ai_explain_settings import _as_bool
from app.services.local_time import local_day_start, local_today

LLM_GLOBAL_DAILY_CAP_KEY = "llm_global_daily_cap"

LLM_FAMILY_DAILY_CAP_KEY = "llm_family_daily_cap"

LLM_GRADING_ENABLED_KEY = "llm_grading_enabled"

LLM_ADMIN_REVIEW_DAILY_CAP_KEY = "llm_admin_review_daily_cap"

#: Kinds a CHILD triggers — what the family cap counts (ruling 2026-10-13).
FAMILY_CAP_KINDS = (
    PREMIUM_KIND_LLM_GRADING,
    PREMIUM_KIND_AI_EXPLAIN,
    PREMIUM_KIND_AI_EXPLAIN_CALL,
)


# [... lines 70-116 cut: user-facing cap messages and alert constants ...]

def _read(db: Session, key: str) -> Any:
    """Raw stored value for ``key``; ``None`` when the row is absent."""
    row = db.query(PlatformSetting).filter(PlatformSetting.key == key).first()
    return None if row is None else row.value


def _cap_from(value: Any, default: int) -> int:
    """Shared swallow-everything parse for a stored cap value.

    ``0`` is a stored value, not a broken one: for the global and family caps
    it means disabled (ruling 2026-10-13-llm-family-cap-and-cap-zero), for the
    admin-review cap it means no limit — the caller decides. A negative or
    unparseable stored value is a broken row, not a cap, and takes the
    default — the same contract ``ai_explain_settings`` has. ``bool`` is
    excluded explicitly because it is an ``int`` subclass: ``True`` would
    silently mean a cap of one.
    """
    if isinstance(value, bool):
        return default
    try:
        cap = int(value)
    except (TypeError, ValueError):
        return default
    return cap if cap >= 0 else default


def get_llm_global_daily_cap(db: Session) -> int:
    """The platform-wide daily call cap: the setting, else the config default."""
    return _cap_from(_read(db, LLM_GLOBAL_DAILY_CAP_KEY), settings.LLM_GLOBAL_DAILY_CAP)


def global_llm_calls_today(db: Session) -> int:
    """The CHILDREN's provider calls billed since the local day started.

    Both child-attributable kinds (``ai_explain`` + ``llm_grading``);
    ``admin_review`` rows are excluded — the owner's review screen is operator
    spend with its own counter below. The one civil-day bucket every other
    „today" on the platform uses (``local_time.local_day_start``), so the
    global counter resets where the child's own daily writing cap resets.
    Known slack: a grading row is written when the provider ANSWERS
    (``grading_worker._bill``), so calls in flight are not counted yet. The
    worker checks this cap before every provider call (issue #1808) and
    refuses past it with a terminal, unbilled ERROR, so the overshoot is at
    most the calls already past that check — the provider concurrency (per
    app process, plus any synchronous submits in flight), never the queue
    depth.
    """
    day_start = local_day_start(datetime.now(timezone.utc))
    return (
        db.query(func.count(PremiumUsage.id))
        .filter(
            PremiumUsage.created_at >= day_start,
            PremiumUsage.kind != PREMIUM_KIND_ADMIN_REVIEW,
        )
        .scalar()
        or 0
    )


def global_llm_cap_reached(db: Session) -> bool:
    """True when today's calls met a positive cap, or when the cap is 0.

    ``0`` means AI is disabled for the day (ruling
    2026-10-13-llm-family-cap-and-cap-zero), not unlimited — every gated
    caller refuses.
    """
    cap = get_llm_global_daily_cap(db)
    if cap <= 0:
        return True
    return global_llm_calls_today(db) >= cap


def get_llm_family_daily_cap(db: Session) -> int:
    """The per-family daily cap on the children's calls: setting, else default."""
    return _cap_from(_read(db, LLM_FAMILY_DAILY_CAP_KEY), settings.LLM_FAMILY_DAILY_CAP)


def family_llm_calls_today(db: Session, family_id: int) -> int:
    """One family's child-triggered provider calls since the local day started.

    ``FAMILY_CAP_KINDS`` only — the kinds a child (not the parent's search)
    produces, scoped to the family. Same civil-day bucket as the global
    counter, so both reset together.
    """
    day_start = local_day_start(datetime.now(timezone.utc))
    return (
        db.query(func.count(PremiumUsage.id))
        .filter(
            PremiumUsage.family_id == family_id,
            PremiumUsage.created_at >= day_start,
            PremiumUsage.kind.in_(FAMILY_CAP_KINDS),
        )
        .scalar()
        or 0
    )


def family_llm_cap_reached(db: Session, family_id: Optional[int]) -> bool:
    """True when the family's calls met the cap, or when the cap is 0.

    A family past its cap is indistinguishable from the platform-wide state —
    the same child-facing message, the same envelope code. ``family_id=None``
    (a platform admin has none) reads as never reached: the global cap still
    governs that caller.
    """
    if family_id is None:
        return False
    cap = get_llm_family_daily_cap(db)
    if cap <= 0:
        return True
    return family_llm_calls_today(db, family_id) >= cap


def get_llm_grading_enabled(db: Session) -> bool:
    """The ``llm_grading_enabled`` switch: the setting, else True (on).

    Gates only the children's ``llm_rubric`` grading — not „✦ Wyjaśnij", the
    parent search or admin review. Anything but a stored ``false`` reads as
    on: a missing or half-written row never silently turns grading off
    platform-wide (the degrade-to-default contract every read here has).
    """
    return _as_bool(_read(db, LLM_GRADING_ENABLED_KEY), True)


def llm_grading_refused(db: Session, family_id: Optional[int]) -> bool:
    """True when an ``llm_rubric`` grading call must be refused.

    The switch off, the global cap reached, or the family's cap reached — in
    that order, so the cheap stored-value reads come first.
    """
    if not get_llm_grading_enabled(db):
        return True
    return global_llm_cap_reached(db) or family_llm_cap_reached(db, family_id)



# [... lines 252-394 cut: the next-day refusal, explain refusal, admin-review cap and alert helpers ...]
