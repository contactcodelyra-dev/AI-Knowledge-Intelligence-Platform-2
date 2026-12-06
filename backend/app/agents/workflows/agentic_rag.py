from typing import Literal

from langgraph.graph import END, StateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.nodes.rag_nodes import RAGWorkflowNodes
from app.agents.states.rag_state import AgenticRAGState
from app.core.config import get_settings


def route_after_grading(state: AgenticRAGState) -> Literal["context_builder", "query_rewriter", "final_response"]:
    if state.get("is_relevant"):
        return "context_builder"
    max_retries = state.get("max_retries", get_settings().MAX_RETRIEVAL_RETRIES)
    if state.get("retry_count", 0) < max_retries:
        return "query_rewriter"
    return "final_response"


def build_agentic_rag_graph(db: AsyncSession):
    """Build and compile the LangGraph Agentic RAG state machine."""
    nodes = RAGWorkflowNodes(db)
    graph = StateGraph(AgenticRAGState)

    graph.add_node("query_analyzer", nodes.query_analyzer)
    graph.add_node("query_rewriter", nodes.query_rewriter)
    graph.add_node("hybrid_retriever", nodes.hybrid_retriever)
    graph.add_node("document_relevance_grader", nodes.document_relevance_grader)
    graph.add_node("context_builder", nodes.context_builder)
    graph.add_node("answer_generator", nodes.answer_generator)
    graph.add_node("grounding_validator", nodes.grounding_validator)
    graph.add_node("citation_validator", nodes.citation_validator)
    graph.add_node("final_response", nodes.final_response)

    graph.set_entry_point("query_analyzer")
    graph.add_edge("query_analyzer", "query_rewriter")
    graph.add_edge("query_rewriter", "hybrid_retriever")
    graph.add_edge("hybrid_retriever", "document_relevance_grader")

    graph.add_conditional_edges(
        "document_relevance_grader",
        route_after_grading,
        {
            "context_builder": "context_builder",
            "query_rewriter": "query_rewriter",
            "final_response": "final_response",
        },
    )

    graph.add_edge("context_builder", "answer_generator")
    graph.add_edge("answer_generator", "grounding_validator")
    graph.add_edge("grounding_validator", "citation_validator")
    graph.add_edge("citation_validator", "final_response")
    graph.add_edge("final_response", END)

    return graph.compile()
