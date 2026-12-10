"""Page MCP de l’assistant MaintiDoc."""
import asyncio
import base64
import os

import httpx
import hashlib
from pathlib import Path
import sys

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from maintidoc.maintenance import approve
from maintidoc.mcp_client import inspect_equipment, submit

st.title("Maintenance du banc MD-100")
st.caption("Service MCP local · historique simulé et tickets de démonstration")
local = ROOT / "data/runtime/demo-token.txt"
token = st.sidebar.text_input("Jeton d’accès", type="password",
                              value=local.read_text().strip() if local.exists() else "")
scope = hashlib.sha256(token.encode()).hexdigest()
if st.session_state.get("maintenance_scope") != scope:
    for key in ("inspection", "draft", "approval", "receipt", "observation", "investigation"):
        st.session_state.pop(key, None)
    st.session_state.maintenance_scope = scope
with st.form("investigate"):
    question = st.text_area("Question sur le banc MD-100", max_chars=2000)
    image = st.file_uploader("Photo du panneau (facultatif)", type=["png", "jpg", "jpeg"])
    prepare_ticket = st.checkbox("Proposer un ticket après consultation des tickets ouverts")
    requested = st.form_submit_button("Analyser la demande et consulter l’historique")
if requested:
    for key in ("inspection", "investigation", "draft", "approval", "receipt"):
        st.session_state.pop(key, None)
    if len(question.strip()) < 3 or (image and image.size > 5 * 1024 * 1024):
        st.error("Saisissez une question et utilisez une photo de 5 Mo maximum.")
    else:
        payload = {"question": question.strip(), "equipment_reference": "MD-100", "prepare_ticket": prepare_ticket}
        if image:
            payload["image_base64"] = base64.b64encode(image.getvalue()).decode()
        try:
            with st.spinner("Lecture du manuel et consultation du service MCP…"):
                base = os.getenv("MAINTIDOC_API_URL", "http://127.0.0.1:8000")
                response = httpx.post(f"{base}/maintenance/investigate", json=payload,
                                      headers={"Authorization": f"Bearer {token}"}, timeout=600)
                response.raise_for_status()
                result = response.json()
            st.session_state.investigation = result
            st.session_state.inspection = result["history"], result["tickets"]
            if result.get("draft"):
                st.session_state.draft = result["draft"]
        except httpx.HTTPError:
            st.error("Analyse indisponible. Vérifiez que l’API MaintiDoc et ses services sont démarrés.")
if "investigation" in st.session_state:
    result = st.session_state.investigation
    st.subheader("Réponse documentaire")
    st.text(result["answer"]["answer"])
    for citation in result["answer"]["citations"]:
        st.text(f"{citation['document']} · page {citation['page']} · {citation['quote']}")
    if result.get("observation"):
        st.caption("Observation visuelle automatique à confirmer")
        st.text(result["observation"])
    for key in ("clarification", "message"):
        if result.get(key):
            st.info(result[key])
if st.button("Consulter l’historique et les tickets ouverts"):
    try:
        st.session_state.inspection = asyncio.run(inspect_equipment(token, "MD-100"))
    except Exception:
        st.session_state.pop("inspection", None)
        st.error("Consultation impossible. Vérifiez la session et les droits du technicien.")
if "receipt" in st.session_state:
    st.success(f"Ticket ouvert · nº {st.session_state.receipt}")
if "inspection" not in st.session_state:
    st.stop()
history, tickets = st.session_state.inspection
st.subheader("Interventions précédentes")
st.table(history)
st.subheader("Tickets ouverts lors de la consultation")
if tickets:
    st.table(tickets)
else:
    st.write("Aucun ticket ouvert.")
with st.form("prepare"):
    observation = st.text_area("Observation du technicien", max_chars=3000, key="observation")
    prepared = st.form_submit_button("Préparer le brouillon")
if prepared and observation.strip():
    st.session_state.draft = {"equipment_id": "MD-100", "title": "Contrôle du panneau MD-100",
                              "description": observation.strip() + "\nDernière intervention consultée : " + history[0]["id"]}
    st.session_state.pop("approval", None)
    st.session_state.pop("receipt", None)
if "draft" in st.session_state:
    draft = st.session_state.draft
    st.subheader("Brouillon à valider")
    st.text(draft["equipment_id"] + "\n" + draft["title"] + "\n" + draft["description"])
    if st.button("Approuver ce contenu et créer le ticket", type="primary"):
        try:
            if "approval" not in st.session_state:
                st.session_state.approval = approve(ROOT, token, **draft)
            receipt = asyncio.run(submit(token, draft, st.session_state.approval))
        except Exception:
            st.error("Création non confirmée. Réessayez avec ce brouillon. Si la validation a expiré, préparez-le à nouveau.")
        else:
            st.session_state.receipt = receipt["id"]
            for key in ("approval", "draft", "inspection"):
                st.session_state.pop(key, None)
            st.rerun()
