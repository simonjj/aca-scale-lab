"""FastAPI application entry point for ACA Scale Lab UI."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .api.routes import router as api_router

_BASE = Path(__file__).parent

app = FastAPI(title="ACA Scale Lab", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(_BASE / "static")), name="static")
app.include_router(api_router, prefix="/api")

templates = Jinja2Templates(directory=str(_BASE / "templates"))


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})
