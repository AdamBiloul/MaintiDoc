import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
import pymupdf

from maintidoc.api import create_app
from maintidoc.maintenance import approve, create, database
from maintidoc.pdf_guard import checked_pdf, PDFError
from maintidoc.settings import Settings


class SecurityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "config").mkdir()
        users = [dict(user_id=name, enabled=True, roles=[role],
                      token_sha256=hashlib.sha256(secret.encode()).hexdigest())
                 for name, role, secret in [("tech", "technician", "fixture-tech"),
                                            ("reader", "reader", "fixture-reader")]]
        (self.root / "config/users.local.json").write_text(json.dumps({"users": users}))
        self.engine = Mock()
        self.engine.documents.return_value = []
        app = create_app(Settings(root=self.root), engine=self.engine, photo=Mock(), explorer=Mock())
        self.client = self.enterContext(TestClient(app))
        self.headers = {"Authorization": "Bearer fixture-tech"}

    def test_invalid_input_is_bounded_and_not_echoed(self):
        for body, kind, status in [(b"x" * 32769, "application/json", 413),
                                   (b"private-data", "application/json", 422),
                                   (b'{"question":"private-data"}', "text/plain", 415)]:
            response = self.client.post("/ask", content=body, headers={**self.headers, "Content-Type": kind})
            self.assertEqual(response.status_code, status)
            self.assertNotIn("private-data", response.text)
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.engine.ask.assert_not_called()

    def test_limit_before_auth_and_recovery(self):
        with patch("maintidoc.security.monotonic", return_value=1) as clock:
            with self.assertLogs("maintidoc", level="WARNING") as logs:
                for _ in range(10):
                    response = self.client.get("/documents", headers={"Authorization": "Bearer fixture-invalid"})
                    self.assertEqual(response.status_code, 401)
            self.assertNotIn("fixture-invalid", str(logs.output))
            with patch("maintidoc.api.authenticate") as authenticate:
                blocked = self.client.get("/documents", headers=self.headers)
                self.assertEqual(blocked.status_code, 429)
                self.assertEqual(blocked.headers["retry-after"], "60")
                authenticate.assert_not_called()
            clock.return_value = 61
            self.assertEqual(self.client.get("/documents", headers=self.headers).status_code, 200)

    def test_analysis_budget_shared_across_routes_but_not_accounts(self):
        for _ in range(20):
            self.assertEqual(self.client.post("/ask", headers=self.headers, json={}).status_code, 422)
        blocked = self.client.post("/analyze-image", headers=self.headers, json={})
        self.assertEqual(blocked.status_code, 429)
        self.assertEqual(self.client.get("/documents", headers=self.headers).status_code, 200)
        reader = {"Authorization": "Bearer fixture-reader"}
        self.assertEqual(self.client.post("/ask", headers=reader, json={}).status_code, 422)
        self.assertEqual(self.client.post("/maintenance/investigate", headers=reader, json={}).status_code, 403)

    def test_audit_contains_no_ticket_body_or_credentials_and_no_duplicate(self):
        draft = ("MD-100", "Titre confidentiel", "Observation confidentielle")
        secret = approve(self.root, "fixture-tech", *draft)
        for _ in range(2):
            receipt = create(self.root, "fixture-tech", *draft, secret)
        with database(self.root) as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM security_events ORDER BY id")]
        self.assertEqual([r["event"] for r in rows], ["approval_granted", "ticket_created"])
        self.assertEqual(rows[1]["ticket_id"], receipt["id"])
        for value in (secret, "fixture-tech", *draft[1:]):
            self.assertNotIn(value, str(rows))


class DocumentGuardTests(unittest.TestCase):
    def test_unreadable_encrypted_embedded_and_oversized(self):
        with pymupdf.open() as doc:
            doc.new_page()
            valid = doc.tobytes()
            locked = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="fixture")
            doc.embfile_add("notes.txt", b"fixture")
            embedded = doc.tobytes()
        for raw in (b"other", b"%PDF-", locked, embedded):
            with self.assertRaises(PDFError), checked_pdf(raw):
                self.fail("Document refusé attendu")
        with patch("maintidoc.pdf_guard.MAX_PDF_BYTES", 1), self.assertRaises(PDFError), checked_pdf(valid):
            self.fail("Document trop volumineux")
        with patch("maintidoc.pdf_guard.MAX_PDF_PAGES", 0), self.assertRaises(PDFError), checked_pdf(valid):
            self.fail("Trop de pages")
        with checked_pdf(valid) as document:
            self.assertEqual(document.page_count, 1)
