"""Render the Frontend V2 settings shell."""

from fastapi import APIRouter, Request
from starlette.responses import Response

from comfyreview.api.templates import render_page

router = APIRouter()


@router.get("/settings")
def settings(request: Request) -> Response:
    """Render the settings shell; browser behavior uses the V2 API."""
    return render_page(request, "settings.html")
