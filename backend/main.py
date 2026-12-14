from backend import accounts, usage
import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from backend.guards import clean
from backend.providers import chat_model, embeddings
from backend.rag.ingestion import extract, ingest
from backend.rag.query import respond
from backend.storage import Store

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
log = logging.getLogger(__name__)
Mode = Literal["answer", "practice"]
bearer = HTTPBearer(auto_error=False)


def authenticate(auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> str:
    if not auth:
        raise HTTPException(401, "Session token required.")
    return accounts.digest(auth.credentials)


Key = Annotated[str, Depends(authenticate)]


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    mode: Mode = "answer"
    message: str | None = Field(default=None, min_length=1, max_length=2000)


class UploadResult(BaseModel):
    chunks: int


class Reply(BaseModel):
    mode: Mode
    response: str
    usage: dict
    retrieved_chunks: list[int]


def create_app(root=None, encoder_factory=embeddings, model_factory=chat_model):
    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(Path(root or os.getenv("DATA_DIR", "./data")))
        yield

    app = FastAPI(title="Interview Assistant", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # Do not echo rejected text or credentials in errors.
        return JSONResponse(status_code=422, content={"detail": "Invalid request. Check /docs."})

    app.include_router(accounts.router)

    def current(key: Key):
        with app.state.store.connection() as db:
            return accounts.account(db, key)

    User = Annotated[object, Depends(current)]

    def resume(user: User):
        if not user["session"]:
            raise HTTPException(401, "Upload a resume first.")
        return user["session"]

    Session = Annotated[str, Depends(resume)]

    @app.get("/usage")
    def dashboard(user: User):
        return dict(username=user["username"], has_resume=bool(user["session"]),
                    **usage.report(app.state.store, user["id"]))

    @app.delete("/logout", status_code=204)
    def logout(key: Key):
        with app.state.store.connection() as db:
            db.execute("DELETE FROM logins WHERE token=?", (key,))

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/resumes", status_code=201)
    def upload(file: UploadFile, user: User) -> UploadResult:
        if user["session"]:
            raise HTTPException(409, "Delete your current resume first.")
        text = extract(file)
        session = secrets.token_hex(32)
        store = app.state.store
        try:
            count = ingest(store.index, encoder_factory(), session, text)
            store.register(session, count, user["id"])
        except HTTPException:
            store.index.delete(where={"session": session})
            raise
        except Exception as exc:
            log.error("Indexing failed (%s)", type(exc).__name__)
            store.index.delete(where={"session": session})
            raise HTTPException(503, "Cannot index resume. Check local embeddings and storage.") from None
        return UploadResult(chunks=count)

    @app.post("/chat")
    def chat(turn: Turn, session: Session, user: User) -> Reply:
        store = app.state.store
        with store.active(session) as count:
            history = store.recent(session, turn.mode)
            if turn.message is None:
                if turn.mode != "practice" or history:
                    raise HTTPException(422, "Provide a question or candidate reply.")
                message = "Start the interview based on my experience, projects and skills."
            else:
                message = clean(turn.message)
            try:
                response, chunks, metadata = respond(
                    store.index, encoder_factory(), model_factory(), session,
                    turn.mode, message, history, count,
                )
            except Exception as exc:
                status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
                log.error("Generation failed (%s, status=%s)", type(exc).__name__,
                          status if isinstance(status, int) else "unknown")
                if status == 429:
                    raise HTTPException(503, "Provider quota or rate limit reached.") from None
                if isinstance(status, int) and 500 <= status < 600:
                    raise HTTPException(503, "Provider temporarily unavailable. Try again later.") from None
                raise HTTPException(503, "Check retrieval, provider key and model access.") from None
            measured = usage.record(store, user["id"], metadata)
            response = clean(response, output=True)
            store.append(session, turn.mode, message, response)
            return Reply(usage=measured, mode=turn.mode, response=response, retrieved_chunks=chunks)

    @app.get("/history")
    def history(session: Session, mode: Mode = "answer"):
        store = app.state.store
        with store.active(session):
            return store.recent(session, mode)

    @app.delete("/session", status_code=204)
    def delete(session: Session):
        store = app.state.store
        with store.active(session):
            store.delete(session)

    return app


app = create_app()
