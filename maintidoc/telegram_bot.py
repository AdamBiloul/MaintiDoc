"""Client Telegram privé pour le banc de démonstration MD-100."""
import argparse
from dataclasses import dataclass

from maintidoc.maintenance import approve
from maintidoc.mcp_client import submit
from maintidoc.settings import ROOT
import base64
from getpass import getpass
from pathlib import Path
import re
import secrets
import time
import logging
import os

import httpx
from telegram import Update
from telegram.error import TelegramError
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

INPUTS = (filters.TEXT & ~filters.COMMAND) | filters.PHOTO | filters.Document.ALL
MAX_PHOTO = 5 * 1024 * 1024
logger = logging.getLogger(__name__)


CONTEXT_SECONDS = 15 * 60
FOLLOW_UP = re.compile(
    r"^(?:et (?:si|s'|après|ensuite|pour ça|il |elle )|s'il |si elle |il |elle |ça |cela |"
    r"ce (?:voyant|repère|signal|dernier)|que faire|comment (?:le |la |l'|y )|"
    r"où (?:est-il|est-elle|se trouve-t-il|le |la )|pourquoi\s*\?|depuis combien|"
    r"combien de temps|est-ce (?:normal|grave)|c'est (?:normal|grave)|dans ce cas)"
    r"|\b(?:celui-ci|celle-ci|ce voyant|ce signal|cette erreur|ce problème)\b",
    re.IGNORECASE,
)


def strip_numbering(text):
    # Préserver les mesures et références en tête de message (« 30 minutes », « 5 V »).
    return re.sub(
        r"^\d{1,2}(?:[.)]\s*|\s+)(?=(?:que|quel(?:le)?s?|comment|où|pourquoi|et|est-ce|"
        r"il|elle|si|combien|depuis|ça|ce|le|la|les|mon|ma|c['’]est)\b)",
        "", text, count=1, flags=re.I,
    )


def contextual_question(question, previous, detail=None):
    normalized = question.replace("’", "'").strip()
    if not previous or not FOLLOW_UP.search(normalized):
        return question
    # Un repère explicite prend le pas sur le sujet précédent.
    if re.search(r"\bvoyant\s+(?:rouge|vert|bleu|violet|orange|jaune|blanc|sync)\b", normalized, re.I):
        return question
    original = question
    if detail and re.match(r"^(?:est-ce|c'est|cela|ça|que faire|pourquoi)", normalized, re.I):
        question = f"{question} {detail}"
    combined = f"{question}\nSujet de la question précédente : {previous}"
    return combined if len(combined) <= 2000 else original


def format_result(result, question=""):
    answer = result["answer"]
    citations = answer["citations"]
    sources = {}
    for citation in citations:
        key = (citation["document"], citation["page"])
        sources.setdefault(key, []).append(citation["quote"].strip())

    parts = []
    if sources:
        for (document, page), quotes in sources.items():
            unique = list(dict.fromkeys(quotes))
            heading = "📘 MD-100"
            if unique[0].casefold().rstrip(".") == "voyant bleu sync":
                heading = "🔵 MD-100 · Voyant bleu SYNC"
                if len(unique) > 1:
                    unique.pop(0)
            if not parts:
                parts.append(heading)
            parts.append("\n".join(unique) + f"\n📖 {document} · page {page}")
        duration = re.search(r"\b\d+\s*(?:minutes?|min|heures?|h|secondes?)\b", question, re.I)
        if duration or "combien de temps" in question.casefold():
            evidence = " ".join(c["quote"] for c in citations)
            if not re.search(r"\b(?:durée|délai|minutes?|heures?|secondes?|temps)\b", evidence, re.I):
                if duration:
                    parts.insert(1, f"Les extraits cités ne permettent pas de dire si une durée de {duration[0]} est normale.")
                else:
                    parts.insert(1, "Les extraits cités ne précisent pas la durée normale de cette opération.")
    else:
        parts.append("📘 MD-100\n" + answer["answer"])
    if result.get("observation"):
        parts.append("📷 Photo reçue. Vérifie le repère sur le panneau.")
    if result.get("clarification"):
        parts.append(result["clarification"])
    history = result["history"]
    if history:
        latest = max(history, key=lambda item: item["date"])
        parts.append(f"🔧 Dernière intervention · {latest['date']}\n{latest['compte_rendu']}")
    else:
        parts.append("🔧 Aucune intervention enregistrée.")
    tickets = result["tickets"]
    if tickets:
        lines = [f"nº {item['id']} · {item['title']}" for item in tickets[:5]]
        if len(tickets) > 5:
            lines.append(f"Voir les {len(tickets)} tickets dans Maintenance.")
        parts.append("🎫 Tickets ouverts\n" + "\n".join(lines))
    else:
        parts.append("🎫 Aucun ticket ouvert.")
    if result.get("message"):
        parts.append(result["message"])
    return "\n\n".join(parts)


