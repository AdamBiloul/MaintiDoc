"""Service de maintenance simulé et registre local des validations humaines."""
from contextlib import closing, contextmanager
import hashlib
import secrets
import sqlite3
import time

from maintidoc.auth import authenticate


def technician(root, credential, equipment_id):
    user = authenticate(credential, root)
    if user is None or "technician" not in user.roles or equipment_id != "MD-100":
        raise PermissionError("Accès refusé à cet équipement.")
    return user.user_id


@contextmanager
def database(root):
    path = root / "data/runtime/maintenance.sqlite3"
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.is_symlink():
        raise PermissionError("Chemin du registre invalide.")
    if not path.exists():
        path.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS approvals(
            digest TEXT PRIMARY KEY, owner TEXT NOT NULL, equipment TEXT NOT NULL,
            title TEXT NOT NULL, description TEXT NOT NULL, expires INTEGER NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS tickets(
            id INTEGER PRIMARY KEY, approval TEXT NOT NULL UNIQUE REFERENCES approvals(digest),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        db.execute("""CREATE TABLE IF NOT EXISTS security_events(
            id INTEGER PRIMARY KEY, event TEXT NOT NULL, actor TEXT NOT NULL,
            equipment TEXT NOT NULL, ticket_id INTEGER,
            recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        yield db


def audit(db, event, actor, equipment, ticket_id=None):
    db.execute("INSERT INTO security_events(event,actor,equipment,ticket_id) VALUES (?,?,?,?)",
               (event, actor, equipment, ticket_id))


def approve(root, credential, equipment_id, title, description):
    """Appelé exclusivement par les clients locaux après confirmation explicite."""
    owner = technician(root, credential, equipment_id)
    if not title.strip() or not description.strip() or len(title) > 160 or len(description) > 4000:
        raise ValueError("Titre ou description invalide.")
    secret = secrets.token_urlsafe(32)
    digest = hashlib.sha256(secret.encode()).hexdigest()
    with database(root) as db:
        db.execute("INSERT INTO approvals VALUES (?,?,?,?,?,?)",
                   (digest, owner, equipment_id, title, description, int(time.time()) + 600))
        audit(db, "approval_granted", owner, equipment_id)
    return secret


def create(root, credential, equipment_id, title, description, approval_token):
    owner = technician(root, credential, equipment_id)
    digest = hashlib.sha256(approval_token.encode()).hexdigest()
    with database(root) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""SELECT expires FROM approvals WHERE digest=? AND owner=?
            AND equipment=? AND title=? AND description=?""",
                         (digest, owner, equipment_id, title, description)).fetchone()
        if row is None:
            raise PermissionError("Validation absente ou brouillon différent.")
        existing = db.execute("SELECT id FROM tickets WHERE approval=?", (digest,)).fetchone()
        if existing:
            return {"id": existing["id"], "status": "ouvert"}
        if row["expires"] <= time.time():
            raise PermissionError("Validation expirée.")
        ticket = db.execute("INSERT INTO tickets(approval) VALUES (?)", (digest,))
        audit(db, "ticket_created", owner, equipment_id, ticket.lastrowid)
        return {"id": ticket.lastrowid, "status": "ouvert"}


def open_tickets(root, credential, equipment_id):
    technician(root, credential, equipment_id)
    with database(root) as db:
        rows = db.execute("""SELECT t.id,a.title,a.description,t.created_at FROM tickets t
            JOIN approvals a ON t.approval=a.digest WHERE a.equipment=? ORDER BY t.id DESC""",
                          (equipment_id,))
        return {"tickets": [dict(row) for row in rows]}
