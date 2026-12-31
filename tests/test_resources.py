import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from maintidoc.resources import snapshot
from test_ui import APP, response


class ResourceTests(unittest.TestCase):
    def test_system(self):
        current = snapshot()
        self.assertTrue(0 <= current["cpu_percent"] <= 100)
        self.assertTrue(0 <= current["ram_percent"] <= 100)
        self.assertGreater(current["api_rss_bytes"], 0)

    def test_dashboard(self):
        def get(url, **kwargs):
            if url.endswith("/resources"):
                return response(200, snapshot())
            return response(503) if "/metrics" in url else response(200, [])

        with patch("httpx.get", side_effect=get):
            app = AppTest.from_file(str(APP)).run(timeout=15)
            app.sidebar.text_input[0].input("fixture").run()
            app.switch_page("views/Performances.py").run(timeout=15)
            self.assertFalse(app.exception)
            self.assertIn("CPU utilisé", [m.label for m in app.metric])
            app.run()
            self.assertEqual(len(app.session_state["resource_history"]), 2)
            app.sidebar.text_input[0].input("other").run()
            self.assertEqual(len(app.session_state["resource_history"]), 1)
