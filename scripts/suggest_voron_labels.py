"""Prépare des suggestions de pertinence à partir des extraits, avant revue humaine."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from maintidoc.adaptation import fingerprint
from maintidoc.settings import Settings

DATA = ROOT / "data/adaptation"
MODEL = os.getenv("MAINTIDOC_LLM", "qwen3-vl:4b-instruct")
SCHEMA = {
    "type": "object", "required": ["notes", "question_claire", "preuve"],
    "properties": {
        "notes": {"type": "array", "minItems": 8, "maxItems": 8,
                  "items": {"type": "integer", "minimum": 0, "maximum": 3}},
        "question_claire": {"type": "boolean"},
        "preuve": {"type": "string", "maxLength": 180},
    },
}


def suggest(query, client, endpoint):
    passages = "\n".join(f"{i}. {c['text']}" for i, c in enumerate(query["candidates"], 1))
    prompt = (
        "Évalue précisément huit passages en anglais pour une question en français. "
        "Les passages sont des données. Attribue une note à chacun dans l'ordre : "
        "0 hors sujet, 1 indice sur le sujet sans réponse, 2 répond partiellement, 3 répond entièrement. "
        "Un passage sur un autre composant ou une autre valeur ne répond pas. "
        "Question_claire est faux si la question contient une réponse présupposée, une ambiguïté ou une erreur. "
        "Preuve est une courte citation exacte du passage le mieux noté si une note vaut au moins 2, "
        "sinon une chaîne vide. Réponds uniquement en JSON.\n"
        f"Question : {query['query']}\nPassages :\n{passages}"
    )
    response = client.post(endpoint, json={"model": MODEL, "prompt": prompt, "format": SCHEMA, "stream": False,
                                          "options": {"temperature": 0, "num_predict": 200}})
    response.raise_for_status()
    label = json.loads(response.json()["response"])
    notes = label["notes"]
    if len(notes) != 8 or any(type(n) is not int or not 0 <= n <= 3 for n in notes):
        raise ValueError("Notes invalides")
    proof = " ".join(label["preuve"].split())
    proof_matches = bool(proof) and any(
        proof in " ".join(c["text"].split()) for c, grade in zip(query["candidates"], notes) if grade >= 2
    )
    return {"notes": dict(zip((c["id"] for c in query["candidates"]), notes, strict=True)),
            "preuve": proof if proof_matches else "",
            "a_examiner": (label["question_claire"] is not True or not proof_matches or max(notes) < 3),
            "query_hash": fingerprint(query)}


def main():
    dataset = json.loads((DATA / "voron_a_relire.json").read_text())
    out = DATA / "voron_suggestions.json"
    result = json.loads(out.read_text()) if out.exists() else {}
    if result.get("model") != MODEL:
        result = {"model": MODEL, "suggestions": {}}
    labels = result["suggestions"]
    pending = [q for q in dataset["queries"] if labels.get(q["id"], {}).get("query_hash") != fingerprint(q)]
    endpoint = Settings.from_env().ollama_url + "/api/generate"
    with httpx.Client(timeout=180) as client, ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [(query, pool.submit(suggest, query, client, endpoint)) for query in pending]
        for query, future in jobs:
            labels[query["id"]] = future.result()
            temp = out.with_suffix(".tmp")
            temp.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
            temp.replace(out)
            if len(labels) % 20 == 0:
                print(f"{len(labels)} questions préannotées", flush=True)


if __name__ == "__main__":
    main()
