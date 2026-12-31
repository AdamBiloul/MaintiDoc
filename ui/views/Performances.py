"""Performances des requêtes du compte et évaluation hors ligne sur Voron."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path

import altair as alt
import httpx
import pandas as pd
import streamlit as st

OUTCOMES = {
    "sourced": "Réponse sourcée", "abstained": "Abstention", "matches": "Figures trouvées",
    "empty": "Aucun résultat", "error": "Erreur technique",
}
ROUTES = {"/ask": "Documentation", "/analyze-image": "Analyse photo",
          "/search-multimodal": "Figures", "/maintenance/investigate": "Maintenance"}
PERIODS = {"24 heures": 1, "7 jours": 7, "30 jours": 30}
COLORS = ["#167467", "#e98644", "#35688b", "#8498aa", "#b73b47"]


def number(value, decimals=1):
    return f"{value:.{decimals}f}".replace(".", ",")


def percentage(count, total):
    return number(100 * count / total) + " %" if total else "—"


def activity(groups, bucket, now, days):
    counts = {(row["slot"], row["outcome"]): row["n"] for row in groups}
    rows = []
    slots = range((now - days * 86400) // bucket, now // bucket + 1)
    for slot in slots:
        stamp = datetime.fromtimestamp(slot * bucket, timezone.utc)
        label = stamp.strftime("%d/%m %Hh" if days == 1 else "%d/%m")
        for key, name in OUTCOMES.items():
            rows.append({"Période": label, "Résultat": name, "Demandes": counts.get((slot, key), 0)})
    mode = st.radio("Affichage", ["Volume", "Temps de réponse"], horizontal=True,
                    label_visibility="collapsed")
    if mode == "Temps de réponse":
        timings = []
        for slot in slots:
            for photo in (0, 1):
                events = [r for r in groups if r["slot"] == slot and r["photo"] == photo
                          and r["outcome"] != "error"]
                if events:
                    count = sum(r["n"] for r in events)
                    mean = sum(r["ms"] for r in events) / count / 1000
                    timings.append({"Date": datetime.fromtimestamp(slot * bucket, timezone.utc).isoformat(),
                                    "Format": "Image" if photo else "Texte",
                                    "Secondes": round(mean, 2), "Demandes": count})
        if not timings:
            st.info("Aucune durée hors erreurs sur cette période.")
            return
        chart = alt.Chart(pd.DataFrame(timings)).mark_line(point=True).encode(
            x=alt.X("Date:T", title=None, scale=alt.Scale(type="utc"), axis=alt.Axis(format="%d/%m %Hh" if days == 1 else "%d/%m")),
            y=alt.Y("Secondes:Q", title="Secondes"),
            color=alt.Color("Format:N", scale=alt.Scale(domain=["Texte", "Image"], range=["#264359", "#e67632"]),
                            legend=alt.Legend(title=None, orient="bottom")),
            tooltip=["Date:T", "Format", "Secondes", "Demandes"],
        ).properties(height=165)
        st.altair_chart(chart, width="stretch", theme=None)
        return
    chart = alt.Chart(pd.DataFrame(rows)).mark_bar(size=15 if days == 7 else 8).encode(
        x=alt.X("Période:N", sort=None, title=None, axis=alt.Axis(labelAngle=-45, labelOverlap=True)),
        y=alt.Y("sum(Demandes):Q", title=None, axis=alt.Axis(tickMinStep=1)),
        color=alt.Color("Résultat:N", scale=alt.Scale(domain=list(OUTCOMES.values()), range=COLORS),
                        legend=alt.Legend(title=None, orient="bottom", columns=2)),
        tooltip=["Période", "Résultat", "Demandes"],
    ).properties(height=165)
    st.altair_chart(chart, width="stretch", theme=None)


def speed(groups):
    for photo, label in [(0, "Texte"), (1, "Avec image")]:
        rows = [r for r in groups if r["photo"] == photo and r["outcome"] != "error"]
        count = sum(r["n"] for r in rows)
        duration = sum(r["ms"] for r in rows) / 1000
        st.metric(label, number(duration / count, 2) + " s" if count else "—")
        st.caption(f"{count} demande{'s' if count != 1 else ''} hors erreurs")


def show_metrics(data, days):
    groups = data["groups"]
    counts = {key: sum(row["n"] for row in groups if row["outcome"] == key) for key in OUTCOMES}
    total = sum(counts.values())
    answers = counts["sourced"] + counts["abstained"]
    successful = total - counts["error"]
    seconds = sum(r["ms"] for r in groups if r["outcome"] != "error") / 1000
    images = sum(r["n"] for r in groups if r["photo"])
    with st.container(key="indicators"):
        cards = st.columns(4)
    cards[0].metric("Demandes", total, border=True)
    cards[1].metric("Temps moyen", number(seconds / successful, 2) + " s" if successful else "—",
                    help="Du début de la requête API à sa réponse, hors erreurs et transport Telegram.", border=True)
    cards[2].metric("Réponses sourcées", percentage(counts["sourced"], answers), border=True)
    cards[3].metric("Abstentions", percentage(counts["abstained"], answers), border=True)
    st.caption(f"Images : {images} · Erreurs techniques : {counts['error']} · "
               f"Questions documentaires : {answers}, demandes de précision incluses. "
               "Les taux excluent les recherches de figures et les erreurs. Une source ne garantit pas l’exactitude.")
    if not total:
        st.info("Aucune demande sur cette période pour ce canal. Posez une question dans Documentation ou Maintenance.")
        return
    left, right = st.columns([2, 1])
    with left.container(border=True, key="activity"):
        st.subheader("Évolution des demandes")
        activity(groups, data["bucket"], data["as_of"], days)
    with right.container(border=True, key="formats"):
        st.subheader("Temps moyen par format")
        speed(groups)
    with st.expander("Dernières demandes · jusqu’à 15 résultats"):
        rows = [{"Date": datetime.fromtimestamp(r["finished"], timezone.utc).strftime("%d/%m %H:%M:%S"),
                 "Canal": r["channel"], "Service": ROUTES[r["route"]],
                 "Format": "Image" if r["photo"] else "Texte", "Résultat": OUTCOMES[r["outcome"]],
                 "Durée (s)": r["elapsed_ms"] / 1000, "HTTP": str(r["status"])}
                for r in data["recent"]]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


@st.fragment(run_every=10)
def live():
    period, source, refresh = st.columns([2, 2, 1], vertical_alignment="bottom")
    days = PERIODS[period.selectbox("Période", list(PERIODS), index=1)]
    channel = source.selectbox("Canal", ["Tous", "Streamlit", "Telegram", "API"])
    refresh.button("Actualiser", icon=":material/refresh:", width="stretch")
    params = {"days": days}
    if channel != "Tous":
        params["channel"] = channel
    base = os.getenv("MAINTIDOC_API_URL", "http://127.0.0.1:8000")
    try:
        response = httpx.get(f"{base}/metrics", params=params, timeout=5,
                             headers={"Authorization": f"Bearer {st.session_state.access_token}"})
        response.raise_for_status()
    except httpx.HTTPError as error:
        if isinstance(error, httpx.HTTPStatusError) and error.response.status_code == 401:
            st.warning("Vérifiez votre jeton dans Session locale.")
        else:
            st.warning("Les mesures sont indisponibles. Vérifiez que l’API MaintiDoc est à jour et démarrée.")
        return
    data = response.json()
    show_metrics(data, days)
    stamp = datetime.fromtimestamp(data["as_of"], timezone.utc).strftime("%H:%M:%S")
    st.caption(f"Actualisé à {stamp} · mise à jour toutes les 10 secondes · heures UTC")


def benchmark():
    report = json.loads((Path(__file__).parents[1] / "voron_metrics.json").read_text())
    names = {"sans_reranker": "Recherche vectorielle", "initial": "Reranker initial", "adapte": "Reranker adapté"}
    with st.container(border=True, key="benchmark"):
        st.subheader("Évaluation du classement · Voron")
        st.caption(f"Essai du {report['date']} · {report['pairs']} paires validées · "
                   f"{report['questions']} questions de test · indépendant des filtres d’activité")
        metric = st.radio("Indicateur", ["nDCG@5", "MRR@10"], horizontal=True, label_visibility="collapsed")
        rows = [{"Méthode": names[key], "Score": scores[metric.lower()],
                 "Valeur": number(scores[metric.lower()], 4)} for key, scores in report["means"].items()]
        base = alt.Chart(pd.DataFrame(rows)).encode(
            y=alt.Y("Méthode:N", sort=list(names.values()), title=None, axis=alt.Axis(labelLimit=160)),
            x=alt.X("Score:Q", scale=alt.Scale(domain=[0, 1]), title=None),
            tooltip=["Méthode", "Valeur"])
        bars = base.mark_bar(size=19, cornerRadiusEnd=3).encode(
            color=alt.Color("Méthode:N", legend=None, scale=alt.Scale(
                domain=list(names.values()), range=["#167467", "#264359", "#ec8542"])))
        labels = base.mark_text(align="right", dx=-6, fontSize=12, fontWeight="bold").encode(
            text="Valeur:N", color=alt.condition(alt.datum["Méthode"] == "Reranker adapté",
                                                 alt.value("#11293c"), alt.value("white")))
        st.altair_chart((bars + labels).properties(height=115), width="stretch", theme=None)
        st.caption("Le nDCG@5 mesure la pertinence et l’ordre des cinq premiers passages." if metric == "nDCG@5"
                   else "Le MRR@10 mesure le rang du premier passage pertinent parmi les dix premiers.")
        st.write("La recherche vectorielle seule obtient le meilleur score sur ce lot. "
                 "L’entraînement du reranker n’a pas amélioré son score initial.")


if st.session_state.access_token:
    live()
else:
    st.info("Renseignez votre jeton dans Session locale pour voir votre activité.")
benchmark()
