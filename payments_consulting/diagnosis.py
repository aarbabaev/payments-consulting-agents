"""Deterministic approval-rate diagnostics over synthetic payment aggregates."""

import csv
import re
from collections import defaultdict
from pathlib import Path
from typing import TypedDict


class SegmentFinding(TypedDict):
    segment: str
    prior_attempts: int
    current_attempts: int
    prior_approvals: int
    current_approvals: int
    prior_rate_pct: float | None
    current_rate_pct: float | None
    contribution_pp: float
    rate_effect_pp: float
    mix_effect_pp: float


class Diagnosis(TypedDict):
    summary: str
    market: str
    prior_period: str
    current_period: str
    prior_attempts: int
    current_attempts: int
    prior_approvals: int
    current_approvals: int
    prior_rate_pct: float
    current_rate_pct: float
    change_pp: float
    findings: list[SegmentFinding]
    source: str


def diagnose(csv_path: str | Path, *, market: str = "UAE") -> Diagnosis:
    """Compare the latest two available months for a market.

    Each segment contributes a within-segment rate effect and a change in its
    share of attempts. Their sum across segments equals the overall rate change
    before rounding. The observed rate anchors the mix effect for a segment
    with zero attempts in one period, where its rate change is unobservable.
    """
    path = Path(csv_path)
    market = market.strip().upper()
    periods: dict[str, dict[str, tuple[int, int]]] = defaultdict(dict)
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        required = {"market", "period", "segment", "attempts", "approvals"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("Payment data must include market, period, segment, attempts and approvals.")
        for row in reader:
            if (row["market"] or "").strip().upper() != market:
                continue
            period = (row["period"] or "").strip()
            segment = (row["segment"] or "").strip()
            try:
                attempts = int(row["attempts"] or "")
                approvals = int(row["approvals"] or "")
            except ValueError as error:
                raise ValueError(f"Invalid payment counts on line {reader.line_num}.") from error
            if not re.fullmatch(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])", period) or not segment:
                raise ValueError(f"Invalid period or segment on line {reader.line_num}.")
            if not 0 <= approvals <= attempts or segment in periods[period]:
                raise ValueError(f"Invalid counts or duplicate segment on line {reader.line_num}.")
            periods[period][segment] = (attempts, approvals)

    if len(periods) < 2:
        raise ValueError(f"Need payment data for at least two periods in {market}.")
    prior_period, current_period = sorted(periods)[-2:]
    prior, current = periods[prior_period], periods[current_period]
    prior_attempts = sum(attempts for attempts, _ in prior.values())
    current_attempts = sum(attempts for attempts, _ in current.values())
    if not prior_attempts or not current_attempts:
        raise ValueError("Both comparison periods must have at least one payment attempt.")
    prior_approvals = sum(approvals for _, approvals in prior.values())
    current_approvals = sum(approvals for _, approvals in current.values())
    prior_rate = prior_approvals / prior_attempts
    current_rate = current_approvals / current_attempts

    findings: list[SegmentFinding] = []
    for segment in sorted(prior.keys() | current.keys()):
        before, before_approvals = prior.get(segment, (0, 0))
        after, after_approvals = current.get(segment, (0, 0))
        if not before and not after:
            continue
        before_rate = before_approvals / before if before else after_approvals / after
        after_rate = after_approvals / after if after else before_rate
        before_share = before / prior_attempts
        after_share = after / current_attempts
        rate_effect = (after_rate - before_rate) * (before_share + after_share) / 2
        # Centering the mix effect on the baseline rate highlights the direction
        # of traffic shifts and leaves the sum unchanged across all segments.
        mix_effect = ((before_rate + after_rate) / 2 - prior_rate) * (after_share - before_share)
        findings.append({
            "segment": segment,
            "prior_attempts": before,
            "current_attempts": after,
            "prior_approvals": before_approvals,
            "current_approvals": after_approvals,
            "prior_rate_pct": round(100 * before_rate, 4) if before else None,
            "current_rate_pct": round(100 * after_rate, 4) if after else None,
            "contribution_pp": round(100 * (rate_effect + mix_effect), 4),
            "rate_effect_pp": round(100 * rate_effect, 4),
            "mix_effect_pp": round(100 * mix_effect, 4),
        })
    findings.sort(key=lambda finding: finding["contribution_pp"])

    change_pp = round(100 * (current_rate - prior_rate), 4)
    summary = (
        f"{market} approval rate moved from {100 * prior_rate:.2f}% in {prior_period} "
        f"to {100 * current_rate:.2f}% in {current_period} ({change_pp:+.2f} pp)."
    )
    if findings[0]["contribution_pp"] < 0:
        summary += (
            f" The largest negative contribution was {findings[0]['segment']} "
            f"({findings[0]['contribution_pp']:+.2f} pp)."
        )
    return {
        "summary": summary,
        "market": market,
        "prior_period": prior_period,
        "current_period": current_period,
        "prior_attempts": prior_attempts,
        "current_attempts": current_attempts,
        "prior_approvals": prior_approvals,
        "current_approvals": current_approvals,
        "prior_rate_pct": round(100 * prior_rate, 4),
        "current_rate_pct": round(100 * current_rate, 4),
        "change_pp": change_pp,
        "findings": findings,
        "source": path.name,
    }
