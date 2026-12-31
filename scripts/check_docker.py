"""Test en lecture seule, exécuté par docker compose exec -T web."""
from pathlib import Path
import os

import httpx


def main():
    token = Path("data/runtime/demo-token.txt").read_text().strip()
    with httpx.Client(base_url=os.environ["MAINTIDOC_API_URL"], timeout=300, trust_env=False) as client:
        if client.get("/documents").status_code not in (401, 403):
            raise RuntimeError("Accès anonyme inattendu.")
        client.headers["Authorization"] = f"Bearer {token}"
        result = client.post("/maintenance/investigate", json={
            "equipment_reference": "MD-100",
            "question": "Que signifie le voyant bleu SYNC ?",
            "prepare_ticket": False,
        }).raise_for_status().json()
        if not any(item["page"] == 2 and "synchronisation" in item["quote"].lower()
                   for item in result["answer"]["citations"]):
            raise RuntimeError("Citation attendue absente.")
        if not result["history"] or "tickets" not in result or result.get("draft"):
            raise RuntimeError("Consultation MCP incomplète.")
        client.get("/metrics").raise_for_status()
    print("Accès anonyme refusé, source page 2, historique MCP, tickets et métriques vérifiés.")


if __name__ == "__main__":
    main()
