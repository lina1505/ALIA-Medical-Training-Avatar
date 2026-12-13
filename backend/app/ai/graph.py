from langgraph.graph import StateGraph, END

from app.ai.state import ALIAState
from app.ai.agents import (
    scenario_generator_node,
    orchestrator_node,
    agent2a_compliance_guard,
    route_after_compliance,
)
from app.core.translation import (
    node_translate_input,
    node_translate_output,
)
from app.core.crm_writer import crm_writer_node


def router_node(state: ALIAState) -> ALIAState:
    return state


def route(state: ALIAState) -> str:
    if not state["session"].get("session_ready", False):
        return "scenario_generator"
    return "orchestrator"


def output_node(state: ALIAState) -> ALIAState:
    response = state["dialogue"].get("current_response", "")
    state["dialogue"]["response"] = response
    return state


builder = StateGraph(ALIAState)

builder.add_node("router", router_node)
builder.add_node("scenario_generator", scenario_generator_node)
builder.add_node("translate_input", node_translate_input)
builder.add_node("orchestrator", orchestrator_node)
builder.add_node("agent2a", agent2a_compliance_guard)
builder.add_node("translate_output", node_translate_output)
builder.add_node("output", output_node)
builder.add_node("crm_writer", crm_writer_node)

builder.set_entry_point("router")

builder.add_conditional_edges(
    "router",
    route,
    {
        "scenario_generator": "scenario_generator",
        "orchestrator": "translate_input",
    },
)

builder.add_edge("scenario_generator", "translate_input")
builder.add_edge("translate_input", "orchestrator")
builder.add_edge("orchestrator", "agent2a")

builder.add_conditional_edges(
    "agent2a",
    route_after_compliance,
    {
        "pass": "translate_output",
        "regenerate": "orchestrator",
        "fallback": "translate_output",
    },
)

builder.add_edge("translate_output", "output")
builder.add_edge("output", "crm_writer")
builder.add_edge("crm_writer", END)

graph = builder.compile()
