"""Recette de l'index étendu, avec les vrais embeddings BGE-M3."""
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sys

import pymupdf
from qdrant_client import QdrantClient, models

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from maintidoc.embeddings import BGE

CASES = [
    ("Voron printer periodic maintenance check for cracks in printed parts", "fdm-maintenance"),
    ("MPCNC squaring the gantry rails, check and compare both Truck pairs", "cnc-docs-mpcnc-squaring"),
]


def main():
    state = json.loads((ROOT / "data/index_v1.json").read_text())
    docs = {d["id"]: d for d in state["documents"]}
    families = Counter(d["family"] for d in docs.values() if d["id"] != "md100-demo")
    if not 30 <= sum(families.values()) <= 50 or len(families) != 2:
        raise ValueError(f"Couverture documentaire insuffisante : {families}")
    digests = set()
    for document in docs.values():
        path = ROOT / document["path"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != document["sha256"] or digest in digests or not document["authorized"]:
            raise ValueError(f"Source modifiée, dupliquée ou non autorisée : {path.name}")
        digests.add(digest)
    vectors = BGE(ROOT).encode([question for question, _ in CASES])
    results = []
    with closing(QdrantClient(path=str(ROOT / "data/qdrant_v1"))) as client:
        collection = state["collection"]
        assert client.count(collection, exact=True).count == state["points"]
        for (question, doc_id), vector in zip(CASES, vectors, strict=True):
            for role in ("technician", "visitor"):
                access = models.Filter(must=[models.FieldCondition(
                    key="allowed_roles", match=models.MatchValue(value=role))])
                hits = client.query_points(collection, query=vector.tolist(),
                                           query_filter=access, limit=8).points
                if role == "visitor":
                    assert not hits, "Le rôle visiteur ne doit recevoir aucun passage."
                    continue
                match = next((hit.payload for hit in hits if hit.payload["document_id"] == doc_id), None)
                if match is None:
                    raise AssertionError(f"Source {doc_id} absente des huit résultats pour {question}")
                with pymupdf.open(ROOT / docs[doc_id]["path"]) as pdf:
                    text = " ".join(pdf[match["page"] - 1].get_text().split())
                    assert " ".join(match["text"].split()) in text
                results.append({"source": doc_id, "page": match["page"], "visitor_hits": 0})
    report = {"families": dict(families), "passages": state["points"], "verified_retrieval": results}
    (ROOT / "data/evaluation/stage1_extended.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
