from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.models.memory_item import MemoryItem
from app.services.memory_service import MemoryService
from app.services.taxonomy_service import TaxonomyValidationError


router = APIRouter()
TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))


def humanize(value: str | None) -> str:
    if not value:
        return ""
    spaced = re.sub(r"(?<!^)(?=[A-Z])", " ", value.replace("_", " ").replace("-", " "))
    return spaced.title()


def css_token(value: str | None) -> str:
    token = re.sub(r"[^A-Za-z0-9_-]+", "-", (value or "").strip()).strip("-")
    return token.casefold() or "unknown"


def entity_value(item: MemoryItem, entity_type: str) -> str:
    values = [entity.value for entity in item.linked_entities if entity.type == entity_type]
    return ", ".join(values)


def search_url(request: Request, query: str) -> str:
    return f"{request.url_for('search')}?{urlencode({'q': query})}"


templates.env.filters["humanize"] = humanize
templates.env.filters["css_token"] = css_token
templates.env.filters["entity_value"] = entity_value
templates.env.globals["search_url"] = search_url


def get_service(request: Request) -> MemoryService:
    return request.app.state.memory_service


def base_context(request: Request) -> dict[str, Any]:
    service = get_service(request)
    config = request.app.state.config
    return {
        "request": request,
        "app_title": config.get("app", "title", fallback="Personal Memory App"),
        "owner": config.get("app", "owner", fallback="Neil"),
        "taxonomy": service.get_taxonomy(),
        "quick_views": service.quick_view_labels(),
    }


def redirect_to(location: str) -> RedirectResponse:
    return RedirectResponse(url=location, status_code=303)


@router.get("/", name="home")
async def home(request: Request, q: str = ""):
    service = get_service(request)
    page_size = request.app.state.config.getint("ui", "default_page_size", fallback=25)
    results = service.search(q) if q else service.list_recent(limit=page_size)
    context = base_context(request)
    context.update(
        {
            "query": q,
            "results": results,
            "result_title": "Search Results" if q else "Recent Memories",
            "empty_message": "No memories found.",
        }
    )
    return templates.TemplateResponse(request, "index.html", context)


@router.get("/search", name="search")
async def search(request: Request, q: str = ""):
    return await home(request, q=q)


@router.get("/memories/add", name="add_memory_form")
async def add_memory_form(request: Request):
    context = base_context(request)
    context.update({"item": get_service(request).new_memory_item(), "mode": "add", "form_errors": []})
    return templates.TemplateResponse(request, "add_memory.html", context)


@router.post("/memories/add", name="add_memory")
async def add_memory(request: Request):
    form = await request.form()
    service = get_service(request)
    form_data = dict(form)
    try:
        item = service.add_memory(form_data)
    except TaxonomyValidationError as exc:
        return _form_error_response(
            request,
            "add_memory.html",
            item=service.item_from_form_data(form_data),
            mode="add",
            errors=exc.messages(),
        )
    except ValueError as exc:
        return _form_error_response(
            request,
            "add_memory.html",
            item=service.item_from_form_data(form_data),
            mode="add",
            errors=[str(exc)],
        )
    return redirect_to(str(request.url_for("view_memory", memory_id=item.id)))


@router.get("/memories/{memory_id}", name="view_memory")
async def view_memory(request: Request, memory_id: str):
    item = get_service(request).get_memory(memory_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Memory item not found")
    context = base_context(request)
    context.update({"item": item})
    return templates.TemplateResponse(request, "view_memory.html", context)


@router.get("/memories/{memory_id}/edit", name="edit_memory_form")
async def edit_memory_form(request: Request, memory_id: str):
    item = get_service(request).get_memory(memory_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Memory item not found")
    context = base_context(request)
    context.update({"item": item, "mode": "edit", "form_errors": []})
    return templates.TemplateResponse(request, "edit_memory.html", context)


@router.post("/memories/{memory_id}/edit", name="edit_memory")
async def edit_memory(request: Request, memory_id: str):
    form = await request.form()
    service = get_service(request)
    existing = service.get_memory(memory_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="Memory item not found")
    form_data = dict(form)
    try:
        item = service.update_memory(memory_id, form_data)
    except TaxonomyValidationError as exc:
        return _form_error_response(
            request,
            "edit_memory.html",
            item=service.item_from_form_data(form_data, existing=existing),
            mode="edit",
            errors=exc.messages(),
        )
    except ValueError as exc:
        return _form_error_response(
            request,
            "edit_memory.html",
            item=service.item_from_form_data(form_data, existing=existing),
            mode="edit",
            errors=[str(exc)],
        )
    return redirect_to(str(request.url_for("view_memory", memory_id=item.id)))


@router.post("/memories/{memory_id}/done", name="mark_done")
async def mark_done(request: Request, memory_id: str):
    try:
        get_service(request).mark_done(memory_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return redirect_to(str(request.headers.get("referer") or request.url_for("home")))


@router.post("/memories/{memory_id}/archive", name="archive_memory")
async def archive_memory(request: Request, memory_id: str):
    try:
        get_service(request).archive_memory(memory_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return redirect_to(str(request.headers.get("referer") or request.url_for("home")))


@router.get("/views/{view_key}", name="quick_view")
async def quick_view(request: Request, view_key: str):
    service = get_service(request)
    labels = service.quick_view_labels()
    if view_key not in labels:
        raise HTTPException(status_code=404, detail="Quick view not found")
    results = service.quick_view(view_key)
    context = base_context(request)
    context.update(
        {
            "view_key": view_key,
            "view_title": labels[view_key],
            "results": results,
            "empty_message": "Nothing in this view yet.",
        }
    )
    return templates.TemplateResponse(request, "quick_view.html", context)


@router.get("/taxonomy", name="taxonomy")
async def taxonomy(request: Request):
    return JSONResponse(get_service(request).get_taxonomy())


def _form_error_response(
    request: Request,
    template_name: str,
    *,
    item: MemoryItem,
    mode: str,
    errors: list[str],
):
    context = base_context(request)
    context.update({"item": item, "mode": mode, "form_errors": errors})
    return templates.TemplateResponse(request, template_name, context, status_code=400)
