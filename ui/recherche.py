"""Interface locale : seuls les endpoints FastAPI accèdent au corpus."""
from html import escape
import os
import base64

import httpx
import streamlit as st

base = os.getenv("MAINTIDOC_API_URL", "http://127.0.0.1:8000")
token = st.session_state.access_token
headers = {"X-MaintiDoc-Client": "Streamlit", "Authorization": f"Bearer {token}"} if token else {}
try:
    response = httpx.get(f"{base}/documents", headers=headers, timeout=10)
    response.raise_for_status()
    documents = response.json()

except httpx.HTTPError as error:
    if isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 429:
        st.error("Accès temporairement limité. Réessayez dans une minute.")
    else:
        st.error("API indisponible ou session non autorisée. Vérifiez le démarrage et votre jeton.")
    st.stop()

workspace, library = st.columns([1.55, 1], gap="medium")
with library, st.container(border=True, key="library"):
    st.subheader("Bibliothèque")
    term = st.text_input("Filtrer les manuels", placeholder="Titre, famille ou référence…",
                         key="manual_filter", icon=":material/search:", label_visibility="collapsed").strip().casefold()
    matches = [d for d in documents if term in " ".join(
        str(d.get(field, "")) for field in ("title", "family", "id")).casefold()]
    st.caption(f"{len(matches)} sur {len(documents)} documents accessibles")
    with st.container(height=350, border=False):
        if not matches:
            st.caption("Aucun manuel correspondant.")
        for doc in matches:
            name = escape(doc.get("title") or doc["id"])
            details = escape(str(doc.get("family", "")))
            if doc.get("pages"):
                details += f" · {int(doc['pages'])} p."
            st.html(f'<div class="manual"><span>PDF</span><div><b>{name}</b><small>{details}</small></div></div>')
    st.caption("Le filtre modifie uniquement la liste des manuels.")

with workspace, st.form("question_form"):
    st.subheader("Nouvelle recherche")
    question = st.text_area("Votre question", placeholder="Ex. Que signifie le voyant bleu SYNC sur le banc MD-100 ?",
                            height=115, max_chars=2000, key="search_question")
    explore_figures = st.checkbox("Rechercher des figures et des schémas", key="search_figures")
    with st.expander("Photo et référence de l’équipement", icon=":material/add_a_photo:"):
        image = st.file_uploader("Photo · JPEG ou PNG, 5 Mo maximum", type=["jpg", "jpeg", "png"], key="search_image")
        equipment = st.text_input("Référence exacte de l’équipement", max_chars=120, key="search_equipment",
                                  help="Utilisée pour une recherche avec photo ou avec figures.")
    submitted = st.form_submit_button("Consulter les documents", icon=":material/search:",
                                      type="primary", use_container_width=True)
if submitted:
    if len(question.strip()) < 3:
        st.warning("Saisissez une question d'au moins trois caractères.")
    else:
        try:
            with st.spinner("Recherche documentaire et rédaction de la réponse…"):
                if image is not None and image.size > 5 * 1024 * 1024:
                    st.error("La photographie dépasse 5 Mo.")
                    st.stop()
                if explore_figures:
                    response = httpx.post(f"{base}/search-multimodal", headers=headers, json={
                        "question": question,
                        "image_base64": base64.b64encode(image.getvalue()).decode("ascii") if image is not None else None,
                        "equipment_reference": equipment.strip() or None,
                    }, timeout=600)
                elif image is not None:
                    response = httpx.post(f"{base}/analyze-image", headers=headers, json={
                        "question": question, "image_base64": base64.b64encode(image.getvalue()).decode("ascii"),
                        "equipment_reference": equipment.strip() or None,
                    }, timeout=420)
                else:
                    response = httpx.post(f"{base}/ask", headers=headers, json={"question": question}, timeout=240)
                response.raise_for_status()
            result = response.json()
            if explore_figures:
                st.session_state["references"] = result
                st.session_state.pop("answer", None)
                st.session_state.pop("photo", None)
            else:
                st.session_state.pop("references", None)
                st.session_state["photo"] = result if image is not None else None
                st.session_state["answer"] = result["documentary_answer"] if image is not None else result
        except httpx.HTTPError as error:
            st.session_state.pop("answer", None)
            st.session_state.pop("photo", None)
            st.session_state.pop("references", None)
            status = error.response.status_code if isinstance(error, httpx.HTTPStatusError) else None
            if status == 429:
                st.warning("Limite de recherche atteinte. Réessayez dans une minute.")
            elif status == 409:
                st.error("Les figures doivent être réindexées après la modification du corpus ou des modèles.")
            elif explore_figures:
                st.error("La recherche des figures est indisponible. Vérifiez l'API, les modèles et l'index local.")
            else:
                st.error("La réponse n'a pas pu être obtenue. Vérifiez l'API et Ollama.")
