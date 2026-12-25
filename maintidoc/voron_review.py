"""Revue documentaire par IA du lot figé, distincte des validations nominatives."""
import csv
from pathlib import Path

from maintidoc.adaptation import fingerprint, verify_source


def read_review(dataset, path, *, root=None):
    decisions = {}
    cache = {}
    queries = dataset["queries"]
    with Path(path).open(encoding="utf-8", newline="") as stream:
        for number, row in enumerate(csv.DictReader(stream), 1):
            if number > len(queries) or row["numero"] != str(number):
                raise ValueError("Numérotation de la revue incohérente.")
            q = queries[number - 1]
            if row["empreinte"] != fingerprint(q) or q["id"] in decisions:
                raise ValueError(f"Question {number} modifiée ou dupliquée.")
            candidates = q["candidates"]
            if root is not None:
                for c in candidates:
                    verify_source(c["source"], c["text"], root, cache)
            grades = row["notes"]
            if row["motif_rejet"]:
                if grades or row["question"] or row["extrait"]:
                    raise ValueError(f"Décision contradictoire pour la question {number}.")
            elif (not row["question"].strip() or len(grades) != len(candidates)
                  or set(grades) - set("0123") or "3" not in grades or "0" not in grades
                  or not row["extrait"] or row["extrait"] != candidates[grades.index("3")]["text"].strip()):
                raise ValueError(f"Notes ou preuve invalides pour la question {number}.")
            decisions[q["id"]] = row
    if len(decisions) != len(queries):
        raise ValueError("Revue incomplète.")
    return decisions


def reviewed_pairs(dataset, decisions):
    # Les scores initiaux concernent la formulation d’origine, pas la question corrigée.
    for q in dataset["queries"]:
        row = decisions[q["id"]]
        if row["motif_rejet"]:
            continue
        for candidate, grade in zip(q["candidates"], row["notes"], strict=True):
            yield {"review_type": "IA", "original_id": q["id"], "split": q["split"],
                   "question": row["question"], "grade": int(grade),
                   "candidate_id": candidate["id"], "text": candidate["text"],
                   "source": candidate["source"]}


def experimental_dataset(dataset, path, root):
    """Conserve les candidats figés et leur ordre de recherche d'origine."""
    decisions = read_review(dataset, path, root=root)
    queries = []
    for query in dataset["queries"]:
        row = decisions[query["id"]]
        if row["motif_rejet"]:
            continue
        gold = {candidate["id"]: int(grade) for candidate, grade in
                zip(query["candidates"], row["notes"], strict=True)}
        queries.append({
            "id": query["id"], "group": query["group"], "split": query["split"],
            "query": row["question"], "candidates": query["candidates"], "gold": gold,
        })
    return {"schema_version": 1, "demo_only": True, "review_type": "IA", "queries": queries}
