"""Navigation commune aux postes de consultation et de maintenance."""
import base64
from pathlib import Path

import streamlit as st

UI = Path(__file__).resolve().parent
st.set_page_config(page_title="MaintiDoc", layout="wide", initial_sidebar_state="auto")
search = st.Page("recherche.py", title="Documentation", icon=":material/menu_book:", default=True)
maintenance = st.Page("pages/Maintenance.py", title="Maintenance", icon=":material/build:", url_path="Maintenance")
current = st.navigation([search, maintenance], position="hidden")
drawing = base64.b64encode((UI / "machine.svg").read_bytes()).decode()
css = (UI / "atelier.css").read_text(encoding="utf-8").replace("MACHINE_SVG", drawing)
st.html(f"<style>{css}</style>")
with st.sidebar:
    st.html('<div class="brand"><i></i>MaintiDoc</div><div class="kicker">Espace technicien</div>')
    st.page_link(search)
    st.page_link(maintenance)
    st.divider()
    with st.popover("Session locale", icon=":material/account_circle:", use_container_width=True):
        local = UI.parent / "data/runtime/demo-token.txt"
        st.text_input("Jeton d’accès", type="password", key="access_token",
                      value=local.read_text().strip() if local.exists() else "")
        st.caption("Le jeton prérempli est réservé à la démonstration locale.")
    st.caption("Aucun équipement n’est piloté. Toute création de ticket nécessite une approbation humaine.")

if current.url_path == maintenance.url_path:
    title = "Maintenance"
    subtitle = "Banc MD-100 · Historique simulé et tickets de démonstration"
else:
    title = "Recherche documentaire"
    subtitle = "Retrouvez une procédure, un schéma ou une référence dans vos manuels."
st.html(f'<div class="hero"><div class="kicker">Atelier / {current.title}</div>'
        f'<h1>{title}</h1><p>{subtitle}</p></div>')
current.run()
