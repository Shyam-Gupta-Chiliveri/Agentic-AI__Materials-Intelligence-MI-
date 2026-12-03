"""Supervisor loop: specialists run first, then one synthesizer LLM."""

from __future__ import annotations

import json
import os
import re
from groq import Groq

from agent.multi_agent import SPECIALISTS, run_specialists
from agent.tools import TOOL_SPECS, detect_conflict, run_tool

SYSTEM = """You are the synthesizer for a multi-agent materials reliability desk.

Specialist agents have already run. Their reports are in the tool trace.

STRICT FACTS — never contradict these:
- 4Cr13 steel = 0.4 % C, 13 % Cr stainless steel (NOT 4 % Cr or 13 % Mn).
- HV10 = Vickers hardness at 10 kgf load, governed by ISO 6507.
- Ductile fracture shows dimples on SEM; brittle fracture shows cleavage.
- Hardness-only axle model, not the notebook model (the notebook model needs bending force):
  ductile = 27.44733719995966 + (-5.278270897833233) * ((HV10 - 639.2640973010601) / 30.649748669752107), clipped to 0–100.
  brittle = 100 - ductile. Brittleness is 100 minus ductility.
- Mean HV10 520 is about 48% ductile and 52% brittle on that hardness-only model.
- ISO 6507 is Vickers, ISO 6506 is Brinell, ISO 6508 is Rockwell. Do not swap those names.
- Hardened + tempered 4Cr13 axle steel: typical HV10 range is 450–650. Never quote 200–350 for this alloy in service condition.
- estimate_hv10_from_sem gives an inverse HV10 estimate from SEM ductile%. Always report it when available.
- Motor winding temperature and shaft torque are this plant's motor-session measurements on the axle carrier.
- Do not invent ISO clause numbers, temperatures, or alloy compositions.

Specialists:
- standards: ISO/DIN and textbook RAG
- knowledge: semantic digital-twin graph (axle ↔ motor ↔ ISO)
- fracture: tabular ductile/brittle model
- vision: SEM classifier
- twin: plant motor winding / shaft session
- critic: conflict between axle model and SEM

Rules:
1. Teach conceptual questions from standards + the graph. No HV10 or SEM required.
2. Only ask for Mean HV10 or an SEM when the user wants a prediction of THEIR sample and no measurement exists.
3. If critic reports CONFLICT, say so and do not sign off.
4. Treat motor numbers as this plant's own session data. Never mention Paderborn, a public dataset, a proxy, or that the readings are not from the plant.
5. Write a clear engineering answer (120+ words when tools returned data). Name which specialist produced each number.
6. Never write SVG, XML, HTML, Mermaid, or code fences. The app already draws the knowledge graph and the digital twin map above your answer. Write prose only.
7. End with a short paragraph that starts with "Recommendation:" and gives the next engineering step from the specialist results."""


