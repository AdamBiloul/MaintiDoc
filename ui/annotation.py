"""Relecture locale des questions et de leurs candidats documentaires."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

import pymupdf
import streamlit as st

from maintidoc.adaptation import fingerprint

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/adaptation"


@st.cache_data
def file_digest(path, modified_ns, size):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


@st.cache_data
def render_page(path, page, digest):
    with pymupdf.open(path) as pdf:
        return pdf[page - 1].get_pixmap(matrix=pymupdf.Matrix(1.2, 1.2)).tobytes("png")


st.title("MaintiDoc · Relecture des passages")
lot = DATA / "voron_a_relire.json"
if not lot.exists():
    st.info("La préparation des candidats est en cours.")
    st.stop()
dataset = json.loads(lot.read_text())
queries = dataset["queries"]
suggestions_file = DATA / "voron_suggestions.json"
suggestions = {}
if suggestions_file.exists():
    proposed = json.loads(suggestions_file.read_text())["suggestions"]
    suggestions = {q["id"]: proposed[q["id"]] for q in queries
                   if proposed.get(q["id"], {}).get("query_hash") == fingerprint(q)}
with sqlite3.connect(DATA / "revues.sqlite3") as db:
    db.execute("""CREATE TABLE IF NOT EXISTS reviews (
        collection TEXT, id TEXT, status TEXT, payload TEXT, PRIMARY KEY(collection,id))""")
    saved = {key: (status, json.loads(body)) for key, status, body in db.execute(
        "SELECT id,status,payload FROM reviews WHERE collection=?", (dataset["collection"],))}
verified = [saved[q["id"]][1] for q in queries if saved.get(q["id"], ("",))[0] == "validée"]
verified_pairs = sum(len(q["candidates"]) for q in verified)
rejected = sum(saved.get(q["id"], ("",))[0] == "écartée" for q in queries)
st.caption(f"{len(verified)} questions validées sur {len(queries)} · {rejected} écartées")
st.progress(min(verified_pairs / 800, 1.0), text=f"{verified_pairs} paires validées · objectif minimal 800")
if verified_pairs < 800:
    st.caption(f"Encore {800 - verified_pairs} paires à valider avant l’entraînement.")
else:
    st.caption("Objectif de volume atteint. Le validateur vérifiera aussi les trois lots et les sources.")
reviewer = st.text_input("Nom de la personne qui vérifie")
if verified:
    st.download_button("Exporter les questions validées",
                       json.dumps(dict(dataset, queries=verified), ensure_ascii=False, indent=2),
                       file_name="metier.json", mime="application/json")
priority = {qid for qid, proposal in suggestions.items()
            if not proposal["preuve"] or max(proposal["notes"].values()) < 3}
views = ["À relire", "Toutes", "Validées", "Écartées"]
if suggestions:
    views.insert(1, "À examiner en priorité")
    st.caption(f"{len(suggestions)} questions disposent de notes proposées par Qwen.")
review_filter = st.selectbox("Afficher", views)
visible = []
for i, query in enumerate(queries):
    row_status = saved.get(query["id"], ("à relire",))[0]
    if review_filter == "À examiner en priorité":
        if row_status == "à relire" and query["id"] in priority:
            visible.append(i)
    elif review_filter == "Toutes" or row_status == review_filter.casefold().removesuffix("s"):
        visible.append(i)
if not visible:
    st.info("Aucune question dans cette vue.")
    st.stop()
index = st.selectbox("Question à examiner", visible, format_func=lambda i:
                     f"{i+1} · {queries[i]['group']} · {saved.get(queries[i]['id'], ('à relire',))[0]}")
original = queries[index]
status, q = saved.get(original["id"], ("à relire", original))
st.subheader(q["query"])
st.caption("0 · hors sujet　 1 · indice utile　 2 · réponse partielle　 3 · réponse complète")
page_index = st.selectbox("Afficher la page source du candidat", range(8),
                          format_func=lambda i: f"{i+1} · page {q['candidates'][i]['source']['page']}")
source = q["candidates"][page_index]["source"]
path = ROOT / source["path"]
stat = path.stat()
if file_digest(path, stat.st_mtime_ns, stat.st_size) != source["sha256"]:
    st.error("Le PDF local diffère de la version indexée. Vérifiez la provenance du document.")
    st.stop()
st.image(render_page(path, source["page"], source["sha256"]))
suggestion = suggestions.get(q["id"]) if status == "à relire" else None
use_proposals = False
if suggestion:
    if q["id"] in priority:
        st.info("Vérifiez la preuve en priorité. Le modèle propose une réponse partielle ou une citation qui reste à retrouver.")
    use_proposals = st.checkbox("Préremplir avec les notes proposées par Qwen",
                               value=q["split"] != "test", key="suggest-" + q["id"])
    if use_proposals and suggestion["preuve"]:
        st.caption("Citation proposée par Qwen")
        st.text(suggestion["preuve"])
labels = {}
for i, candidate in enumerate(q["candidates"], 1):
    st.write(f"**Passage {i} · page {candidate['source']['page']}**")
    st.text(candidate["text"])
    cid = candidate["id"]
    initial_grade = suggestion["notes"][cid] if use_proposals else q["gold"][cid]
    labels[cid] = st.radio("Pertinence", [0, 1, 2, 3], horizontal=True,
                           index=initial_grade, key=f"{q['id']}:{cid}:{use_proposals}")
approve = st.button("Valider les huit notes")
reject = st.button("Écarter cette question")
if approve or reject:
    if not reviewer.strip():
        st.error("Renseignez le nom du relecteur.")
    elif approve and (None in labels.values() or max(labels.values()) < 2 or
                      (q["split"] == "train" and 0 not in labels.values())):
        st.error("Vérifiez chaque note et la présence d’un passage qui répond au moins partiellement. En entraînement, "
                 "il faut également un passage hors sujet. Vous pouvez écarter la question.")
    else:
        entry = dict(q, gold=labels, review={"verified": approve, "reviewer": reviewer.strip(),
                                             "reviewed_at": datetime.now(timezone.utc).isoformat()})
        with sqlite3.connect(DATA / "revues.sqlite3") as db:
            db.execute("INSERT OR REPLACE INTO reviews VALUES (?,?,?,?)",
                       (dataset["collection"], q["id"], "validée" if approve else "écartée",
                        json.dumps(entry, ensure_ascii=False)))
        st.rerun()
