"""Serveur MCP local du banc de démonstration MD-100."""
import os
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from maintidoc import maintenance
from maintidoc.settings import ROOT

server = FastMCP("MaintiDoc maintenance")
root = Path(os.environ.get("MAINTIDOC_SERVICE_ROOT", ROOT))


def credential():
    return os.getenv("MAINTIDOC_SESSION_TOKEN", "")


@server.tool()
def get_equipment_history(equipment_id: str) -> dict[str, object]:
    """Consulter les interventions simulées de l’équipement."""
    maintenance.technician(root, credential(), equipment_id)
    return {"interventions": [{"id": "DEMO-001", "date": "2026-11-20",
                               "compte_rendu": "Contrôle visuel du panneau du banc pédagogique."}]}


@server.tool()
def get_open_tickets(equipment_id: str) -> dict[str, object]:
    """Consulter les tickets ouverts pour l’équipement."""
    return maintenance.open_tickets(root, credential(), equipment_id)


@server.tool()
def create_ticket(equipment_id: str, title: str, description: str, approval_token: str) -> dict[str, object]:
    """Créer le ticket correspondant exactement à la validation du technicien."""
    return maintenance.create(root, credential(), equipment_id, title, description, approval_token)


if __name__ == "__main__":
    server.run(transport="stdio")