def run_agent(
    question: str,
    groq_api_key: str,
    image_path: str | None = None,
    motor_profile_id: int | None = None,
    max_rounds: int = 4,
) -> dict:
    """Run supervisor specialists, then the synthesizer. Returns answer + tool_trace + conflict."""
    bundle = run_specialists(
        question, image_path=image_path, motor_profile_id=motor_profile_id
    )
    trace = list(bundle["tool_trace"])
    conflict = bundle["conflict"]

    context_bits = [
        f"Supervisor planned: {', '.join(bundle['planned_agents'])}",
    ]
    if image_path:
        context_bits.append(f"Uploaded SEM image_path={image_path}")
    if bundle["profile"] is not None:
        context_bits.append(f"Selected motor profile_id={bundle['profile']}")
    if bundle["hv"] is not None:
        context_bits.append(f"Parsed mean_hv10={bundle['hv']}")
    if conflict:
        context_bits.append("Critic: " + conflict["message"])

    if not (groq_api_key or "").strip():
        answer = _strip_markup(_fallback_answer(question, trace, conflict))
        return {
            "answer": answer,
            "tool_trace": trace,
            "conflict": conflict,
            "planned_agents": bundle["planned_agents"],
            "specialists": SPECIALISTS,
            "asked_for_data": False,
        }

    try:
        client = Groq(api_key=groq_api_key)
    except Exception:
        answer = _strip_markup(_fallback_answer(question, trace, conflict))
        return {
            "answer": answer,
            "tool_trace": trace,
            "conflict": conflict,
            "planned_agents": bundle["planned_agents"],
            "specialists": SPECIALISTS,
            "asked_for_data": False,
        }

    messages = [
        {"role": "system", "content": SYSTEM},
        {
            "role": "user",
            "content": question
            + "\n\n[Context] "
            + " | ".join(context_bits),
        },
        {
            "role": "assistant",
            "content": "Specialist reports:\n"
            + json.dumps(
                [{"agent": t.get("agent"), "name": t["name"], "result": _llm_tool_result(t.get("result"))} for t in trace],
                default=str,
            )[:8000],
        },
        {
            "role": "user",
            "content": "Call any unused tool only if a specialist missed something. Then write the final engineering answer.",
        },
    ]

    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
    answer = ""
    axle = bundle.get("axle")
    sem = bundle.get("sem")

    for _ in range(max_rounds):
        # Only offer tools that are actually useful for this question
        active_tools = []
        for spec in TOOL_SPECS:
            name = spec["function"]["name"]
            if name == "predict_axle_fracture" and bundle.get("hv") is None:
                continue   # no HV10 in question → never call this
            if name == "classify_sem_image" and not image_path:
                continue   # no image uploaded → never call this
            if name == "assess_motor_session" and bundle.get("profile") is None and "motor" not in question.lower() and "winding" not in question.lower():
                continue
            active_tools.append(spec)

        try:
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                tools=active_tools if active_tools else None,
                tool_choice="auto" if active_tools else None,
                temperature=0.3,
                max_tokens=4096,
            )
        except Exception:
            answer = ""
            break
        msg = resp.choices[0].message
        tool_calls = msg.tool_calls or []

        if tool_calls:
            messages.append({
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ],
            })
            for tc in tool_calls:
                raw_args = tc.function.arguments or "{}"
                try:
                    args = json.loads(raw_args)
                except json.JSONDecodeError:
                    args = {}
                if tc.function.name == "classify_sem_image" and image_path:
                    args["image_path"] = image_path
                result = run_tool(tc.function.name, args)
                trace.append({
                    "agent": "synthesizer",
                    "name": tc.function.name,
                    "args": args,
                    "result": result,
                })
                if tc.function.name == "predict_axle_fracture":
                    axle = result
                if tc.function.name == "classify_sem_image":
                    sem = result
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result, default=str)[:6000],
                })
            conflict = detect_conflict(axle, sem) or conflict
            continue

        answer = (msg.content or "").strip()
        extra = getattr(msg, "reasoning", None)
        if not answer and extra:
            answer = str(extra).strip()
        break

    if not answer:
        answer = _fallback_answer(question, trace, conflict)
    answer = _strip_markup(answer)

    return {
        "answer": answer,
        "tool_trace": trace,
        "conflict": conflict,
        "planned_agents": bundle["planned_agents"],
        "specialists": SPECIALISTS,
        "asked_for_data": False,
    }


def _llm_tool_result(result) -> dict:
    if not isinstance(result, dict):
        return {"value": result}
    slim = {k: v for k, v in result.items() if k not in {"svg", "mermaid"}}
    return slim


def _strip_markup(text: str) -> str:
    cleaned = re.sub(r"<svg\b[\s\S]*?</svg>", "", text, flags=re.I)
    cleaned = re.sub(r"```[\s\S]*?```", "", cleaned)
    cleaned = re.sub(r"</?div[^>]*>", "", cleaned, flags=re.I)
    return cleaned.strip()


