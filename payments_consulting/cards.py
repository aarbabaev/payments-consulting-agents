"""Aggregate credit-card application analytics for fictional issuers."""

import csv
from collections import Counter, defaultdict

from .diagnosis import BANKS
from .playbook import retrieve

QUESTION = "Why did credit card application approvals fall, and what should the bank investigate?"
STATUSES = ("approved", "declined", "pending", "withdrawn")
REASONS = {
    "income_unverified": "Unable to verify income",
    "income_insufficient": "Insufficient income for credit requested",
    "high_obligations": "Excessive obligations relative to income",
    "limited_credit_history": "Limited credit history",
    "delinquent_obligations": "Delinquent credit obligations",
    "application_incomplete": "Incomplete credit application",
    "recent_credit_inquiries": "Recent credit inquiries",
    "employment_unverified": "Unable to verify employment",
}


def _read(path, market, bank):
    with path.open(newline="", encoding="utf-8-sig") as file:
        return [row for row in csv.DictReader(file)
                if row["market"] == market and (not bank or row["bank"] == bank)]


def _rate(counts):
    decisions = counts["approved"] + counts["declined"]
    return round(100 * counts["approved"] / decisions, 4) if decisions else None


def analyze_cards(data_dir, market, *, bank="", end_period=""):
    apps_file = data_dir / "card_applications.csv"
    reasons_file = data_dir / "card_decline_reasons.csv"
    counts, by_channel = defaultdict(Counter), defaultdict(Counter)
    declines = {}
    for row in _read(apps_file, market, bank):
        key = row["bank"], row["period"], row["channel"]
        values = {status: int(row[status]) for status in STATUSES}
        if key in declines or min(values.values()) < 0:
            raise ValueError("Invalid or duplicate application counts.")
        declines[key] = values["declined"]
        counts[row["period"]].update(values)
        by_channel[row["period"], row["channel"]].update(values)

    reasons, reason_totals = defaultdict(Counter), Counter()
    seen = set()
    for row in _read(reasons_file, market, bank):
        key = row["bank"], row["period"], row["channel"]
        reason, count = row["reason"], int(row["count"])
        if key not in declines or reason not in REASONS or count < 0 or (*key, reason) in seen:
            raise ValueError("Invalid or duplicate decline reason.")
        seen.add((*key, reason))
        reason_totals[key] += count
        reasons[row["period"], row["channel"]][reason] += count
    if any(reason_totals[key] != count for key, count in declines.items()):
        raise ValueError("Decline reasons do not reconcile with application totals.")

    periods = sorted(period for period in counts if not end_period or period <= end_period)
    if len(periods) < 2 or (end_period and periods[-1] != end_period):
        raise ValueError("Need two periods for this issuer and comparison month.")
    prior, current = periods[-2:]
    monthly = [{"period": period, **counts[period], "rate_pct": _rate(counts[period])} for period in periods]
    previous, latest = monthly[-2:]
    if previous["rate_pct"] is None or latest["rate_pct"] is None:
        raise ValueError("Both months need completed decisions.")
    channels = []
    for channel in sorted({key[1] for key in by_channel}):
        before, after = by_channel[prior, channel], by_channel[current, channel]
        before_total = previous["approved"] + previous["declined"]
        after_total = latest["approved"] + latest["declined"]
        baseline = previous["rate_pct"] / 100
        contribution = (
            (after["approved"] - baseline * (after["approved"] + after["declined"])) / after_total
            - (before["approved"] - baseline * (before["approved"] + before["declined"])) / before_total
        ) * 100
        channels.append({
            "channel": channel, "prior": dict(before), "current": dict(after),
            "prior_rate_pct": _rate(before), "current_rate_pct": _rate(after),
            "contribution_pp": round(contribution, 4),
        })
    channels.sort(key=lambda item: item["contribution_pp"])

    reason_rows = {}
    for channel in ["", *(item["channel"] for item in channels)]:
        selected = [channel] if channel else [item["channel"] for item in channels]
        before = sum((reasons[prior, item] for item in selected), Counter())
        after = sum((reasons[current, item] for item in selected), Counter())
        reason_rows[channel] = sorted([
            {"reason": label, "prior": before[reason], "current": after[reason],
             "change": after[reason] - before[reason],
             "prior_share_pct": round(100 * before[reason] / before.total(), 2) if before.total() else None,
             "current_share_pct": round(100 * after[reason] / after.total(), 2) if after.total() else None}
            for reason, label in REASONS.items()
        ], key=lambda item: (-item["change"], item["reason"]))
    year_counts = sum((counts[period] for period in periods), Counter())
    year_reasons = sum((values for (period, _), values in reasons.items() if period in periods), Counter())
    return {
        "market": market, "bank": bank, "scope": BANKS.get(market, {}).get(bank) or market,
        "prior_period": prior, "current_period": current, "monthly": monthly,
        "change_pp": round(latest["rate_pct"] - previous["rate_pct"], 4),
        "channels": channels, "reasons": reason_rows,
        "reason_period": f"{periods[0]} to {current}",
        "year_reasons": sorted([
            {"reason": label, "count": year_reasons[reason],
             "share_pct": round(100 * year_reasons[reason] / year_counts["declined"], 2)
             if year_counts["declined"] else None}
            for reason, label in REASONS.items()
        ], key=lambda item: (-item["count"], item["reason"])),
    }


