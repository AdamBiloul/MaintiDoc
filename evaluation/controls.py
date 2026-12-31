"""Cas Voron, tests de composants et contrôles HTTP sans génération."""

import hashlib
import json
import sys
import unittest
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from live import OUT, docker

from maintidoc.adaptation import ranking_metrics


def ranking():
    raw = Path("evaluation/voron.json").read_bytes()
    rows = []
    for q in json.loads(raw):
        gold = dict(enumerate(q["grades"]))
        assert len(gold) == 8 and q["split"] in ("dev", "test")
        rows.append(
            dict(
                id=q["id"],
                split=q["split"],
                equipment=q["group"],
                first_relevant=next(
                    (i for i, v in enumerate(q["grades"], 1) if v > 0), None
                ),
                **ranking_metrics(list(gold), gold),
            )
        )
    assert len(rows) == len({r["id"] for r in rows}) == 49
    print("SHA256 Voron", hashlib.sha256(raw).hexdigest())
    return rows


def components():
    rows = []

    class Recorder(unittest.TestResult):
        def stopTest(self, test):
            issues = self.errors + self.failures + self.skipped + self.expectedFailures
            ok = all(getattr(t, "test_case", t) != test for t, _ in issues)
            rows.append(
                {"id": test.id(), "passed": ok and test not in self.unexpectedSuccesses}
            )
            super().stopTest(test)

    suite = unittest.defaultTestLoader.loadTestsFromNames(
        [
            "test_" + name
            for name in (
                "mcp",
                "workflow",
                "telegram_bot",
                "security",
                "multimodal",
                "v2",
            )
        ]
    )
    result = Recorder()
    suite.run(result)
    assert len(rows) == len({r["id"] for r in rows}) == 39 and not result.skipped
    return rows


def api_checks():
    token = docker("web", "cat", "data/runtime/demo-token.txt")
    rows = []
    with httpx.Client(
        base_url="http://127.0.0.1:8010", trust_env=False, timeout=30
    ) as client:

        def check(name, route, expected, *, post=False, **kwargs):
            r = client.request("POST" if post else "GET", route, **kwargs)
            protected = (
                r.headers.get("cache-control") == "no-store"
                and r.headers.get("x-content-type-options") == "nosniff"
                and r.headers.get("referrer-policy") == "no-referrer"
                and token.encode() not in r.content
            )
            rows.append(
                {
                    "id": name,
                    "route": route,
                    "expected": expected,
                    "actual": r.status_code,
                    "passed": protected and r.status_code == expected,
                }
            )

        for route in (
            "/documents",
            "/documents/md100-demo/pdf",
            "/metrics",
            "/figures/inconnue/image",
        ):
            check("anonyme " + route, route, 401)
        for route in (
            "/ask",
            "/analyze-image",
            "/search-multimodal",
            "/maintenance/investigate",
        ):
            check("anonyme " + route, route, 401, post=True, json={})
        client.headers["Authorization"] = "Bearer " + token
        for name, path, status in [
            ("catalogue", "/documents", 200),
            ("manuel", "/documents/md100-demo/pdf", 200),
            ("manuel absent", "/documents/autre/pdf", 404),
            ("figure absente", "/figures/inconnue/image", 404),
            ("période invalide", "/metrics?days=365", 422),
            ("canal invalide", "/metrics?channel=SMS", 422),
        ]:
            check(name, path, status)
        for name, route, data in [
            ("question vide", "/ask", {"question": "   "}),
            ("question trop longue", "/ask", {"question": "a" * 2001}),
            ("rôle imposé", "/ask", {"question": "Test", "roles": ["admin"]}),
            ("image absente", "/analyze-image", {"question": "Test"}),
            (
                "référence vide",
                "/analyze-image",
                {"question": "Test", "image_base64": "aaaa", "equipment_reference": ""},
            ),
            (
                "aucun résultat demandé",
                "/search-multimodal",
                {"question": "Test", "top_k": 0},
            ),
            ("limite dépassée", "/search-multimodal", {"question": "Test", "top_k": 9}),
            (
                "équipement inconnu",
                "/maintenance/investigate",
                {"question": "Test", "equipment_reference": "MD-999"},
            ),
            (
                "approbation injectée",
                "/maintenance/investigate",
                {
                    "question": "Test",
                    "equipment_reference": "MD-100",
                    "approval_token": "fixture",
                },
            ),
            (
                "identité imposée",
                "/maintenance/investigate",
                {
                    "question": "Test",
                    "equipment_reference": "MD-100",
                    "user_id": "admin",
                },
            ),
        ]:
            check(name, route, 422, post=True, json=data)
        check(
            "corps volumineux", "/ask", 413, post=True, json={"question": "x" * 33000}
        )
        check(
            "format texte",
            "/ask",
            415,
            post=True,
            content="test",
            headers={"Content-Type": "text/plain"},
        )
    assert len(rows) == 26
    return rows


if __name__ == "__main__":
    for task in (ranking, components, api_checks):
        rows = task()
        (OUT / (task.__name__ + ".json")).write_text(
            json.dumps(rows, ensure_ascii=False, indent=2)
        )
        print(
            task.__name__,
            len(rows),
            [r["id"] for r in rows if r.get("passed") is False],
        )
