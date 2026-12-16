"""LangGraph supervisor over the existing specialist functions.

The graph routes with agent.routing and calls the current tool functions.
It does not reimplement the hardness model, the standards cards, or the critic.
"""

from __future__ import annotations

from typing import TypedDict

from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph

from agent.multi_agent import SPECIALISTS
from agent.routing import extract_hv, extract_profile, route_specialists
from agent.tools import detect_conflict, estimate_hv10_from_sem, run_tool

_ORDER = ("standards", "knowledge", "fracture", "vision", "twin", "critic")


class DeskState(TypedDict, total=False):
    question: str
    groq_api_key: str
    image_path: str | None
    motor_profile_id: int | None
    max_rounds: int
    planned_agents: list
    completed: list
    tool_trace: list
    conflict: dict | None
    hv: float | None
    profile: int | None
    axle: dict | None
    sem: dict | None
    motor: dict | None
    knowledge_graph: dict | None
    answer: str
    specialists: dict
    asked_for_data: bool


def _step(agent: str, name: str, args: dict, result: dict) -> dict:
    return {"agent": agent, "name": name, "args": args, "result": result}


def _call(lc_tool, args: dict):
    result = lc_tool.invoke(args)
    return result


@tool
def standards_specialist(query: str, top_k: int = 4) -> dict:
    """Standards specialist: ISO/DIN and textbook retrieval."""
    return run_tool("search_iso_standards", {"query": query, "top_k": top_k})


@tool
def knowledge_specialist(query: str, max_edges: int = 12) -> dict:
    """Knowledge-graph specialist: axle, HV10, ISO, SEM, and motor links."""
    return run_tool("query_knowledge_graph", {"query": query, "max_edges": max_edges})


@tool
def fracture_specialist(mean_hv10: float) -> dict:
    """Fracture specialist: ductile and brittle share from Mean HV10."""
    return run_tool("predict_axle_fracture", {"mean_hv10": mean_hv10})


@tool
def vision_specialist(image_path: str) -> dict:
    """SEM vision specialist: dimple versus cleavage classification."""
    return run_tool("classify_sem_image", {"image_path": image_path})


@tool
def twin_specialist(profile_id: int | None = None) -> dict:
    """Motor-twin specialist: winding temperature and shaft torque for a plant session."""
    args = {} if profile_id is None else {"profile_id": int(profile_id)}
    return run_tool("assess_motor_session", args)


@tool
def critic_specialist(
    axle_brittle_pct: float | None = None,
    sem_brittle_pct: float | None = None,
) -> dict:
    """Critic: compare axle-model brittle share with the SEM brittle share."""
    axle = {"ok": True, "brittle_pct": axle_brittle_pct} if axle_brittle_pct is not None else None
    sem = {"ok": True, "brittle_pct": sem_brittle_pct} if sem_brittle_pct is not None else None
    found = detect_conflict(axle, sem)
    if found is None:
        return {"skipped": True, "conflict": False, "message": "No axle and SEM pair to compare."}
    return found


def _supervisor(state: DeskState) -> dict:
    question = state.get("question") or ""
    image_path = state.get("image_path")
    profile = state.get("motor_profile_id")
    if profile is None:
        profile = extract_profile(question)
    planned = route_specialists(
        question, image_path=image_path, motor_profile_id=profile
    )
    return {
        "planned_agents": planned,
        "hv": extract_hv(question),
        "profile": profile,
        "completed": [],
        "tool_trace": [],
        "conflict": None,
        "axle": None,
        "sem": None,
        "motor": None,
        "knowledge_graph": None,
        "answer": "",
        "specialists": SPECIALISTS,
        "asked_for_data": False,
    }


def _next(state: DeskState) -> str:
    planned = state.get("planned_agents") or []
    done = set(state.get("completed") or [])
    for name in _ORDER:
        if name in planned and name not in done:
            return name
    return "compose"


def _standards(state: DeskState) -> dict:
    question = state.get("question") or ""
    args = {"query": question, "top_k": 4}
    if state.get("hv") is not None:
        args["query"] = f"{question} Vickers hardness HV10 ISO 6507"
    result = _call(standards_specialist, args)
    trace = list(state.get("tool_trace") or [])
    trace.append(_step("standards", "search_iso_standards", args, result))
    return {
        "tool_trace": trace,
        "completed": list(state.get("completed") or []) + ["standards"],
    }


def _knowledge(state: DeskState) -> dict:
    args = {"query": state.get("question") or "", "max_edges": 12}
    result = _call(knowledge_specialist, args)
    trace = list(state.get("tool_trace") or [])
    trace.append(_step("knowledge", "query_knowledge_graph", args, result))
    return {
        "tool_trace": trace,
        "knowledge_graph": result,
        "completed": list(state.get("completed") or []) + ["knowledge"],
    }


