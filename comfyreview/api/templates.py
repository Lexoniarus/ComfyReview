"""Render pages through the template environment owned by this application."""

from typing import cast

from fastapi import Request
from fastapi.templating import Jinja2Templates
from starlette.responses import Response


def render_page(request: Request, name: str, **context: object) -> Response:
    """Render one page using the composition root's configured template path."""
    templates = cast(Jinja2Templates, request.app.state.page_templates)
    return templates.TemplateResponse(
        request=request,
        name=name,
        context={"request": request, **context},
    )