def build_card_brief(analysis, playbook):
    market = analysis["market"]
    before, after = analysis["monthly"][-2:]
    channel = analysis["channels"][0]
    focus = channel["channel"] if channel["contribution_pp"] < 0 else ""
    leading = analysis["reasons"][focus][0]
    evidence = [
        {"id": "CALC-APPLICATIONS", "title": "Application decision counts", "market": market,
         "excerpt": f"card_applications.csv · {before['period']}: {before['approved']} approved, "
                    f"{before['declined']} declined. {after['period']}: {after['approved']} approved, "
                    f"{after['declined']} declined. Denominator is approved plus declined."},
        {"id": "CALC-CHANNEL", "title": "Channel contribution to the portfolio rate", "market": market,
         "excerpt": f"card_applications.csv · {channel['channel']}: {channel['prior']} → {channel['current']}. "
                    f"Contribution: {channel['contribution_pp']:+.2f} pp."},
        {"id": "CALC-REASONS", "title": "Recorded principal decline reasons", "market": market,
         "excerpt": f"card_decline_reasons.csv · {focus or 'all channels'} · "
                    f"{leading['reason']}: {leading['prior']} → {leading['current']} declines."},
    ]
    valid = {source["id"]: source for source in playbook["sources"]
             if source["market"] in {market, "GLOBAL"} and not source["id"].startswith("CALC-")}
    observations = [
        {"text": f"{analysis['scope']} application approval rate moved from {before['rate_pct']:.2f}% "
                 f"to {after['rate_pct']:.2f}% ({analysis['change_pp']:+.2f} pp).",
         "citations": ["CALC-APPLICATIONS"]},
    ]
    if focus:
        observations.append({"text": f"{focus} had the largest negative contribution "
                                     f"({channel['contribution_pp']:+.2f} pp).", "citations": ["CALC-CHANNEL"]})
    if leading["change"] > 0:
        observations.append({"text": f"Recorded declines for '{leading['reason']}' rose "
                                     f"from {leading['prior']} to {leading['current']} in {focus or 'all channels'}.",
                             "citations": ["CALC-REASONS"]})
    return {
        "market": market, "observations": observations,
        "recommendations": [{"text": row["action"], "citations": [row["source_id"]]}
                            for row in playbook["actions"] if row["source_id"] in valid],
        "hypotheses": [{"text": "Test whether changes in applicant mix or processing explain the recorded reason shift.",
                        "citations": ["CALC-REASONS"]}],
        "data_requests": [{"text": "Request aggregate verification outcomes and process-change dates by channel.",
                          "citations": ["CALC-REASONS"]}],
        "kpis": [{"text": "Track approval among final decisions and pending and withdrawn volumes separately.",
                  "citations": ["CALC-APPLICATIONS"]}],
        "gaps": [*playbook["gaps"], "Recorded reasons describe the decisions. The aggregate data cannot establish root cause."],
        "sources": [*evidence, *valid.values()],
        "application_monthly": analysis["monthly"], "channels": analysis["channels"],
        "decline_reasons": analysis["reasons"][focus], "reason_scope": focus or "All channels",
        "year_reasons": analysis["year_reasons"], "reason_period": analysis["reason_period"],
    }


def run_card_case(question, market, data_dir, *, bank="", end_period="", planner=None, on_event=None):
    analysis = analyze_cards(data_dir, market, bank=bank, end_period=end_period)
    corpus = data_dir / "playbooks" / "cards"
    if planner is None:
        playbook = retrieve(question, market, corpus)
    else:
        from .agent import run_investigation

        tools = {
            "channel_breakdown": lambda _: {"rows": analysis["channels"]},
            "decline_reasons": lambda channel: {"rows": analysis["reasons"][channel]},
        }
        overview = {key: analysis[key] for key in ("market", "scope", "prior_period", "current_period", "change_pp")}
        overview["scenario"] = "card_applications"
        _, playbook = run_investigation(
            question, market, overview, planner, tools,
            lambda query, scope: retrieve(query, scope, corpus), on_event,
        )
    return build_card_brief(analysis, playbook)
