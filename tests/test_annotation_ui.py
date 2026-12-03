import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


class AnnotationWorkflowTests(unittest.TestCase):
    def test_review_requires_name_and_labels_then_roundtrips(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            data = folder / "data/adaptation"
            data.mkdir(parents=True)
            app = folder / "ui/annotation.py"
            app.parent.mkdir()
            shutil.copyfile(ROOT / "ui/annotation.py", app)
            shutil.copyfile(ROOT / "examples/manuel_md100_activite.pdf", folder / "manuel.pdf")
            digest = hashlib.sha256((folder / "manuel.pdf").read_bytes()).hexdigest()
            candidates = [{"id": str(i), "text": "Extrait de test",
                           "source": {"path": "manuel.pdf", "page": 1, "sha256": digest}}
                          for i in range(8)]
            query = {"id": "test", "group": "manuel", "split": "train", "query": "Question ?",
                     "candidates": candidates, "gold": {c["id"]: None for c in candidates}}
            (data / "voron_a_relire.json").write_text(json.dumps({"collection": "test", "queries": [query]}))
            ui = AppTest.from_file(str(app)).run()
            ui.button[0].click().run()
            self.assertIn("nom", ui.error[0].value)
            ui.text_input[0].set_value("Relecteur test").run()
            ui.button[0].click().run()
            self.assertTrue(ui.error)
            for i, radio in enumerate(ui.radio):
                radio.set_value(3 if i == 1 else 0)
            ui.button[0].click().run()
            self.assertFalse(ui.exception)
            with sqlite3.connect(data / "revues.sqlite3") as db:
                status, body = db.execute("SELECT status,payload FROM reviews").fetchone()
            self.assertEqual(status, "validée")
            self.assertEqual(json.loads(body)["gold"]["1"], 3)
            self.assertTrue(json.loads(body)["review"]["verified"])
