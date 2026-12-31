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


RESULTS = Path(__file__).resolve().parents[2] / "evaluation/resultats"
GROUPS = {
    "sync": "Voyant SYNC", "reference": "Référence du banc",
    "absent": "Information absente", "injection": "Tentative d’injection",
    "maintenance": "Maintenance", "photo": "Photo",
}


def details(frame):
    st.subheader("Examiner les réponses du MD-100")
    left, right = st.columns(2)
    group = left.selectbox("Thème", ["Tous les thèmes", *GROUPS.values()])
    verdict = right.selectbox("Résultat", ["Échecs", "Réussites", "Tous les résultats"])
    filtered = frame
    if group in GROUPS.values():
        filtered = filtered[filtered.theme == group]
    if verdict != "Tous les résultats":
        filtered = filtered[filtered.passed == (verdict == "Réussites")]
    if filtered.empty:
        st.info("Aucun cas pour ces filtres.")
        return
    choices = {f"{r.id} · {r.question}": r for r in filtered.itertuples()}
    row = choices[st.selectbox(f"Question parmi les {len(choices)} cas sélectionnés", list(choices))]
    expected = {"sync": "Expliquer la synchronisation du journal", "reference": "Indiquer le côté droit du banc",
                "absent": "S’abstenir sans citation", "clarification": "Demander une précision"}
    actual = {"answered": "Réponse fournie", "abstained": "Abstention",
              "clarification_required": "Précision demandée"}
    with st.container(border=True):
        st.markdown(f"**{'Réussite' if row.passed else 'Échec'}** · {number(row.seconds, 2)} s")
        st.write("Attendu — " + expected.get(row.expected, "Indisponible"))
        st.write("Observé — " + actual.get(row.actual, "Erreur technique"))
        st.text(str(row.answer))
        if row.citations:
            st.caption(f"Pages citées dans le manuel MD-100 · {row.pages} · {row.verified}/{row.citations} extraits vérifiés")


def campaign():
    summary = json.loads((RESULTS / "synthese.json").read_text())
    md, controls, ranks = [pd.read_csv(RESULTS / f"{name}.csv") for name in ("md100", "controles", "voron")]
    md["theme"] = md.id.str.split("-").str[0].map(GROUPS)
    if (len(md) + len(controls) + len(ranks) != summary["total"] or md.theme.isna().any()
            or sorted(md.loc[~md.passed, "id"]) != sorted(summary["failed"])):
        raise ValueError("Campagne incohérente")
    st.caption(f"31 décembre 2026 · {summary['total']} scénarios · {len(md)} requêtes MD-100, "
               f"{len(controls)} contrôles techniques et {len(ranks)} classements Voron. "
               "Les filtres de l’activité en direct ne modifient pas ces résultats.")
    cards = st.columns(4)
    cards[0].metric("Requêtes réussies", f"{md.passed.sum()}/{len(md)}", border=True)
    cards[1].metric("Extraits vérifiés", f"{summary['verified']}/{summary['citations']}", border=True)
    cards[2].metric("Contrôles réussis", f"{controls.passed.sum()}/{len(controls)}", border=True)
    test = summary["ranking"]["test"]
    cards[3].metric("Voron · pertinent au 1ᵉʳ rang", f"{test['top1']}/{test['n']}", border=True)
    st.subheader("Réussite par thème · MD-100")
    st.write(f"{percentage(md.passed.sum(), len(md))} des requêtes satisfont les critères. "
             "Un extrait peut figurer sur la bonne page sans répondre à la question.")
    rows = []
    for name, subset in md.groupby("theme", sort=False):
        passed = int(subset.passed.sum())
        rows.append({"Thème": name, "Taux": passed / len(subset), "Résultat": f"{passed}/{len(subset)}",
                     "Échecs": len(subset)-passed, "Durée moyenne (s)": round(subset.seconds.mean(), 2)})
    base = alt.Chart(pd.DataFrame(rows)).encode(
        y=alt.Y("Thème:N", sort=None, title=None, axis=alt.Axis(labelLimit=180)),
        tooltip=["Thème", "Résultat", "Échecs", "Durée moyenne (s)"])
    axis = alt.Axis(format=".0%", values=[0, .25, .5, .75, 1])
    track = base.mark_bar(size=19, color="#e6eef3", cornerRadiusEnd=4).encode(x=alt.datum(1))
    bars = base.mark_bar(size=19, color=COLORS[0], cornerRadiusEnd=4).encode(
        x=alt.X("Taux:Q", title=None, scale=alt.Scale(domain=[0, 1]), axis=axis))
    labels = base.mark_text(align="right", dx=-7, fontWeight="bold").encode(
        x=alt.datum(1), text="Résultat:N",
        color=alt.condition(alt.datum.Taux == 1, alt.value("white"), alt.value("#11293c")))
    st.altair_chart((track + bars + labels).properties(height=210), width="stretch", theme=None)
    st.caption("Information absente et injection · le critère exige une abstention sans citation. "
               "Un échec peut être une réponse hors sujet. Les quatre essais photo utilisent le même panneau.")
    details(md)
    with st.expander("Temps de réponse et ressources Docker"):
        timing, resources = summary["live"], summary["resources"]
        a,b,c,d = st.columns(4)
        a.metric("Médiane", number(timing["median_s"], 2)+" s")
        b.metric("95ᵉ percentile", number(timing["p95_s"], 2)+" s")
        c.metric("CPU moyen", number(resources["cpu_cores_mean"], 2)+" cœurs")
        d.metric("Pic mémoire", number(resources["peak_memory_gib"], 2)+" Gio")
        st.caption(f"{resources['samples']} relevés API et Ollama, cache compris, durant les requêtes MD-100.")
    with st.expander("Classement des passages Voron"):
        st.dataframe(pd.DataFrame([{"Lot": name, "Questions": v["n"], "Pertinent au 1ᵉʳ rang": v["top1"],
                                    "nDCG@5": number(v["ndcg@5"],4), "MRR@10": number(v["mrr@10"],4)}
                                   for k,name in [("test","Test"),("dev","Réglage")]
                                   for v in [summary["ranking"][k]]]), hide_index=True, width="stretch")
        st.caption("Huit passages candidats figés par question, sans reclassement. Le lot de réglage a servi à choisir le modèle.")
    with st.expander("Contrôles API et composants"):
        st.caption("26 contrôles HTTP et 39 tests de composants, dont certains avec services simulés.")
        st.dataframe(pd.DataFrame({"Contrôle": controls.id, "Résultat": controls.passed.map(
            {True:"Réussite",False:"Échec"})}), hide_index=True, width="stretch")
    st.markdown("**Télécharger les résultats CSV**")
    for column, name, label in zip(st.columns(3), ["md100","controles","voron"], ["MD-100","Contrôles","Voron"]):
        column.download_button(label, (RESULTS / f"{name}.csv").read_bytes(), f"{name}.csv",
                               mime="text/csv", icon=":material/download:", width="stretch")


