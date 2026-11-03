"""Thin template route for the ES-module Playground Generator."""

from fastapi import APIRouter, Request

from comfyreview.api.templates import render_page

router = APIRouter()


@router.get("/playground/generator")
def playground_generator_page(request: Request):
    """Render the canonical Generator shell without server-owned UI state."""
    return render_page(request, "playground_generator.html")