if "answer" in st.session_state:
    answer = st.session_state["answer"]
    photo = st.session_state.get("photo")
    if photo:
        st.subheader("Observation automatique — à confirmer")
        st.caption("Description en anglais ; elle ne constitue pas un diagnostic.")
        st.text(photo["observation"])
        if photo["clarification"]:
            st.info(photo["clarification"])
        st.caption(" ".join(photo["uncertainties"]))
    if answer["status"] == "abstained" and not (photo and photo["clarification"]):
        st.warning(answer["answer"])
    elif answer["status"] == "answered":
        st.subheader("Réponse")
        st.text(answer["answer"])
    st.caption(answer["notice"])
    if answer["citations"]:
        st.subheader("Sources du manuel")
    fetched = set()
    for index, citation in enumerate(answer["citations"]):
        with st.expander(f"[{citation['label']}] {citation['document']} — page {citation['page']} — version {citation['version']}"):
            st.text(citation["quote"])
            document_id = citation["document_id"]
            if document_id not in fetched:
                fetched.add(document_id)
                try:
                    pdf = httpx.get(f"{base}/documents/{document_id}/pdf", headers=headers, timeout=15)
                    pdf.raise_for_status()
                    st.download_button("Télécharger le PDF pour vérifier", pdf.content,
                                       file_name=citation["document"], mime="application/pdf", key=f"pdf_{index}")
                except httpx.HTTPError:
                    st.warning("PDF inaccessible ou modifié depuis l'indexation.")

if "references" in st.session_state:
    references = st.session_state["references"]
    st.subheader("Références à vérifier")
    st.caption(references["notice"])
    if references["figures_index_status"] == "not_indexed":
        st.info("Les figures de ce corpus ne sont pas encore indexées.")
    elif references["figures_index_status"] == "empty":
        st.info("L'extraction n'a trouvé aucune région figurative exploitable dans ce corpus.")
    if not references["pages"]:
        st.info("Aucune correspondance accessible pour cette recherche.")
    for page_index, page in enumerate(references["pages"]):
        with st.expander(f"{page['document']} — page {page['page']} — version {page['version']}"):
            for excerpt in page["text_excerpts"]:
                st.text(excerpt)
            for figure in page["figures"]:
                try:
                    image_response = httpx.get(f"{base}/figures/{figure['figure_id']}/image", headers=headers, timeout=15)
                    image_response.raise_for_status()
                    st.image(image_response.content, caption=f"Région extraite de la page {page['page']}")
                except httpx.HTTPError:
                    st.warning("Figure inaccessible ou index à actualiser.")
            try:
                pdf = httpx.get(f"{base}/documents/{page['document_id']}/pdf", headers=headers, timeout=15)
                pdf.raise_for_status()
                st.download_button("Télécharger le PDF source", pdf.content, file_name=page["document"],
                                   mime="application/pdf", key=f"reference_pdf_{page_index}")
            except httpx.HTTPError:
                st.warning("PDF inaccessible ou modifié depuis l'indexation.")