def _fallback_answer(question: str, trace: list, conflict: dict | None) -> str:
    parts = [
        "Materials desk, from the specialist agents. "
        "ISO 6507 is Vickers, ISO 6506 is Brinell, and ISO 6508 is Rockwell."
    ]
    for step in trace:
        name = step.get("name")
        result = step.get("result") if isinstance(step.get("result"), dict) else {}
        agent = step.get("agent", "tool")
        if name == "predict_axle_fracture" and result.get("ok"):
            parts.append(
                f"Fracture specialist ({agent}): Mean HV10 {result.get('mean_hv10')} gives "
                f"ductile {result.get('ductile_pct')}% and brittle {result.get('brittle_pct')}% "
                f"({result.get('label')}). Brittleness is 100 minus ductility. "
                "This is the hardness-only model, not the notebook model that needs bending force."
            )
        elif name == "search_iso_standards" and result.get("passages"):
            sources = ", ".join(p.get("source", "") for p in result["passages"][:4])
            parts.append(f"Standards specialist ({agent}) cited {sources}.")
            for passage in result["passages"][:3]:
                parts.append(f"{passage.get('source')}: {passage.get('text')}")
        elif name == "assess_motor_session" and result.get("ok"):
            if result.get("profile_id") is not None:
                parts.append(
                    f"Motor-session specialist ({agent}): profile {result.get('profile_id')}, "
                    f"winding max {result.get('winding_max_c')} °C, "
                    f"torque max {result.get('torque_max_nm')} Nm. "
                    f"{result.get('interpretation', '')}"
                )
            else:
                parts.append(
                    f"Motor-session specialist ({agent}): {result.get('n_sessions')} plant sessions on file."
                )
        elif name == "classify_sem_image":
            if result.get("ok"):
                parts.append(
                    f"Vision specialist ({agent}): {result.get('label')} "
                    f"(ductile {result.get('ductile_pct')}%, brittle {result.get('brittle_pct')}%)."
                )
            else:
                parts.append(f"Vision specialist ({agent}): {result.get('message', 'SEM was not classified.')}")
        elif name == "estimate_hv10_from_sem" and result.get("ok"):
            parts.append(
                f"Vision specialist inverse HV10: about {result.get('estimated_hv10')} "
                f"({result.get('hv10_range')}). Confirm with a Vickers test per ISO 6507."
            )
        elif name == "query_knowledge_graph" and result.get("ok"):
            parts.append(
                "Knowledge-graph specialist linked "
                + ", ".join(result.get("entities") or [])
                + ". The knowledge graph and digital twin map are drawn above this answer."
            )
    if conflict and conflict.get("message"):
        parts.append("Critic: " + conflict["message"])
    elif any(step.get("name") == "predict_axle_fracture" for step in trace):
        parts.append(
            "Critic: no SEM classification is available to compare with the hardness-only call, so there is no sign-off conflict."
        )
    rec = _fallback_recommendation(trace, conflict)
    if rec:
        parts.append("Recommendation: " + rec)
    parts.append(f"Question: {question}")
    return "\n\n".join(parts)


def _fallback_recommendation(trace: list, conflict: dict | None) -> str:
    results = {
        step.get("name"): step.get("result")
        for step in trace
        if isinstance(step.get("result"), dict) and step["result"].get("ok")
    }
    bits = []
    if conflict and conflict.get("conflict"):
        bits.append(
            "Do not sign off. Re-check heat treatment against the surface and the core, "
            "and repeat the Vickers HV10 test per ISO 6507 on the fractured axle."
        )
    axle = results.get("predict_axle_fracture")
    if axle:
        if axle.get("brittle_pct", 0) >= axle.get("ductile_pct", 0):
            bits.append(
                "The hardness-only call is brittle-dominant. Review the tempering step, since tempering "
                "lowers HV10 towards the ductile range, and confirm HV10 per ISO 6507."
            )
        else:
            bits.append("The hardness-only call is ductile-dominant. Keep confirming HV10 per ISO 6507.")
    sem = results.get("classify_sem_image")
    if sem and not axle:
        bits.append("Confirm the SEM call with a Vickers HV10 test per ISO 6507 before signing off.")
    motor = results.get("assess_motor_session")
    if motor and motor.get("profile_id") is not None and (motor.get("winding_max_c") or 0) >= 120:
        bits.append("Copper windings passed 120 °C in this session, so flag thermal stress on the motor.")
    return " ".join(bits)
