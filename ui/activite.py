"""Démonstration locale de l'activité RAG multimodale."""
import hashlib
import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from maintidoc.activite import ask, connect, index_pdf

st.title("MaintiDoc · Assistant documentaire")
upload = st.file_uploader("Choisir un manuel PDF", type=["pdf"])
sample = ROOT / "examples/manuel_md100_activite.pdf"
raw = upload.getvalue() if upload else sample.read_bytes()
name = upload.name if upload else sample.name
digest = hashlib.sha256(raw).hexdigest()
st.caption(f"Manuel sélectionné · {name}")
st.download_button("Consulter le PDF source", raw, file_name=name, mime="application/pdf")
if st.button("Indexer le manuel"):
    try:
        with st.spinner("Extraction et indexation des passages, tableaux et figures…"):
            index_pdf(raw)
        st.success("Indexation terminée.")
    except Exception as exc:
        st.error(f"Échec de l’indexation · {exc}")
try:
    with connect() as db:
        exists = db.execute("SELECT to_regclass('activite_passages')").fetchone()[0]
        ready = exists and db.execute("SELECT 1 FROM activite_passages WHERE document=%s LIMIT 1",
                                      (digest,)).fetchone()
except Exception:
    st.error("Connexion PostgreSQL indisponible. Vérifiez le service et son mot de passe.")
    st.stop()
if not ready:
    st.info("Indexez le manuel pour poser une question.")
    st.stop()
history = st.session_state.setdefault(digest, [])
for question, response, evidence in history:
    st.chat_message("user").write(question)
    msg = st.chat_message("assistant")
    msg.write(response)
    for _, page, kind, excerpt in evidence:
        with msg.expander(f"{name} · page {page} · {kind}"):
            st.text(excerpt)
if question := st.chat_input("Posez une question sur ce manuel"):
    try:
        with st.spinner("Recherche des références…"):
            response, evidence = ask(digest, question, [(q, a) for q, a, _ in history])
        history.append((question, response, evidence))
        st.rerun()
    except Exception as exc:
        st.error(f"La recherche a échoué · {exc}")