@dataclass
class PendingTicket:
    draft: dict
    code: str
    expires: float
    review: bool
    approval: str | None = None


class MaintiDocBot:
    def __init__(self, user_id, api_url, api_token):
        self.user_id = user_id
        self.credential = api_token
        self.pending = None
        self.clear_context()
        self.pair_code = None
        self.expires = 0
        self.url = api_url.rstrip("/") + "/maintenance/investigate"
        self.headers = {"X-MaintiDoc-Client": "Telegram", "Authorization": f"Bearer {api_token}"}

    def clear_context(self):
        self.topic = None
        self.detail = None
        self.topic_expires = 0

    async def initialize(self, app):
        print(f"Bot prêt · @{app.bot.username}", flush=True)
        if self.user_id is None:
            self.new_code()

    def new_code(self):
        self.pair_code = secrets.token_hex(8)
        self.expires = time.monotonic() + 300
        print("Copie la ligne entière dans la conversation privée de ce bot sous 5 minutes.")
        print(f"/start {self.pair_code}", flush=True)

    async def pairing_help(self, update):
        chat, user = update.effective_chat, update.effective_user
        if self.user_id is not None or not (chat and user and chat.type == "private" and chat.id == user.id):
            return
        if time.monotonic() >= self.expires:
            self.new_code()
        print("Message privé reçu · association en attente.", flush=True)
        await update.message.reply_text(
            "Association requise. Copie la ligne complète /start suivie du code affiché dans "
            "le Terminal du Mac. Si le code a expiré, utilise la dernière ligne affichée. "
            "Ne m’envoie jamais le jeton BotFather."
        )

    def allowed(self, update):
        chat, user = update.effective_chat, update.effective_user
        return self.user_id is not None and chat and user and chat.type == "private" and user.id == self.user_id

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        await self.pair(update, context.args)

    async def pasted_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        # Un collage depuis Terminal peut être marqué « code » au lieu de « bot_command ».
        await self.pair(update, update.message.text.split()[1:])

    async def pair(self, update, args):
        if self.user_id is None:
            chat, user = update.effective_chat, update.effective_user
            if not (chat and user and chat.type == "private" and chat.id == user.id
                    and self.pair_code and time.monotonic() < self.expires
                    and args == [self.pair_code]):
                await self.pairing_help(update)
                return
            self.user_id = user.id
            self.pair_code = None
            print("Compte associé pour cette session.", flush=True)
        if self.allowed(update):
            self.clear_context()
            self.pending = None
            await update.message.reply_text(
                "Compte associé. Pose une question sur le banc MD-100, ou envoie une photo du panneau avec ta question en légende. "
                "Pour proposer un ticket, écris /brouillon suivi de ta question. "
                "Relis le brouillon puis envoie /approve avec son code pour créer le ticket. "
                "Je garde le sujet pendant 15 minutes. Utilise /reset pour changer de sujet."
            )

    async def reset(self, update, context):
        if self.allowed(update):
            self.clear_context()
            await update.message.reply_text("Contexte effacé. Quelle est ta nouvelle question ?")

    async def preview(self, message, draft, review=False):
        self.pending = None
        if (draft.get("equipment_id") != "MD-100" or not draft.get("title")
                or not draft.get("description") or len(draft["description"]) > 4000):
            await message.reply_text("Brouillon incomplet ou trop long. Reformule ta demande.")
            return
        code = secrets.token_hex(6)
        if review:
            await message.reply_text(
                "Vérifie les tickets ouverts dans Maintenance. Si cet incident est distinct, "
                f"demande un aperçu sous 10 minutes avec /distinct {code} ou abandonne avec /cancel.")
        else:
            text = f"Brouillon · aucun ticket créé\nMD-100\n{draft['title']}\n{draft['description']}"
            for i in range(0, len(text), 1900):
                await message.reply_text(text[i:i + 1900], disable_web_page_preview=True)
            await message.reply_text(
                f"Pour approuver ce contenu et créer le ticket sous 10 minutes, envoie /approve {code} ou abandonne avec /cancel.")
        self.pending = PendingTicket(draft.copy(), code, time.monotonic() + 600, review)

    async def cancel(self, update, context):
        if not self.allowed(update) or update.effective_chat.id != self.user_id:
            return
        message = update.message
        if not message or getattr(message, "forward_origin", None):
            return
        pending = self.pending
        if context.args:
            await message.reply_text("Envoie /cancel seul pour abandonner la demande en attente.")
        elif not pending or time.monotonic() >= pending.expires:
            self.pending = None
            await message.reply_text("Aucune demande en attente. Les tickets existants restent inchangés.")
        elif pending.approval is not None:
            await message.reply_text("Approbation déjà transmise. Vérifie les tickets dans Maintenance.")
        else:
            self.pending = None
            await message.reply_text("Demande annulée. Le code est invalidé. Aucun ticket créé.")

    async def confirm(self, update, context):
        if not self.allowed(update) or update.effective_chat.id != self.user_id:
            return
        message = update.message
        if not message or getattr(message, "forward_origin", None):
            return
        pending = self.pending
        command = message.text.split()[0].split("@")[0].lower()
        if command not in {"/approve", "/distinct"}:
            return
        review = command == "/distinct"
        if not pending or time.monotonic() >= pending.expires:
            self.pending = None
            await message.reply_text("Aucune demande active. Vérifie les tickets puis utilise /brouillon.")
            return
        if pending.review != review or context.args != [pending.code]:
            await message.reply_text("Commande ou code incorrect. Vérifie la dernière demande.")
            return
        if review:
            await self.preview(message, pending.draft)
            return
        try:
            # Conserver la même validation si la réponse MCP est perdue.
            if pending.approval is None:
                pending.approval = approve(ROOT, self.credential, **pending.draft)
            receipt = await submit(self.credential, pending.draft, pending.approval)
            number = receipt["id"]
        except Exception as error:
            logger.warning("Création non confirmée (%s)", type(error).__name__)
            await message.reply_text("Création non confirmée. Vérifie les tickets puis réessaie avec le même code.")
            return
        self.pending = None
        await message.reply_text(f"Ticket nº {number} créé pour le MD-100.")

    async def investigate(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not self.allowed(update):
            await self.pairing_help(update)
            return
        print("Demande reçue · consultation MaintiDoc.", flush=True)
        message = update.message
        question = (message.text or message.caption or "").strip()
        command, *body = question.split(maxsplit=1) or [""]
        prepare = command.split("@", 1)[0].lower() == "/brouillon"
        if prepare:
            self.pending = None
            question = body[0] if body else ""
        question = strip_numbering(question)
        # Une réponse explicite permet de réutiliser le fichier, sans mémoriser les photos.
        source = message
        previous = getattr(message, "reply_to_message", None)
        if (message.text and previous and previous.from_user and previous.from_user.id == self.user_id
                and previous.chat_id == update.effective_chat.id):
            source = previous
        document = getattr(source, "document", None)
        if document and document.mime_type not in {"image/png", "image/jpeg"}:
            await message.reply_text("Envoie une image PNG ou JPEG, en photo ou en fichier.")
            return
        photos = getattr(source, "photo", None)
        photo = photos[-1] if photos else document
        if photo:
            if photo.file_size is None or not 0 < photo.file_size <= MAX_PHOTO:
                await message.reply_text("Envoie une image de taille connue et de 5 Mo maximum.")
                return
            if not question:
                await message.reply_text(
                    "Image reçue. Clique sur « Répondre » sur ton image et écris ta question, "
                    "ou renvoie-la avec une légende."
                )
                return
        if not 3 <= len(question) <= 2000:
            await message.reply_text("Ajoute une question de 3 à 2 000 caractères.")
            return
        if time.monotonic() >= self.topic_expires:
            self.clear_context()
        resolved = question if photo else contextual_question(question, self.topic, self.detail)
        payload = {"equipment_reference": "MD-100", "question": resolved, "prepare_ticket": prepare}
        try:
            if photo:
                await message.reply_text("Image reçue. Analyse du panneau et consultation du manuel en cours…")
                remote = await context.bot.get_file(photo.file_id)
                data = await remote.download_as_bytearray()
                if len(data) > MAX_PHOTO:
                    await message.reply_text("La photo dépasse 5 Mo.")
                    return
                payload["image_base64"] = base64.b64encode(data).decode("ascii")
            async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=5), trust_env=False) as client:
                response = await client.post(self.url, headers=self.headers, json=payload)
                response.raise_for_status()
            result = response.json()
            report = format_result(result, resolved)
            print("Réponse MaintiDoc reçue.", flush=True)
        except (httpx.HTTPError, TelegramError, ValueError, KeyError) as error:
            logger.warning("Consultation indisponible (%s)", type(error).__name__)
            await message.reply_text("Consultation indisponible. Vérifie les services MaintiDoc et réessaie.")
            return
        # Une tranche de 1 900 caractères reste sous la limite Telegram même avec des emoji.
        for start in range(0, len(report), 1900):
            await message.reply_text(report[start:start + 1900])
        if prepare and result["tickets"]:
            await self.preview(message, {"equipment_id": "MD-100", "title": "Demande de vérification · MD-100",
                                         "description": resolved}, review=True)
        elif prepare and result.get("draft"):
            await self.preview(message, result["draft"])
        if resolved == question:
            self.topic = question if len(question) <= 500 else None
            self.detail = None
        elif len(question) <= 500 and not (self.detail and self.detail in resolved):
            self.detail = question
        self.topic_expires = time.monotonic() + CONTEXT_SECONDS
        print("Réponse transmise à Telegram.", flush=True)