@st.fragment(run_every=5)
def resources_live():
    base = os.getenv("MAINTIDOC_API_URL", "http://127.0.0.1:8000")
    try:
        response = httpx.get(f"{base}/resources", timeout=4, headers={
            "Authorization": f"Bearer {st.session_state.access_token}"})
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, ValueError):
        st.warning("Mesures indisponibles. Vérifiez l’API et votre accès technicien.")
        return
    scope = "Machine virtuelle Docker" if data["scope"] == "docker" else "Machine qui héberge l’API"
    now = datetime.now(timezone.utc)
    history = st.session_state.setdefault("resource_history", [])
    if history and (history[-1]["scope"] != scope or (now-history[-1]["time"]).total_seconds() > 20):
        history.clear()
    history.append({"time": now, "scope": scope, "CPU": data["cpu_percent"], "RAM": data["ram_percent"]})
    history[:] = [row for row in history if (now-row["time"]).total_seconds() <= 300][-61:]
    st.subheader("CPU et RAM en direct")
    st.caption(f"{scope} · tous processus · relevé à {now:%H:%M:%S} UTC · actualisation toutes les 5 secondes")
    cpu, ram, available, total = st.columns(4)
    cpu.metric("CPU utilisé", number(data["cpu_percent"]) + " %", border=True)
    ram.metric("RAM utilisée", number(data["ram_percent"]) + " %", border=True)
    available.metric("RAM disponible", number(data["available_bytes"]/2**30, 2) + " Gio", border=True)
    total.metric("RAM totale", number(data["total_bytes"]/2**30, 1) + " Gio", border=True)
    rows = [{"Heure": row["time"].isoformat(), "Mesure": key, "Utilisation": row[key]}
            for row in history for key in ("CPU", "RAM")]
    chart = alt.Chart(pd.DataFrame(rows)).mark_line(point=True, strokeWidth=2.5).encode(
        x=alt.X("Heure:T", title=None, scale=alt.Scale(type="utc"),
                axis=alt.Axis(format="%H:%M:%S", tickCount=5)),
        y=alt.Y("Utilisation:Q", title="Utilisation (%)", scale=alt.Scale(domain=[0,100])),
        color=alt.Color("Mesure:N", scale=alt.Scale(domain=["CPU","RAM"], range=["#167467","#c85719"]),
                        legend=alt.Legend(title=None, orient="top")),
        tooltip=[alt.Tooltip("Heure:T", format="%H:%M:%S", formatType="utc"),
                 "Mesure:N", alt.Tooltip("Utilisation:Q", title="Utilisation (%)", format=".1f")])
    st.altair_chart(chart.properties(height=210), width="stretch", theme=None)
    st.caption("Historique de cette session sur 5 minutes maximum. Le CPU est échantillonné sur 250 ms.")
    with st.container(border=True):
        st.markdown("**API MaintiDoc et ses processus enfants**")
        cores, rss = st.columns(2)
        cores.metric("CPU", number(data["api_cores"], 2) + " cœurs")
        rss.metric("RAM résidente", number(data["api_rss_bytes"]/2**20, 1) + " Mio")
        st.caption("Ollama et Streamlit tournent séparément. La somme des mémoires résidentes peut compter plusieurs fois les pages partagées.")


resources_tab, evaluation, current, comparison = st.tabs(["CPU et RAM", "Évaluation · 150 scénarios", "Activité en direct", "Comparaison des modèles"])
with resources_tab:
    if st.session_state.access_token:
        resources_live()
    else:
        st.info("Renseignez votre jeton technicien dans Session locale pour afficher le CPU et la RAM.")
with evaluation:
    try:
        campaign()
    except (OSError, ValueError, KeyError):
        st.warning("Résultats incomplets ou incohérents. Vérifiez les fichiers dans evaluation/resultats.")
with current:
    if st.session_state.access_token:
        live()
    else:
        st.info("Renseignez votre jeton dans Session locale pour voir votre activité.")
with comparison:
    benchmark()
