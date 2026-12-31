"""Navigation commune aux postes de consultation et de maintenance."""
import base64
import os
from pathlib import Path

import streamlit as st

UI = Path(__file__).resolve().parent
st.set_page_config(page_title="MaintiDoc", layout="wide", initial_sidebar_state="auto")
search = st.Page("recherche.py", title="Documentation", icon=":material/menu_book:", default=True)
maintenance = st.Page("views/Maintenance.py", title="Maintenance", icon=":material/build:", url_path="Maintenance")
performance = st.Page("views/Performances.py", title="Performances IA",
                      icon=":material/monitoring:", url_path="Performances")
pages = [search, maintenance, performance]
current = st.navigation(pages, position="hidden")
drawing = base64.b64encode((UI / "machine.svg").read_bytes()).decode()
css = (UI / "atelier.css").read_text(encoding="utf-8").replace("MACHINE_SVG", drawing)
st.html(f"<style>{css}</style>")
with st.sidebar:
    st.html('<div class="brand"><i></i>MaintiDoc</div><div class="kicker">Espace technicien</div>')
    for page in pages:
        if current.url_path == page.url_path:
            with st.container(key="nav_active"):
                st.page_link(page)
        else:
            st.page_link(page)
    st.divider()
    with st.popover("Session locale", icon=":material/account_circle:", use_container_width=True):
        local = UI.parent / "data/runtime/demo-token.txt"
        demo = (os.getenv("MAINTIDOC_LOCAL_DEMO") == "1"
                and st.get_option("server.address") == "127.0.0.1"
                and os.getenv("MAINTIDOC_API_URL", "http://127.0.0.1:8000") == "http://127.0.0.1:8000"
                and local.is_file() and not local.is_symlink())
        entered = st.text_input("Jeton d’accès", type="password", key="manual_token")
        if entered and (not entered.isascii() or not entered.isprintable() or " " in entered):
            st.error("Format de jeton invalide.")
            st.stop()
        if demo:
            st.caption("Démonstration locale · laisser vide pour utiliser le compte de démonstration.")
        token = entered or (local.read_text().strip() if demo else "")
        if st.session_state.get("access_token") != token:
            for key in ("resource_history", "answer", "photo", "references", "answer_token", "inspection", "draft",
                        "approval", "receipt", "observation", "investigation", "search_question",
                        "search_image", "search_equipment", "search_figures", "bank_question",
                        "bank_image", "prepare_ticket", "manual_filter"):
                st.session_state.pop(key, None)
        st.session_state.access_token = token
    st.caption("Aucun équipement n’est piloté. Toute création de ticket nécessite une approbation humaine.")

if current.url_path == performance.url_path:
    title = "Performances IA"
    subtitle = "Consultez les résultats des essais, suivez votre activité et comparez les modèles."
elif current.url_path == maintenance.url_path:
    title = "Maintenance"
    subtitle = "Banc MD-100 · Historique simulé et tickets de démonstration"
else:
    title = "Recherche documentaire"
    subtitle = "Retrouvez une procédure, un schéma ou une référence dans vos manuels."
st.html(f'<div class="hero"><div class="kicker">Atelier / {current.title}</div>'
        f'<h1>{title}</h1><p>{subtitle}</p></div>')
current.run()
