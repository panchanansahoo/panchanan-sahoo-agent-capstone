"""Private web adapter. The public application authenticates the candidate."""

import os
import secrets
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src import config
from src.agent.graph import analyze
from src.agent.storage import pdf
from src.agent.tools import connect
from src.models import Request, Sheet


def authorize(authorization: str = Header(default="")):
    token = os.getenv("PREP_AGENT_TOKEN", "")
    if len(token) < 32 or not secrets.compare_digest(
        authorization.encode(), ("Bearer " + token).encode()
    ):
        raise HTTPException(401, "Unauthorized")


@asynccontextmanager
async def lifespan(app):
    app.state.telemetry = config.telemetry(private=True)
    app.state.llm = config.model()
    async with connect("web") as tools:
        app.state.tools = tools
        yield
    if app.state.telemetry:
        app.state.telemetry.flush()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(status_code=422, content={"detail": "Invalid request"})


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/v1/analyze", dependencies=[Depends(authorize)])
async def analyze_request(body: Request):
    try:
        result = await analyze(
            app.state.tools,
            app.state.llm,
            request=body,
            channel="web",
            client=app.state.telemetry,
            session=uuid4().hex,
        )
        return {
            "sheet": result["sheet"],
            "saved": result["receipt"]["status"] == "saved",
        }
    except TimeoutError:
        raise HTTPException(504, "Analysis timed out") from None
    except Exception:
        raise HTTPException(503, "Unable to generate a validated sheet") from None


@app.post("/v1/pdf", dependencies=[Depends(authorize)])
def render_pdf(sheet: Sheet):
    return Response(
        content=pdf(sheet),
        media_type="application/pdf",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": "attachment; filename=prep-sheet.pdf",
        },
    )
