import threading
import unittest
from unittest.mock import AsyncMock, Mock, patch

from maintidoc.schemas import Answer, MaintenanceRequest
from maintidoc.workflow import investigate


class WorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def run_case(self, request_ticket, tickets):
        engine = Mock()
        engine._lock = threading.Lock()
        engine.documents.return_value = [{"id": "authorized", "equipment_ids": ["MD-100"]},
                                         {"id": "other", "equipment_ids": ["Voron-0"]}]
        engine.chain.invoke.return_value = Answer(status="abstained", answer="Information absente.", citations=[])
        query = MaintenanceRequest(question="Que signifie ce voyant ?", equipment_reference="MD-100",
                                   prepare_ticket=request_ticket)
        with patch("maintidoc.workflow.inspect_equipment", new_callable=AsyncMock,
                   return_value=([], tickets)) as inspect:
            state = await investigate(query, "user", "token", engine, None)
        inspect.assert_awaited_once_with("token", "MD-100")
        self.assertEqual(engine.chain.invoke.call_args.args[0]["document_ids"], ["authorized"])
        return state

    async def test_read_only(self):
        self.assertNotIn("draft", await self.run_case(False, []))

    async def test_existing_ticket_requires_review(self):
        state = await self.run_case(True, [{"id": 7}])
        self.assertNotIn("draft", state)
        self.assertEqual(state["tickets"][0]["id"], 7)

    async def test_uncertain_draft(self):
        state = await self.run_case(True, [])
        self.assertIn("à confirmer", state["draft"]["description"])
