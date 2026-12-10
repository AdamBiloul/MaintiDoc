"""Parcours documentaire et MCP. La création du ticket appartient à l'écran d'approbation."""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from starlette.concurrency import run_in_threadpool

from maintidoc.mcp_client import inspect_equipment
from maintidoc.rag import abstain
from maintidoc.schemas import ImageQuestion


class State(TypedDict, total=False):
    answer: dict
    clarification: str | None
    observation: str | None
    history: list
    tickets: list
    draft: dict
    message: str


async def investigate(request, user, token, engine, photo):
    equipment = request.equipment_reference

    def document(state):
        if request.image_base64 is not None:
            inputs = request.model_dump(exclude={"prepare_ticket"})
            result = photo.analyze(ImageQuestion(**inputs), user)
            return {"answer": result.documentary_answer.model_dump(), "clarification": result.clarification,
                    "observation": result.observation}
        matches = [d["id"] for d in engine.documents(user) if equipment in d.get("equipment_ids", [])]
        if matches:
            with engine._lock:
                answer = engine.chain.invoke({"question": request.question, "identity": user, "document_ids": matches})
        else:
            answer = abstain("manuel_equipement_absent")
        return {"answer": answer.model_dump()}

    async def retrieve(state):
        return await run_in_threadpool(document, state)

    async def inspect(state):
        history, tickets = await inspect_equipment(token, equipment)
        return {"history": history, "tickets": tickets}

    def prepare(state):
        if state["tickets"]:
            return {"message": "Des tickets sont ouverts. Vérifiez leur contenu avant de proposer un nouveau ticket."}
        description = "Demande du technicien : " + request.question
        if state["answer"]["citations"]:
            for citation in state["answer"]["citations"]:
                description += f"\nSource : {citation['document']}, page {citation['page']}."
        else:
            description += "\nInterprétation documentaire à confirmer."
        if state["history"]:
            description += "\nIntervention consultée : " + state["history"][0]["id"]
        return {"draft": {"equipment_id": equipment, "title": f"Demande de vérification · {equipment}",
                          "description": description}}

    graph = StateGraph(State)
    graph.add_node("documentation", retrieve)
    graph.add_node("consultation_mcp", inspect)
    graph.add_node("brouillon", prepare)
    graph.add_edge(START, "documentation")
    graph.add_edge("documentation", "consultation_mcp")
    graph.add_conditional_edges("consultation_mcp", lambda _: "brouillon" if request.prepare_ticket else END)
    graph.add_edge("brouillon", END)
    return await graph.compile().ainvoke({})
