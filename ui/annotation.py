"""Relecture locale des questions et de leurs candidats documentaires."""
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from html import escape
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

import pymupdf
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from maintidoc.adaptation import fingerprint
from maintidoc.reading_aid import cache_path, generate_aid
from maintidoc.settings import Settings
from maintidoc.voron_review import read_review, reviewed_pairs
DATA = ROOT / "data/adaptation"


@st.cache_data
def file_digest(path, modified_ns, size):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


@st.cache_data
def render_page(path, page, digest):
    with pymupdf.open(path) as pdf:
        return pdf[page - 1].get_pixmap(matrix=pymupdf.Matrix(1.2, 1.2)).tobytes("png")


@st.cache_resource
def translation_worker():
    return ThreadPoolExecutor(max_workers=1)


@st.fragment(run_every=2)
def translation_progress(job):
    if not job.done():
        st.info("Traduction des huit passages en cours sur ce Mac… Tu peux déjà lire les originaux.")
    elif job.exception():
        st.warning("Traduction indisponible. Vérifie que le modèle Ollama local est lancé.")
        if st.button("Réessayer la traduction"):
            st.session_state.pop("translation_job", None)
            st.rerun()
    else:
        st.rerun()


def reading_aid(query, grades):
    path = cache_path(DATA, query, grades)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    previous = st.session_state.get("translation_job")
    if not previous or previous[0] != path:
        if previous:
            previous[1].cancel()
        endpoint = Settings.from_env().ollama_url.rstrip("/") + "/api/generate"
        job = translation_worker().submit(generate_aid, query, grades, path, endpoint)
        st.session_state.translation_job = (path, job)
    translation_progress(st.session_state.translation_job[1])
    return None


def show_translation(row, explain):
    text = escape(row["traduction"])
    if explain and row["citation"]:
        quote = escape(row["citation"])
        text = text.replace(quote, f'<mark style="background:#ffdfb6;color:#11293c">{quote}</mark>', 1)
    st.html(f'<p lang="fr" style="line-height:1.65">{text}</p>')


st.title("MaintiDoc · Relecture des passages")
lot = DATA / "voron_a_relire.json"
if not lot.exists():
    st.info("La préparation des candidats est en cours.")
    st.stop()
dataset = json.loads(lot.read_text())
queries = dataset["queries"]
review_file = DATA / "voron_revue_ia.csv"
if review_file.exists():
    try:
        decisions = read_review(dataset, review_file)
    except (ValueError, KeyError, TypeError) as exc:
        st.warning(f"Revue IA indisponible · {exc}")
    else:
        retained = [i for i, q in enumerate(queries) if decisions[q["id"]]["notes"]]
        excluded = [i for i, q in enumerate(queries) if decisions[q["id"]]["motif_rejet"]]
        st.info(f"Revue IA · {len(retained)} questions retenues · {len(excluded)} écartées. "
                "Les validations humaines sont comptées séparément.")
        with st.expander("Consulter les corrections et les motifs de rejet"):
            choice = st.selectbox("Décision de l’IA", ["Retenues", "Écartées"])
            indices = retained if choice == "Retenues" else excluded
            if indices:
                number = st.selectbox("Question du lot original", indices, format_func=lambda i: str(i + 1))
                item = queries[number]
                decision = decisions[item["id"]]
                st.caption(item["query"])
                if decision["motif_rejet"]:
                    st.write(decision["motif_rejet"])
                else:
                    st.write(decision["question"])
                    source = item["candidates"][decision["notes"].index("3")]["source"]
                    st.caption(f"{Path(source['path']).name} · page {source['page']}")
                    st.text(decision["extrait"])
                    st.write("Notes proposées dans l’ordre des passages", list(map(int, decision["notes"])))
            pairs = list(reviewed_pairs(dataset, decisions))
            st.download_button(f"Exporter les {len(pairs)} paires annotées par IA",
                               json.dumps(pairs, ensure_ascii=False, indent=2),
                               file_name="voron_paires_ia.json", mime="application/json")
        st.subheader("Relecture humaine du lot original")
suggestions_file = DATA / "voron_suggestions.json"
suggestions = {}
if suggestions_file.exists():
    proposed = json.loads(suggestions_file.read_text())["suggestions"]
    suggestions = {q["id"]: proposed[q["id"]] for q in queries
                   if proposed.get(q["id"], {}).get("query_hash") == fingerprint(q)}
with sqlite3.connect(DATA / "revues.sqlite3") as db:
    db.execute("""CREATE TABLE IF NOT EXISTS reviews (
        collection TEXT, id TEXT, status TEXT, payload TEXT, PRIMARY KEY(collection,id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS review_drafts (
        collection TEXT, query_hash TEXT, reviewer TEXT, payload TEXT,
        PRIMARY KEY(collection, query_hash, reviewer))""")
    saved = {key: (status, json.loads(body)) for key, status, body in db.execute(
        "SELECT id,status,payload FROM reviews WHERE collection=?", (dataset["collection"],))}
