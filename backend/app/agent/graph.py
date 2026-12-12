from typing import Any, Callable, Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agent.nodes import (
    broaden_search_node,
    make_analyze_market_node,
    make_clarify_node,
    make_fetch_postings_node,
    make_intake_node,
    make_write_brief_node,
    plan_search_node,
)
from app.agent.state import ScoutState
from app.core.config import get_settings
from app.core.llm import get_chat_model


def route_after_intake(state: ScoutState) -> Literal["clarify_node", "plan_search_node"]:
    """Route to HITL clarification when request is ambiguous, else directly to search planning."""
    if not state.get("is_clear", False):
        return "clarify_node"
    return "plan_search_node"


def route_after_fetch(state: ScoutState) -> Literal["broaden_search_node", "analyze_market_node"]:
    """Broaden and retry on sparse postings up to retry_count == 2, then analyze."""
    settings = get_settings()
    deduped_count = len(state.get("deduped_postings") or [])
    retry_count = int(state.get("retry_count") or 0)
    max_retries = min(settings.max_retries, 2)

    if deduped_count < settings.min_postings_threshold and retry_count < max_retries:
        return "broaden_search_node"
    return "analyze_market_node"


def build_scout_graph(
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    llm_factory: Callable[[], BaseChatModel] = get_chat_model,
) -> CompiledStateGraph:
    """Compile the Talent Market Scout LangGraph workflow."""
    graph = StateGraph(ScoutState)

    graph.add_node("intake_node", make_intake_node(llm_factory=llm_factory))
    graph.add_node("clarify_node", make_clarify_node(llm_factory=llm_factory))
    graph.add_node("plan_search_node", plan_search_node)
    graph.add_node("fetch_postings_node", make_fetch_postings_node(llm_factory=llm_factory))
    graph.add_node("broaden_search_node", broaden_search_node)
    graph.add_node("analyze_market_node", make_analyze_market_node(llm_factory=llm_factory))
    graph.add_node("write_brief_node", make_write_brief_node(llm_factory=llm_factory))

    graph.add_edge(START, "intake_node")
    graph.add_conditional_edges(
        "intake_node",
        route_after_intake,
        {
            "clarify_node": "clarify_node",
            "plan_search_node": "plan_search_node",
        },
    )
    graph.add_edge("clarify_node", "plan_search_node")
    graph.add_edge("plan_search_node", "fetch_postings_node")
    graph.add_conditional_edges(
        "fetch_postings_node",
        route_after_fetch,
        {
            "broaden_search_node": "broaden_search_node",
            "analyze_market_node": "analyze_market_node",
        },
    )
    graph.add_edge("broaden_search_node", "fetch_postings_node")
    graph.add_edge("analyze_market_node", "write_brief_node")
    graph.add_edge("write_brief_node", END)

    active_checkpointer = checkpointer if checkpointer is not None else MemorySaver()
    return graph.compile(checkpointer=active_checkpointer)


memory_saver = MemorySaver()
scout_graph = build_scout_graph(checkpointer=memory_saver)
