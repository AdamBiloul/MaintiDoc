"""Relecture locale des questions et de leurs candidats documentaires."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

import pymupdf
import streamlit as st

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
with sqlite3.connect(DATA / "revues.sqlite3") as db:
    db.execute("""CREATE TABLE IF NOT EXISTS reviews (
        collection TEXT, id TEXT, status TEXT, payload TEXT, PRIMARY KEY(collection,id))""")
    saved = {key: (status, json.loads(body)) for key, status, body in db.execute(
        "SELECT id,status,payload FROM reviews WHERE collection=?", (dataset["collection"],))}
verified = [saved[q["id"]][1] for q in queries if saved.get(q["id"], ("",))[0] == "validée"]
st.caption(f"{len(verified)} questions validées sur {len(queries)}")
reviewer = st.text_input("Nom de la personne qui vérifie")
index = st.selectbox("Question à examiner", range(len(queries)), format_func=lambda i:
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
labels = {}
for i, candidate in enumerate(q["candidates"], 1):
    st.write(f"**Passage {i} · page {candidate['source']['page']}**")
    st.text(candidate["text"])
    cid = candidate["id"]
    labels[cid] = st.radio("Pertinence", [0, 1, 2, 3], horizontal=True,
                           index=q["gold"][cid], key=q["id"] + cid)
approve = st.button("Valider les huit notes")
reject = st.button("Écarter cette question")
if approve or reject:
    if not reviewer.strip():
        st.error("Renseignez le nom du relecteur.")
    elif approve and (None in labels.values() or not any(labels.values()) or
                      (q["split"] == "train" and 0 not in labels.values())):
        st.error("Vérifiez chaque note et la présence d’un passage pertinent. En entraînement, "
                 "il faut également un passage hors sujet. Vous pouvez écarter la question.")
    else:
        entry = dict(q, gold=labels, review={"verified": approve, "reviewer": reviewer.strip(),
                                             "reviewed_at": datetime.now(timezone.utc).isoformat()})
        with sqlite3.connect(DATA / "revues.sqlite3") as db:
            db.execute("INSERT OR REPLACE INTO reviews VALUES (?,?,?,?)",
                       (dataset["collection"], q["id"], "validée" if approve else "écartée",
                        json.dumps(entry, ensure_ascii=False)))
        st.rerun()
if verified:
    st.download_button("Exporter les questions validées",
                       json.dumps(dict(dataset, queries=verified), ensure_ascii=False, indent=2),
                       file_name="metier.json", mime="application/json")
