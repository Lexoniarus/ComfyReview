# routers/playground/hub.py
from __future__ import annotations

from fastapi import APIRouter, Request

from comfyreview.api.templates import render_page

router = APIRouter()


@router.get("/playground")
def playground_home(request: Request):
    """Render the Playground combination overview."""
    return render_page(request, "playground_overview.html")


@router.get("/generations")
def generations_page(request: Request):
    """Render the canonical generation lifecycle shell."""
    return render_page(request, "generations.html")
