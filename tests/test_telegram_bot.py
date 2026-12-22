from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx

try:
    import telegram
except ModuleNotFoundError as error:
    if error.name != "telegram":
        raise
    raise unittest.SkipTest("Client Telegram optionnel.")

from maintidoc.telegram_bot import MaintiDocBot


class TelegramBotTests(unittest.IsolatedAsyncioTestCase):
    async def test_rejects_groups_and_other_accounts_before_network_access(self):
        bot = MaintiDocBot(42, "http://localhost", "fixture")
        for chat_type, user_id in [("group", 42), ("private", 7)]:
            update = SimpleNamespace(effective_chat=SimpleNamespace(type=chat_type),
                                     effective_user=SimpleNamespace(id=user_id))
            await bot.investigate(update, None)

    async def test_photo_calls_read_only_workflow_and_displays_sources(self):
        bot = MaintiDocBot(42, "http://localhost", "fixture")
        message = SimpleNamespace(text=None, caption="Voyant bleu ?", reply_text=AsyncMock(),
                                  photo=[SimpleNamespace(file_size=3, file_id="image")])
        update = SimpleNamespace(effective_chat=SimpleNamespace(type="private"),
                                 effective_user=SimpleNamespace(id=42), message=message)
        remote = SimpleNamespace(download_as_bytearray=AsyncMock(return_value=b"png"))
        context = SimpleNamespace(bot=SimpleNamespace(get_file=AsyncMock(return_value=remote)))
        response = httpx.Response(200, request=httpx.Request("POST", bot.url), json={
            "observation": "Description visuelle non vérifiée",
            "answer": {"answer": "Synchronisation.", "citations": [
                {"document": "MD-100.pdf", "page": 2, "quote": "Le journal se synchronise."}]},
            "history": [{"date": "2026-11-20", "compte_rendu": "Contrôle du panneau"}],
            "tickets": [{"id": 7, "title": "Contrôler le panneau"}],
        })
        client = AsyncMock()
        client.__aenter__.return_value.post.return_value = response
        with patch("maintidoc.telegram_bot.httpx.AsyncClient", new=Mock(return_value=client)):
            await bot.investigate(update, context)
        post = client.__aenter__.return_value.post
        post.assert_awaited_once_with(bot.url, headers={"Authorization": "Bearer fixture"}, json={
            "equipment_reference": "MD-100", "question": "Voyant bleu ?", "prepare_ticket": False,
            "image_base64": "cG5n",
        })
        report = message.reply_text.call_args.args[0]
        self.assertNotIn("Description visuelle non vérifiée", report)
        self.assertIn("Photo reçue", report)
        for evidence in ("MD-100.pdf · page 2", "Contrôle du panneau", "nº 7"):
            self.assertIn(evidence, report)

    async def test_draft_command_never_submits_and_respects_open_tickets(self):
        bot = MaintiDocBot(42, "http://localhost", "fixture")
        message = SimpleNamespace(text="/brouillon Voyant bleu ?", photo=[], reply_text=AsyncMock())
        update = SimpleNamespace(effective_chat=SimpleNamespace(type="private"),
                                 effective_user=SimpleNamespace(id=42), message=message)
        for tickets in ([], [{"id": 8, "title": "Diagnostic en cours"}]):
            result = {"answer": {"answer": "Synchronisation.", "citations": []},
                      "history": [], "tickets": tickets}
            if tickets:
                result["message"] = "Des tickets sont ouverts."
            else:
                result["draft"] = {"title": "Vérification", "description": "Voyant bleu ?"}
            client = AsyncMock()
            post = client.__aenter__.return_value.post
            post.return_value = httpx.Response(200, request=httpx.Request("POST", bot.url), json=result)
            with patch("maintidoc.telegram_bot.httpx.AsyncClient", return_value=client):
                await bot.investigate(update, None)
            post.assert_awaited_once_with(bot.url, headers=bot.headers, json={
                "equipment_reference": "MD-100", "question": "Voyant bleu ?", "prepare_ticket": True})
            report = message.reply_text.call_args.args[0]
            if tickets:
                self.assertIn("Des tickets sont ouverts.", report)
                self.assertNotIn("Brouillon", report)
            else:
                self.assertIn("aucun ticket créé", report)
                self.assertIn("Voyant bleu ?", report)

    async def test_missing_question_stops_before_network(self):
        bot = MaintiDocBot(42, "http://localhost", "fixture")
        for text in ("/brouillon", ""):
            message = SimpleNamespace(text=text, caption=None, reply_text=AsyncMock())
            update = SimpleNamespace(effective_chat=SimpleNamespace(type="private"),
                                     effective_user=SimpleNamespace(id=42), message=message)
            with patch("maintidoc.telegram_bot.httpx.AsyncClient") as client:
                await bot.investigate(update, None)
                client.assert_not_called()
            self.assertIn("Ajoute une question", message.reply_text.call_args.args[0])

    async def test_session_pairing_is_private_and_single_use(self):
        bot = MaintiDocBot(None, "http://localhost", "fixture")
        with patch("builtins.print"):
            await bot.initialize(SimpleNamespace(bot=SimpleNamespace(username="demo")))
            code = bot.pair_code
            message = SimpleNamespace(reply_text=AsyncMock())
            def incoming(uid, kind="private"):
                return SimpleNamespace(effective_chat=SimpleNamespace(type=kind, id=uid),
                                       effective_user=SimpleNamespace(id=uid), message=message)
            context = SimpleNamespace(args=[code])
            await bot.start(incoming(7, "group"), context)
            message.reply_text.assert_not_awaited()
            await bot.start(incoming(7), SimpleNamespace(args=["incorrect"]))
            self.assertIn("Association requise", message.reply_text.call_args.args[0])
            self.assertNotIn(code, message.reply_text.call_args.args[0])
            with patch("maintidoc.telegram_bot.time.monotonic", return_value=bot.expires):
                await bot.start(incoming(7), context)
            self.assertIsNone(bot.user_id)
            self.assertNotEqual(code, bot.pair_code)
            await bot.start(incoming(7), context)
            self.assertIsNone(bot.user_id)
            await bot.investigate(incoming(7), None)
            self.assertIn("Association requise", message.reply_text.call_args.args[0])
            message.reply_text.reset_mock()
            context = SimpleNamespace(args=[bot.pair_code])
            await bot.start(incoming(42), context)
            await bot.start(incoming(7), context)
            self.assertEqual(bot.user_id, 42)
            self.assertIsNone(bot.pair_code)
            message.reply_text.assert_awaited_once()

    async def test_terminal_paste_as_code_or_plain_text(self):
        from telegram import Message, Update
        from maintidoc.telegram_bot import pasted_start_handler
        for kind in ("code", "pre", None):
            bot = MaintiDocBot(None, "http://localhost", "fixture")
            with patch("builtins.print"), patch.object(Message, "reply_text", new_callable=AsyncMock) as reply:
                bot.new_code()
                text = "/start " + bot.pair_code
                handler = pasted_start_handler(bot)
                update = Update.de_json({"update_id": 1, "message": {
                    "message_id": 1, "date": 1, "text": text,
                    "chat": {"type": "private", "id": 42},
                    "from": {"id": 42, "first_name": "Test", "is_bot": False},
                    "entities": [{"type": kind, "offset": 0, "length": len(text)}] if kind else []
                }}, None)
                self.assertTrue(handler.check_update(update))
                await handler.callback(update, None)
                self.assertEqual(bot.user_id, 42)
                self.assertIsNone(bot.pair_code)
                self.assertIn("Compte associé", reply.call_args.args[0])

    async def test_png_document_then_direct_reply(self):
        from maintidoc.telegram_bot import INPUTS
        bot = MaintiDocBot(42, "http://localhost", "fixture")
        image = {"message_id": 1, "date": 1, "chat": {"type": "private", "id": 42},
                 "from": {"id": 42, "first_name": "Test", "is_bot": False},
                 "document": {"mime_type": "image/png", "file_id": "png", "file_unique_id": "a", "file_size": 3}}
        update = telegram.Update.de_json({"update_id": 1, "message": image}, None)
        self.assertTrue(INPUTS.check_update(update))
        remote = SimpleNamespace(download_as_bytearray=AsyncMock(return_value=b"png"))
        ctx = SimpleNamespace(bot=SimpleNamespace(get_file=AsyncMock(return_value=remote)))
        with patch.object(telegram.Message, "reply_text", new_callable=AsyncMock) as reply, patch(
                "maintidoc.telegram_bot.httpx.AsyncClient") as client:
            await bot.investigate(update, ctx)
            self.assertIn("Répondre", reply.call_args.args[0])
            ctx.bot.get_file.assert_not_awaited()
            client.assert_not_called()
            question = {k: v for k, v in image.items() if k != "document"}
            question.update(message_id=2, text="Voyant bleu ?", reply_to_message=image)
            followup = telegram.Update.de_json({"update_id": 2, "message": question}, None)
            post = client.return_value.__aenter__.return_value.post
            post.return_value = httpx.Response(200, request=httpx.Request("POST", bot.url), json={
                "answer": {"answer": "Synchronisation.", "citations": []}, "history": [], "tickets": []})
            await bot.investigate(followup, ctx)
            ctx.bot.get_file.assert_awaited_once_with("png")
            self.assertEqual(post.call_args.kwargs["json"]["image_base64"], "cG5n")

    async def test_refuses_invalid_documents_before_download(self):
        bot = MaintiDocBot(42, "http://localhost", "fixture")
        for mime, size in [("application/pdf", 50), ("image/jpeg", 5242881), ("image/png", None)]:
            msg = SimpleNamespace(text=None, caption="Question ?", reply_text=AsyncMock(),
                                  document=SimpleNamespace(mime_type=mime, file_size=size))
            update = SimpleNamespace(message=msg, effective_chat=SimpleNamespace(type="private"),
                                     effective_user=SimpleNamespace(id=42))
            await bot.investigate(update, None)
            msg.reply_text.assert_awaited_once()
