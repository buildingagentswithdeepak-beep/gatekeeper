"""Per-job LangGraph lifecycle (SPEC §5). One thread per job: thread_id = f"job-{id}".

Topology (SPEC §5 diagram):
  START -> approval_gate --interrupt()--> (resume) -> route
    apply   -> cap_txn -> easy_apply -> END
    package -> prepare_package -> END
    skip    -> END                     (no submit node is reachable)

Nodes are deterministic functions; the LLM is never the router. Node bodies that have
side effects touch the ledger/submitter only after the gate has resumed.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from gatekeeper.ledger import Ledger
from gatekeeper.submitter import EasyApplyDriver, PackagePreparer

GATE_NODE = "approval_gate"


class JobState(TypedDict, total=False):
    job_id: int
    card: dict[str, Any]
    decision: str
    mode: str
    outcome: str


def thread_config(job_id: int) -> dict[str, Any]:
    return {"configurable": {"thread_id": f"job-{job_id}"}}


def build_graph(
    *,
    ledger: Ledger,
    submitter: EasyApplyDriver,
    packager: PackagePreparer,
    card_for: Callable[[int], dict[str, Any]],
    checkpointer: Any,
):
    def approval_gate(state: JobState) -> dict[str, Any]:
        # interrupt() re-executes this node on resume; card_for must be pure.
        resume = interrupt(card_for(state["job_id"]))
        return {"decision": resume["decision"], "mode": resume.get("mode", "")}

    def route(state: JobState) -> Literal["cap_txn", "prepare_package", "__end__"]:
        if state["decision"] != "approve":
            return END
        if state["mode"] == "apply":
            return "cap_txn"
        if state["mode"] == "package":
            return "prepare_package"
        raise ValueError(f"unknown submit mode {state['mode']!r}")

    def cap_txn(state: JobState) -> dict[str, Any]:
        admitted = ledger.begin_submission(state["job_id"])
        return {"outcome": "admitted" if admitted else "deferred"}

    def after_cap(state: JobState) -> str:
        return "easy_apply" if state.get("outcome") == "admitted" else END

    def easy_apply(state: JobState) -> dict[str, Any]:
        job_id = state["job_id"]
        submitter.run(job_id)
        return {"outcome": "submitted"}

    def prepare_package(state: JobState) -> dict[str, Any]:
        job_id = state["job_id"]
        path = packager.prepare(job_id)
        if not ledger.mark_prepared_from_approved(job_id, path):
            raise RuntimeError(f"job {job_id} was not APPROVED[package] at prepare time")
        return {"outcome": f"prepared:{path}"}

    g = StateGraph(JobState)
    g.add_node(GATE_NODE, approval_gate)
    g.add_node("cap_txn", cap_txn)
    g.add_node("easy_apply", easy_apply)
    g.add_node("prepare_package", prepare_package)
    g.add_edge(START, GATE_NODE)
    g.add_conditional_edges(
        GATE_NODE, route, {"cap_txn": "cap_txn", "prepare_package": "prepare_package", END: END}
    )
    g.add_conditional_edges("cap_txn", after_cap, {"easy_apply": "easy_apply", END: END})
    g.add_edge("easy_apply", END)
    g.add_edge("prepare_package", END)
    return g.compile(checkpointer=checkpointer)
