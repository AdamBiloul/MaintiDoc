import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from maintidoc.maintenance import approve, database
from maintidoc.mcp_client import call, session


class MaintenanceProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_approval_boundary_over_stdio(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "config").mkdir()
            users = [{"user_id": name, "enabled": True, "roles": [role],
                      "token_sha256": hashlib.sha256(name.encode()).hexdigest()}
                     for name, role in [("alice", "technician"), ("bob", "technician"), ("lee", "reader")]]
            (root / "config/users.local.json").write_text(json.dumps({"users": users}))
            args = {"equipment_id": "MD-100"}
            draft = dict(args, title="Contrôle", description="Voyant signalé par le technicien.")
            async with session("alice", root) as client:
                names = {tool.name for tool in (await client.list_tools()).tools}
                self.assertEqual(names, {"get_equipment_history", "get_open_tickets", "create_ticket"})
                self.assertTrue((await call(client, "get_equipment_history", args))["interventions"])
                self.assertEqual((await call(client, "get_open_tickets", args))["tickets"], [])
                self.assertTrue((await client.call_tool("create_ticket", dict(draft, approval_token="faux"))).isError)
                secret = approve(root, "alice", **draft)
                approved = dict(draft, approval_token=secret)
                for field, value in [("equipment_id", "autre"), ("description", "modifiée"), ("title", "modifié")]:
                    self.assertTrue((await client.call_tool("create_ticket", {**approved, field: value})).isError)
                async with session("bob", root) as other:
                    self.assertTrue((await other.call_tool("create_ticket", approved)).isError)
                self.assertEqual((await call(client, "get_open_tickets", args))["tickets"], [])
                receipt = await call(client, "create_ticket", approved)
                self.assertEqual(receipt, await call(client, "create_ticket", approved))
                self.assertEqual(len((await call(client, "get_open_tickets", args))["tickets"]), 1)
                expired = approve(root, "alice", **draft)
                with database(root) as db:
                    db.execute("UPDATE approvals SET expires=0")
                self.assertTrue((await client.call_tool("create_ticket", dict(draft, approval_token=expired))).isError)
            async with session("lee", root) as reader:
                self.assertTrue((await reader.call_tool("get_equipment_history", args)).isError)
