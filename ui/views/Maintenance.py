"""Page MCP de l’assistant MaintiDoc."""
import asyncio
import base64
import os

import httpx
from pathlib import Path
import sys

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from maintidoc.maintenance import approve
from maintidoc.mcp_client import inspect_equipment, submit

token = st.session_state.access_token
work, log = st.columns([1.55, 1], gap="medium")
if not token:
    st.info("Renseignez le jeton technicien dans Session locale.")
    st.stop()
with work, st.form("investigate"):
    st.subheader("Analyse du banc")
    question = st.text_area("Question sur le banc MD-100", placeholder="Décrivez le voyant ou le défaut observé…", max_chars=2000, key="bank_question")
    with st.expander("Joindre une photo", icon=":material/add_a_photo:"):
        image = st.file_uploader("Photo du panneau (facultatif)", type=["png", "jpg", "jpeg"], key="bank_image")
    prepare_ticket = st.checkbox("Proposer un ticket après consultation des tickets ouverts", key="prepare_ticket")
    requested = st.form_submit_button("Analyser et consulter l’historique", type="primary", use_container_width=True)
with log, st.container(border=True, key="library"):
    st.subheader("Journal du banc")
    st.caption("Consultez les interventions et les tickets ouverts du MD-100 sans lancer d’analyse documentaire.")
    inspect_only = st.button("Consulter le journal", icon=":material/history:", use_container_width=True)
    st.divider()
    st.caption("Un brouillon reste en attente jusqu’à votre approbation. Aucun ticket n’est créé pendant l’analyse.")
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
                                      headers={"X-MaintiDoc-Client": "Streamlit", "Authorization": f"Bearer {token}"}, timeout=600)
                response.raise_for_status()
                result = response.json()
            st.session_state.investigation = result
            st.session_state.inspection = result["history"], result["tickets"]
            if result.get("draft"):
                st.session_state.draft = result["draft"]
        except httpx.HTTPError as error:
            if isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 429:
                st.warning("Limite de requêtes atteinte. Réessayez dans une minute.")
            else:
                st.error("Analyse indisponible. Vérifiez votre session et les services MaintiDoc.")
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
if inspect_only:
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
if history:
    st.table(history)
else:
    st.caption("Aucune intervention enregistrée.")
st.subheader("Tickets ouverts lors de la consultation")
if tickets:
    st.table(tickets)
else:
    st.write("Aucun ticket ouvert.")
with st.form("prepare"):
    observation = st.text_area("Observation du technicien", max_chars=3000, key="observation")
    prepared = st.form_submit_button("Préparer le brouillon")
if prepared and observation.strip():
    description = observation.strip()
    if history:
        description += f"\nDernière intervention consultée : {history[0]['id']}"
    st.session_state.draft = {"equipment_id": "MD-100", "title": "Contrôle du panneau MD-100",
                              "description": description}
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