def pasted_start_handler(bot):
    return MessageHandler(filters.TEXT & filters.Regex(r"^\s*/start(?:\s|$)"), bot.pasted_start)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true", help="Associer un compte pour cette session de démo")
    args = parser.parse_args()
    api_url = os.getenv("MAINTIDOC_API_URL", "http://127.0.0.1:8000").rstrip("/")
    if args.local:
        path = Path(__file__).resolve().parents[1] / "data/runtime/demo-token.txt"
        if not path.is_file() or path.is_symlink():
            raise SystemExit("Identité locale de démonstration indisponible.")
        api_token = path.read_text().strip()
        try:
            with httpx.Client(trust_env=False, timeout=5) as client:
                client.get(api_url + "/documents",
                           headers={"Authorization": f"Bearer {api_token}"}).raise_for_status()
        except httpx.HTTPError:
            raise SystemExit("Vérifie l’API locale et le compte de démonstration.") from None
        user_id = None
        telegram_token = os.getenv("MAINTIDOC_TELEGRAM_TOKEN", "").strip()
        if not telegram_token:
            if not os.isatty(0):
                raise SystemExit("Lance cette commande dans un terminal interactif.")
            telegram_token = getpass("Jeton BotFather (saisie masquée) > ").strip()
        if not telegram_token:
            raise SystemExit("Jeton BotFather requis.")
    else:
        try:
            telegram_token = os.environ["MAINTIDOC_TELEGRAM_TOKEN"].strip()
            user_id = int(os.environ["MAINTIDOC_TELEGRAM_USER_ID"])
            api_token = os.environ["MAINTIDOC_API_TOKEN"].strip()
            if user_id <= 0 or not telegram_token or not api_token:
                raise ValueError()
        except (KeyError, ValueError):
            raise SystemExit("Configurez les trois variables Telegram et MaintiDoc ou utilisez --local.") from None
    logging.getLogger("httpx").setLevel(logging.WARNING)
    bot = MaintiDocBot(user_id, api_url, api_token)
    try:
        app = Application.builder().token(telegram_token).post_init(bot.initialize).build()
        app.add_handler(CommandHandler("start", bot.start))
        app.add_handler(pasted_start_handler(bot))
        app.add_handler(CommandHandler("cancel", bot.cancel))
        app.add_handler(CommandHandler(["approve", "distinct"], bot.confirm))
        app.add_handler(CommandHandler("reset", bot.reset))
        app.add_handler(CommandHandler("brouillon", bot.investigate))
        app.add_handler(MessageHandler(INPUTS, bot.investigate))

        async def handle_error(update, context):
            logger.warning("Échec du traitement Telegram (%s)", type(context.error).__name__)

        app.add_error_handler(handle_error)
        app.run_polling(allowed_updates=["message"], drop_pending_updates=True)
    except (TelegramError, ValueError) as error:
        raise SystemExit(f"Démarrage Telegram impossible ({type(error).__name__}).")


if __name__ == "__main__":
    main()
