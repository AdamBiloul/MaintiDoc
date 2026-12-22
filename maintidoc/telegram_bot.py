"""Client Telegram privé pour le banc de démonstration MD-100."""
import argparse
import base64
from getpass import getpass
from pathlib import Path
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


def format_result(result):
    answer = result["answer"]
    parts = []
    if result.get("observation"):
        parts.append("Photo reçue. Vérifie le repère sur le panneau avant de retenir une interprétation du manuel.")
    parts.append(answer["answer"])
    parts.extend(f"{c['document']} · page {c['page']}\n{c['quote']}" for c in answer["citations"])
    if result.get("clarification"):
        parts.append(result["clarification"])
    history = [f"{item['date']} · {item['compte_rendu']}" for item in result["history"][:5]]
    parts.append("Interventions récentes\n" + ("\n".join(history) or "Aucune intervention."))
    tickets = [f"nº {item['id']} · {item['title']}" for item in result["tickets"][:5]]
    parts.append("Tickets ouverts\n" + ("\n".join(tickets) or "Aucun ticket ouvert."))
    if result.get("message"):
        parts.append(result["message"])
    elif result.get("draft") and not result["tickets"]:
        draft = result["draft"]
        parts.append(f"Brouillon · aucun ticket créé\n{draft['title']}\n{draft['description']}")
        parts.append("Pour le reprendre, copie la demande dans la page Maintenance de Streamlit, "
                     "puis vérifie le nouveau brouillon avant approbation.")
    return "\n\n".join(parts)


class MaintiDocBot:
    def __init__(self, user_id, api_url, api_token):
        self.user_id = user_id
        self.pair_code = None
        self.expires = 0
        self.url = api_url.rstrip("/") + "/maintenance/investigate"
        self.headers = {"Authorization": f"Bearer {api_token}"}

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
            await update.message.reply_text(
                "Compte associé. Pose une question sur le banc MD-100, ou envoie une photo du panneau avec ta question en légende. "
                "Pour proposer un ticket, écris /brouillon suivi de ta question. "
                "La création nécessite une validation sur la page Maintenance."
            )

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
            question = body[0] if body else ""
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
        payload = {"equipment_reference": "MD-100", "question": question, "prepare_ticket": prepare}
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
            report = format_result(response.json())
            print("Réponse MaintiDoc reçue.", flush=True)
        except (httpx.HTTPError, TelegramError, ValueError, KeyError) as error:
            logger.warning("Consultation indisponible (%s)", type(error).__name__)
            await message.reply_text("Consultation indisponible. Vérifie les services MaintiDoc et réessaie.")
            return
        # Une tranche de 1 900 caractères reste sous la limite Telegram même avec des emoji.
        for start in range(0, len(report), 1900):
            await message.reply_text(report[start:start + 1900])
        print("Réponse transmise à Telegram.", flush=True)


def pasted_start_handler(bot):
    return MessageHandler(filters.TEXT & filters.Regex(r"^\s*/start(?:\s|$)"), bot.pasted_start)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true", help="Associer un compte pour cette session de démo")
    args = parser.parse_args()
    if args.local:
        path = Path(__file__).resolve().parents[1] / "data/runtime/demo-token.txt"
        if not path.is_file() or path.is_symlink():
            raise SystemExit("Identité locale de démonstration indisponible.")
        api_token = path.read_text().strip()
        try:
            with httpx.Client(trust_env=False, timeout=5) as client:
                client.get("http://127.0.0.1:8000/documents",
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
    bot = MaintiDocBot(user_id, "http://127.0.0.1:8000", api_token)
    try:
        app = Application.builder().token(telegram_token).post_init(bot.initialize).build()
        app.add_handler(CommandHandler("start", bot.start))
        app.add_handler(pasted_start_handler(bot))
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