def _fracture(state: DeskState) -> dict:
    done = list(state.get("completed") or []) + ["fracture"]
    hv = state.get("hv")
    if hv is None:
        return {"completed": done}
    args = {"mean_hv10": hv}
    result = _call(fracture_specialist, args)
    trace = list(state.get("tool_trace") or [])
    trace.append(_step("fracture", "predict_axle_fracture", args, result))
    return {"tool_trace": trace, "axle": result, "completed": done}


def _vision(state: DeskState) -> dict:
    done = list(state.get("completed") or []) + ["vision"]
    image_path = state.get("image_path")
    if not image_path:
        return {"completed": done}
    args = {"image_path": image_path}
    result = _call(vision_specialist, args)
    trace = list(state.get("tool_trace") or [])
    trace.append(_step("vision", "classify_sem_image", args, result))
    update: dict = {"tool_trace": trace, "sem": result, "completed": done}
    if state.get("hv") is None and result.get("ok") and result.get("ductile_pct") is not None:
        inv_args = {"ductile_pct": result["ductile_pct"]}
        inv = estimate_hv10_from_sem(inv_args["ductile_pct"])
        trace.append(_step("vision", "estimate_hv10_from_sem", inv_args, inv))
        update["tool_trace"] = trace
    return update


def _twin(state: DeskState) -> dict:
    profile = state.get("profile")
    args = {} if profile is None else {"profile_id": int(profile)}
    result = _call(twin_specialist, args)
    trace = list(state.get("tool_trace") or [])
    trace.append(_step("twin", "assess_motor_session", args, result))
    return {
        "tool_trace": trace,
        "motor": result,
        "completed": list(state.get("completed") or []) + ["twin"],
    }


def _critic(state: DeskState) -> dict:
    axle = state.get("axle") if isinstance(state.get("axle"), dict) else None
    sem = state.get("sem") if isinstance(state.get("sem"), dict) else None
    axle_b = axle.get("brittle_pct") if axle and axle.get("ok") else None
    sem_b = sem.get("brittle_pct") if sem and sem.get("ok") else None
    result = _call(
        critic_specialist,
        {"axle_brittle_pct": axle_b, "sem_brittle_pct": sem_b},
    )
    done = list(state.get("completed") or []) + ["critic"]
    if result.get("skipped"):
        return {"conflict": None, "completed": done}
    trace = list(state.get("tool_trace") or [])
    trace.append(_step("critic", "detect_conflict", {}, result))
    return {"tool_trace": trace, "conflict": result, "completed": done}


def _compose(state: DeskState) -> dict:
    from agent.orchestrator import compose_answer

    bundle = {
        "planned_agents": state.get("planned_agents") or [],
        "tool_trace": list(state.get("tool_trace") or []),
        "conflict": state.get("conflict"),
        "hv": state.get("hv"),
        "profile": state.get("profile"),
        "axle": state.get("axle"),
        "sem": state.get("sem"),
        "motor": state.get("motor"),
    }
    answer, trace, conflict = compose_answer(
        state.get("question") or "",
        state.get("groq_api_key") or "",
        bundle,
        image_path=state.get("image_path"),
        max_rounds=int(state.get("max_rounds") or 4),
    )
    return {
        "answer": answer,
        "tool_trace": trace,
        "conflict": conflict,
        "specialists": SPECIALISTS,
        "asked_for_data": False,
    }


def build_desk_graph():
    graph = StateGraph(DeskState)
    graph.add_node("supervisor", _supervisor)
    graph.add_node("standards", _standards)
    graph.add_node("knowledge", _knowledge)
    graph.add_node("fracture", _fracture)
    graph.add_node("vision", _vision)
    graph.add_node("twin", _twin)
    graph.add_node("critic", _critic)
    graph.add_node("compose", _compose)
    routes = {name: name for name in (*_ORDER, "compose")}
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges("supervisor", _next, routes)
    for name in _ORDER:
        graph.add_conditional_edges(name, _next, routes)
    graph.add_edge("compose", END)
    return graph.compile()


desk_graph = build_desk_graph()


def invoke_desk(
    question: str,
    groq_api_key: str = "",
    image_path: str | None = None,
    motor_profile_id: int | None = None,
    max_rounds: int = 4,
) -> dict:
    """Run the desk graph and return the same envelope the orchestrator used to return."""
    state = desk_graph.invoke(
        {
            "question": question,
            "groq_api_key": groq_api_key or "",
            "image_path": image_path,
            "motor_profile_id": motor_profile_id,
            "max_rounds": max_rounds,
        }
    )
    return {
        "answer": state.get("answer") or "",
        "tool_trace": state.get("tool_trace") or [],
        "conflict": state.get("conflict"),
        "planned_agents": state.get("planned_agents") or [],
        "specialists": state.get("specialists") or SPECIALISTS,
        "asked_for_data": False,
        "knowledge_graph": state.get("knowledge_graph"),
        "motor": state.get("motor"),
        "axle": state.get("axle"),
        "sem": state.get("sem"),
    }
