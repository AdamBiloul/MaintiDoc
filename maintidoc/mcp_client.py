"""Client MCP utilisé par le poste du technicien, via un processus stdio local."""
from contextlib import asynccontextmanager
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from maintidoc.settings import ROOT


@asynccontextmanager
async def session(token, root=ROOT):
    params = StdioServerParameters(command=sys.executable, args=["-m", "maintidoc.mcp_server"],
                                  cwd=str(ROOT), env={"MAINTIDOC_SESSION_TOKEN": token,
                                                     "MAINTIDOC_SERVICE_ROOT": str(root)})
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        yield client


async def call(client, name, arguments):
    result = await client.call_tool(name, arguments)
    if result.isError:
        raise ValueError("Opération refusée par le service de maintenance.")
    return result.structuredContent


async def inspect_equipment(token, equipment_id):
    async with session(token) as client:
        args = {"equipment_id": equipment_id}
        history = await call(client, "get_equipment_history", args)
        tickets = await call(client, "get_open_tickets", args)
        return history["interventions"], tickets["tickets"]


async def submit(token, draft, approval):
    async with session(token) as client:
        return await call(client, "create_ticket", {**draft, "approval_token": approval})