# Une même référence peut être réutilisée après une nouvelle extraction.
for query in queries:
    previous = saved.get(query["id"])
    if previous:
        reviewed = previous[1]
        if any(reviewed.get(key) != query.get(key) for key in ("query", "candidates", "split", "group")):
            del saved[query["id"]]
            st.warning(f"Question {query['id']} modifiée depuis la dernière revue. Nouvelle lecture requise.")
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
draft_key = (dataset["collection"], fingerprint(original), reviewer.strip())
draft = {}
if reviewer.strip() and status == "à relire":
    with sqlite3.connect(DATA / "revues.sqlite3") as db:
        row = db.execute("SELECT payload FROM review_drafts WHERE collection=? AND query_hash=? AND reviewer=?",
                         draft_key).fetchone()
        if row:
            draft = json.loads(row[0])


def save_grade(cid, widget_key):
    # Seules les modifications explicites sont enregistrées comme brouillon.
    with sqlite3.connect(DATA / "revues.sqlite3") as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT payload FROM review_drafts WHERE collection=? AND query_hash=? AND reviewer=?",
                         draft_key).fetchone()
        grades = json.loads(row[0]) if row else {}
        grades[cid] = st.session_state[widget_key]
        db.execute("INSERT OR REPLACE INTO review_drafts VALUES (?,?,?,?)",
                   (*draft_key, json.dumps(grades)))


st.subheader(q["query"])
if status == "à relire":
    if reviewer.strip():
        st.caption(f"Brouillon local · {len(draft)} notes saisies sur 8. Seule la validation compte pour l’entraînement.")
    else:
        st.caption("Renseigne ton nom avant de noter pour retrouver tes corrections après fermeture.")
st.caption("0 · hors sujet　 1 · indice utile　 2 · réponse partielle　 3 · réponse complète")
page_index = st.selectbox("Afficher la page source du candidat", range(8),
                          format_func=lambda i: f"{i+1} · page {q['candidates'][i]['source']['page']}")
source = q["candidates"][page_index]["source"]
path = ROOT / source["path"]
if not path.is_file():
    st.error(f"Manuel introuvable : {source['path']}. Installez les PDF Voron avant la validation.")
    st.stop()
stat = path.stat()
if file_digest(path, stat.st_mtime_ns, stat.st_size) != source["sha256"]:
    st.error("Le PDF local diffère de la version indexée. Vérifiez la provenance du document.")
    st.stop()
with st.expander("Consulter la page du manuel en anglais"):
    st.image(render_page(path, source["page"], source["sha256"]))
suggestion = suggestions.get(q["id"]) if status == "à relire" else None
use_proposals = False
if suggestion:
    if q["id"] in priority:
        st.info("Vérifiez la preuve en priorité. Le modèle propose une réponse partielle ou une citation qui reste à retrouver.")
    use_proposals = st.checkbox("Préremplir avec les notes proposées par Qwen",
                               value=q["split"] != "test", key="suggest-" + q["id"])
aid = None
proposal = suggestions.get(original["id"])
if proposal and st.checkbox("Traduire les passages en français", value=review_file.exists()):
    grades = [proposal["notes"][c["id"]] for c in original["candidates"]]
    aid = reading_aid(original, grades)
    if aid:
        st.caption("Traduction automatique · En cas de doute, vérifie le texte anglais et le schéma.")
        if use_proposals:
            st.markdown("**Réponse proposée par l’IA**")
            st.text(aid["reponse"])
labels = {}
for i, candidate in enumerate(q["candidates"], 1):
    st.write(f"**Passage {i} · page {candidate['source']['page']}**")
    if aid:
        row = aid["passages"][i - 1]
        show_translation(row, use_proposals)
        if use_proposals:
            st.caption(f"Note proposée · {grades[i - 1]}/3")
            st.text(row["motif"])
        with st.expander(f"Original anglais · passage {i}"):
            st.text(candidate["text"])
    else:
        st.text(candidate["text"])
    cid = candidate["id"]
    initial_grade = suggestion["notes"][cid] if use_proposals else q["gold"][cid]
    widget_key = f"{fingerprint(draft_key)}:{cid}:{use_proposals}:{status}"
    autosave = bool(reviewer.strip()) and status == "à relire"
    labels[cid] = st.radio("Pertinence", [0, 1, 2, 3], horizontal=True,
                           index=draft.get(cid, initial_grade), key=widget_key,
                           on_change=save_grade if autosave else None, args=(cid, widget_key))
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
            db.execute("DELETE FROM review_drafts WHERE collection=? AND query_hash=? AND reviewer=?", draft_key)
            db.execute("INSERT OR REPLACE INTO reviews VALUES (?,?,?,?)",
                       (dataset["collection"], q["id"], "validée" if approve else "écartée",
                        json.dumps(entry, ensure_ascii=False)))
        st.rerun()
