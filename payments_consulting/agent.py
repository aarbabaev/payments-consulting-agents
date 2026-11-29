"""Bounded model-directed payments investigation using a LangGraph state graph."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any, Literal, TypedDict

from .diagnosis import Diagnosis, diagnose
from .playbook import MARKET_ALIASES, retrieve


ToolName = Literal["segment_breakdown", "channel_breakdown", "decline_reasons", "search_playbooks", "finish"]
MAX_TOOL_CALLS = 6


class ToolDecision(TypedDict):
    tool: ToolName
    argument: str


class ToolEvent(TypedDict):
    id: str
    tool: Literal["segment_breakdown", "channel_breakdown", "decline_reasons", "search_playbooks"]
    argument: str
    result: dict[str, Any]


class AgentContext(TypedDict):
    question: str
    market: str
    diagnosis: dict[str, Any]
    playbook: dict[str, Any] | None
    events: list[ToolEvent]


class AgentResult(TypedDict):
    diagnosis: Diagnosis
    playbook: dict[str, Any]
    events: list[ToolEvent]


class _State(AgentContext):
    decision: ToolDecision


Planner = Callable[[AgentContext], ToolDecision]
Retriever = Callable[[str, str], dict[str, Any]]


def _sql_breakdown(diagnosis: Diagnosis, prefix: str) -> dict[str, Any]:
    """Select and aggregate only validated synthetic counts using fixed SQL."""
    with closing(sqlite3.connect(":memory:")) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute(
            """
            CREATE TABLE segments (
                segment TEXT PRIMARY KEY,
                prior_attempts INTEGER, prior_approvals INTEGER,
                current_attempts INTEGER, current_approvals INTEGER,
                rate_effect_pp REAL, mix_effect_pp REAL, contribution_pp REAL
            )
            """
        )
        connection.executemany(
            """
            INSERT INTO segments VALUES (
                :segment, :prior_attempts, :prior_approvals,
                :current_attempts, :current_approvals,
                :rate_effect_pp, :mix_effect_pp, :contribution_pp
            )
            """,
            diagnosis["findings"],
        )
        parameters = (prefix.casefold(), prefix.casefold())
        rows = connection.execute(
            """
            SELECT *, ROUND(100.0 * prior_approvals / NULLIF(prior_attempts, 0), 4) AS prior_rate_pct,
                      ROUND(100.0 * current_approvals / NULLIF(current_attempts, 0), 4) AS current_rate_pct
            FROM segments
            WHERE substr(lower(segment), 1, length(?)) = ?
            ORDER BY contribution_pp, segment
            LIMIT 12
            """,
            parameters,
        ).fetchall()
        totals = connection.execute(
            """
            SELECT count(*) AS segment_count,
                   sum(prior_attempts) AS prior_attempts, sum(prior_approvals) AS prior_approvals,
                   sum(current_attempts) AS current_attempts, sum(current_approvals) AS current_approvals,
                   ROUND(100.0 * sum(prior_approvals) / NULLIF(sum(prior_attempts), 0), 4) AS prior_rate_pct,
                   ROUND(100.0 * sum(current_approvals) / NULLIF(sum(current_attempts), 0), 4) AS current_rate_pct
            FROM segments
            WHERE substr(lower(segment), 1, length(?)) = ?
            """,
            parameters,
        ).fetchone()
    return {
        "market": diagnosis["market"],
        "source": diagnosis["source"],
        "prior_period": diagnosis["prior_period"],
        "current_period": diagnosis["current_period"],
        "rows": [dict(row) for row in rows],
        "totals": dict(totals),
        "evidence_gap": "The sample has aggregate counts only. Request decline codes and authentication outcomes to test causal hypotheses.",
    }


def run_agent(
    question: str,
    market: str,
    data_dir: Path,
    planner: Planner,
    *,
    retriever: Retriever | None = None,
    on_event: Callable[[ToolEvent], None] | None = None,
    bank: str = "",
    end_period: str = "",
) -> AgentResult:
    """Let the planner choose a bounded sequence of local evidence tools."""
    data_dir = Path(data_dir)
    question = question.strip()
    if not question or len(question) > 300:
        raise ValueError("The consulting question must contain between 1 and 300 characters.")
    market = market.strip()
    market = MARKET_ALIASES.get(market.casefold(), market.upper())
    diagnosis = diagnose(data_dir / "payments.csv", market=market, bank=bank, end_period=end_period)
    overview = {key: value for key, value in diagnosis.items() if key not in {"findings", "summary"}}
    events, playbook = run_investigation(
        question, market, overview, planner,
        {"segment_breakdown": lambda prefix: _sql_breakdown(diagnosis, prefix)},
        retriever if retriever is not None else lambda query, scope: retrieve(query, scope, data_dir / "playbooks"),
        on_event,
    )
    return {"diagnosis": diagnosis, "playbook": playbook, "events": events}


def run_investigation(question, market, overview, planner, tools, retriever, on_event=None):
    from langgraph.graph import END, START, StateGraph

    question = question.strip()
    if not question or len(question) > 300:
        raise ValueError("The consulting question must contain between 1 and 300 characters.")

    def plan(state: _State) -> dict[str, ToolDecision]:
        decision = planner({
            "question": state["question"],
            "market": state["market"],
            "diagnosis": state["diagnosis"],
            "playbook": state["playbook"],
            "events": state["events"],
        })
        tool = decision.get("tool")
        argument = decision.get("argument")
        if tool not in (*tools, "search_playbooks", "finish"):
            raise ValueError("Planner selected an unknown tool.")
        if not isinstance(argument, str) or len(argument) > 300:
            raise ValueError("Planner must supply a tool argument of at most 300 characters.")
        if tool == "finish":
            searched = state["playbook"] is not None
            populated = {event["tool"] for event in state["events"]
                         if event["tool"] in tools and event["result"]["rows"]}
            if not searched or not set(tools) <= populated:
                raise ValueError("Planner must retrieve playbooks and the required data before finishing.")
        elif len(state["events"]) >= MAX_TOOL_CALLS:
            raise ValueError("Planner exceeded the investigation's tool-call limit.")
        return {"decision": {"tool": tool, "argument": argument.strip()}}

    def execute_tool(state: _State) -> dict[str, Any]:
        tool = state["decision"]["tool"]
        argument = state["decision"]["argument"]
        update: dict[str, Any] = {}
        if tool in tools:
            result = tools[tool](argument)
        else:
            argument = argument or question
            if any(event["tool"] == tool and event["argument"].casefold() == argument.casefold()
                   for event in state["events"]):
                raise ValueError("Planner repeated an identical search.")
            result = retriever(argument, market)
            previous = state["playbook"]
            if previous is None:
                update["playbook"] = result
            else:
                sources = {source["id"]: source for source in [*previous["sources"], *result["sources"]]}
                actions = {(item["source_id"], item["action"]): item
                           for item in [*previous["actions"], *result["actions"]]}
                local = any(source["market"] == market for source in sources.values())
                update["playbook"] = {
                    "market": market,
                    "sources": list(sources.values()),
                    "actions": list(actions.values()),
                    "status": "market_evidence" if local else "global_only" if sources else "no_evidence",
                    "gaps": [] if local else previous["gaps"] if previous["sources"] else result["gaps"],
                }
        event: ToolEvent = {
            "id": f"step-{len(state['events']) + 1}",
            "tool": tool,
            "argument": argument,
            "result": result,
        }
        if on_event is not None:
            on_event(event)
        update["events"] = [*state["events"], event]
        return update

    workflow = StateGraph(_State)
    workflow.add_node("plan", plan)
    workflow.add_node("execute_tool", execute_tool)
    workflow.add_edge(START, "plan")
    workflow.add_conditional_edges(
        "plan",
        lambda state: "finish" if state["decision"]["tool"] == "finish" else "tool",
        {"finish": END, "tool": "execute_tool"},
    )
    workflow.add_edge("execute_tool", "plan")
    final = workflow.compile().invoke(
        {"question": question, "market": market, "diagnosis": overview, "playbook": None, "events": []},
        config={"recursion_limit": 2 * MAX_TOOL_CALLS + 3},
    )
    return final["events"], final["playbook"]
