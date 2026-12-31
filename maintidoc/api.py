from contextlib import asynccontextmanager
import logging
import sqlite3
import time
from typing import Literal

from starlette.concurrency import run_in_threadpool

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from maintidoc import metrics, resources
from maintidoc.auth import authenticate
from maintidoc.security import RateLimit
from maintidoc.rag import RagEngine
from maintidoc.schemas import Answer, Question, ImageQuestion, ImageAnswer, MultimodalQuestion, MultimodalResult
from maintidoc.schemas import MaintenanceRequest
from maintidoc.workflow import investigate
from maintidoc.settings import Settings
from maintidoc.vision import PhotoAssistant, InvalidImage, MAX_BODY_BYTES
from maintidoc.multimodal import MultimodalExplorer, StaleFigureIndex

logger = logging.getLogger("maintidoc")


def create_app(settings=None, engine=None, photo=None, explorer=None):
    settings = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app):
        app.state.engine = engine or RagEngine(settings)
        app.state.photo = photo or PhotoAssistant(app.state.engine, settings)
        app.state.explorer = explorer or MultimodalExplorer(app.state.engine, settings)
        if isinstance(app.state.engine, RagEngine):
            app.state.engine.figure_store = app.state.explorer.figures
        try:
            yield
        finally:
            app.state.explorer.close()
            app.state.engine.close()

    app = FastAPI(title="MaintiDoc — V2 prototype", version="2.0.0", lifespan=lifespan)
    bearer = HTTPBearer(auto_error=False)

    failures = RateLimit(10)
    analyses = RateLimit(20)

    @app.middleware("http")
    async def protect_response(request, call_next):
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            if hasattr(request.state, "analysis") and (status < 400 or status >= 500 or status == 409):
                user_id, photo = request.state.analysis
                outcome = request.state.outcome if status < 400 else "error"
                try:
                    await run_in_threadpool(
                        metrics.record, settings.root, user_id, request.headers.get("X-MaintiDoc-Client"),
                        request.scope["route"].path, photo, outcome,
                        round((time.perf_counter() - start) * 1000), status,
                    )
                except (OSError, sqlite3.Error):
                    logger.warning("Enregistrement des mesures indisponible.")
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    def enforce(limiter, key, *, record=True):
        delay = limiter.retry_after(key, record=record)
        if delay:
            raise HTTPException(429, "Trop de requêtes. Réessayez plus tard.",
                                headers={"Retry-After": str(delay)})

    def identity(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        host = request.client.host if request.client else "local"
        enforce(failures, host, record=False)
        try:
            user = authenticate(credentials.credentials if credentials else None, settings.root)
        except (OSError, ValueError, KeyError):
            raise HTTPException(503, "Identités non configurées.")
        if user is None:
            enforce(failures, host)
            logger.warning("Authentification refusée")
            raise HTTPException(401, "Authentification requise.", headers={"WWW-Authenticate": "Bearer"})
        if request.method == "POST":
            enforce(analyses, user.user_id)
        return user

    @app.get("/resources")
    def system_resources(user=Depends(identity)):
        if "technician" not in user.roles:
            raise HTTPException(403, "Accès technicien requis.")
        return resources.snapshot()

    @app.get("/metrics")
    def dashboard(days: Literal["1", "7", "30"] = "7",
                  channel: Literal["Streamlit", "Telegram", "API"] | None = None,
                  user=Depends(identity)):
        try:
            return metrics.summary(settings.root, user.user_id, int(days), channel)
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "Mesures indisponibles.")

    def classify(answer):
        if answer["status"] == "answered" and answer["citations"]:
            return "sourced"
        return "abstained"

    @app.get("/health")
    def health():
        return {"status": "ok", "version": "2.0.0"}

    async def bounded_json(request, schema, limit=MAX_BODY_BYTES):
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > limit:
                raise HTTPException(413, "Requête trop volumineuse.")
            body.extend(chunk)
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            raise HTTPException(415, "Contenu JSON requis.")
        try:
            return schema.model_validate_json(bytes(body))
        except ValueError:
            raise HTTPException(422, "Question ou image encodée invalide.")

    @app.post("/maintenance/investigate")
    async def maintenance_request(request: Request, user=Depends(identity), credentials=Depends(bearer)):
        if "technician" not in user.roles:
            raise HTTPException(403, "Accès technicien requis.")
        query = await bounded_json(request, MaintenanceRequest)
        request.state.analysis = (user.user_id, bool(query.image_base64))
        try:
            result = await investigate(query, user, credentials.credentials, app.state.engine, app.state.photo)
            request.state.outcome = classify(result["answer"])
            return result
        except InvalidImage as error:
            raise HTTPException(400, str(error))
        except StaleFigureIndex:
            raise HTTPException(409, "Réindexation des figures nécessaire.")
        except Exception:
            raise HTTPException(503, "Parcours interrompu. Vérifiez les services documentaires et MCP.")

    @app.get("/documents")
    def documents(user=Depends(identity)):
        return [{k: d[k] for k in ("id", "title", "version", "pages", "family")}
                for d in app.state.engine.documents(user)]

    @app.get("/documents/{document_id}/pdf")
    def document_pdf(document_id: str, user=Depends(identity)):
        try:
            path = app.state.engine.pdf_path(document_id, user)
        except FileNotFoundError:
            raise HTTPException(404, "Document inaccessible.")
        except ValueError:
            raise HTTPException(409, "Document modifié : réindexation nécessaire.")
        return FileResponse(path, media_type="application/pdf", filename=path.name)

    @app.post("/ask", response_model=Answer, openapi_extra={
        "requestBody": {"required": True, "content": {"application/json": {"schema": Question.model_json_schema()}}}
    })
    async def ask(request: Request, user=Depends(identity)):
        query = await bounded_json(request, Question, limit=32 * 1024)
        request.state.analysis = (user.user_id, False)
        try:
            result = await run_in_threadpool(app.state.engine.ask, query.question, user)
            request.state.outcome = classify(result.model_dump())
            return result
        except httpx.HTTPError:
            raise HTTPException(503, "Modèle génératif indisponible. Vérifiez Ollama et le modèle local.")
        except (RuntimeError, OSError, TimeoutError):
            raise HTTPException(503, "Recherche documentaire indisponible. Vérifiez les modèles locaux.")
        except Exception:
            # Ne journalise ni questions, ni passages, ni jetons.
            logger.error("Echec interne du workflow documentaire.")
            raise HTTPException(500, "Erreur du workflow documentaire.")

    @app.post("/analyze-image", response_model=ImageAnswer, openapi_extra={
        "requestBody": {"required": True, "content": {"application/json": {"schema": ImageQuestion.model_json_schema()}}}
    })
    async def analyze_image(request: Request, user=Depends(identity)):
        question = await bounded_json(request, ImageQuestion)
        request.state.analysis = (user.user_id, True)
        try:
            result = await run_in_threadpool(app.state.photo.analyze, question, user)
            request.state.outcome = classify(result.documentary_answer.model_dump())
            return result
        except InvalidImage as error:
            raise HTTPException(400, str(error))
        except StaleFigureIndex as error:
            raise HTTPException(409, str(error))
        except (RuntimeError, OSError, TimeoutError):
            raise HTTPException(503, "Analyse visuelle indisponible. Vérifiez le modèle local et la mémoire disponible.")
        except httpx.HTTPError:
            raise HTTPException(503, "Génération documentaire indisponible.")

    @app.post("/search-multimodal", response_model=MultimodalResult, openapi_extra={
        "requestBody": {"required": True, "content": {"application/json": {"schema": MultimodalQuestion.model_json_schema()}}}
    })
    async def search_multimodal(request: Request, user=Depends(identity)):
        question = await bounded_json(request, MultimodalQuestion)
        request.state.analysis = (user.user_id, bool(question.image_base64))
        try:
            result = await run_in_threadpool(app.state.explorer.search, question, user)
            request.state.outcome = "matches" if result.pages else "empty"
            return result
        except InvalidImage as error:
            raise HTTPException(400, str(error))
        except StaleFigureIndex as error:
            raise HTTPException(409, str(error))
        except (RuntimeError, OSError, TimeoutError):
            raise HTTPException(503, "Recherche des figures indisponible. Vérifiez les modèles et l'index local.")

    @app.get("/figures/{figure_id}/image")
    def figure_image(figure_id: str, user=Depends(identity)):
        try:
            path = app.state.explorer.figures.asset_path(figure_id, user)
        except FileNotFoundError:
            raise HTTPException(404, "Figure inaccessible.")
        except (StaleFigureIndex, ValueError):
            raise HTTPException(409, "Index des figures modifié : réindexation nécessaire.")
        return FileResponse(path, media_type="image/png", filename=f"{figure_id}.png")

    return app


app = create_app()
