"""FastAPI REST and Server-Sent Events server for postmortemgraph."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from collections.abc import Iterator
from datetime import UTC, datetime

import httpx
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response, StreamingResponse

from postmortemgraph import __version__
from postmortemgraph.actions import evaluate_action_quality
from postmortemgraph.blameless import rescan_why_blame_findings, resolve_blame_finding
from postmortemgraph.config import INCIDENT_ID_RE, load_settings, normalize_workspace_id
from postmortemgraph.exporters import export_actions_csv, export_incident_markdown
from postmortemgraph.graph import PostmortemEngine
from postmortemgraph.models import (
    ActionListResponse,
    AnalyzeRequest,
    IncidentListResponse,
    IncidentRecord,
    ReviewRequest,
    SeedIncident,
    UpdateActionRequest,
    UpdateBlameRequest,
    UpdateWhyRequest,
)
from postmortemgraph.seed import list_seeds
from postmortemgraph.storage import PostmortemStore
from postmortemgraph.timeline import is_valid_timezone
from postmortemgraph.whys import update_why_node

settings = load_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level, logging.INFO),
    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}',
)
logger = logging.getLogger("postmortemgraph.server")

store = PostmortemStore(settings)
engine = PostmortemEngine(settings)

app = FastAPI(
    title="postmortemgraph API",
    version=__version__,
    docs_url="/api/docs",
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-Workspace-Id"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.exception_handler(PermissionError)
async def permission_error_handler(request: Request, exc: PermissionError):
    logger.warning("Permission conflict on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=403, content={"detail": "Workspace access conflict."})


@app.exception_handler(httpx.HTTPStatusError)
async def upstream_http_error_handler(request: Request, exc: httpx.HTTPStatusError):
    status = exc.response.status_code
    logger.warning("Upstream storage error on %s %s: %s", request.method, request.url.path, status)
    if status in (400, 403, 404, 409):
        detail_map = {
            400: "Storage rejected the request payload.",
            403: "Workspace access denied by storage policy.",
            404: "Requested resource was not found in storage.",
            409: "Storage conflict while saving the record.",
        }
        return JSONResponse(status_code=status, content={"detail": detail_map[status]})
    return JSONResponse(
        status_code=502,
        content={"detail": "Upstream storage service returned an error."},
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled error on %s %s: %s", request.method, request.url.path, type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal error occurred while processing the postmortem request."},
    )


def _resolve_workspace(x_workspace_id: str | None) -> str:
    try:
        return normalize_workspace_id(x_workspace_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _validate_incident_id(incident_id: str) -> str:
    cleaned = incident_id.strip().lower()
    if not INCIDENT_ID_RE.match(cleaned):
        raise HTTPException(status_code=400, detail="Invalid incident identifier.")
    return cleaned


def _extract_client_ip(request: Request) -> str:
    vercel_ip = request.headers.get("x-vercel-forwarded-for", "").split(",")[0].strip()
    if vercel_ip:
        return vercel_ip
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else "unknown"


def _enforce_rate_limit(request: Request, scope: str) -> None:
    client_ip = _extract_client_ip(request)
    ip_hash = hashlib.sha256(client_ip.encode("utf-8")).hexdigest()[:16]
    bucket = f"pmg:{scope}:{ip_hash}"
    allowed = store.consume_rate_limit(bucket, limit=settings.rate_limit_per_min, window_seconds=60)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Wait a moment and retry.",
        )


def _utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "postmortemgraph",
        "version": __version__,
        "storage_backend": store.backend_name,
        "llm_mode": "llm" if settings.llm_enabled else "deterministic",
    }


@app.get("/api/seeds", response_model=list[SeedIncident])
def get_seeds() -> list[SeedIncident]:
    return list_seeds()


@app.get("/api/incidents", response_model=IncidentListResponse)
def list_incidents(
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> IncidentListResponse:
    workspace_id = _resolve_workspace(x_workspace_id)
    items, total = store.list_incidents(workspace_id, limit=limit, offset=offset)
    return IncidentListResponse(items=items, total=total, limit=limit, offset=offset)


@app.post("/api/incidents/analyze", response_model=IncidentRecord, status_code=201)
def analyze_incident(
    payload: AnalyzeRequest,
    request: Request,
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> IncidentRecord:
    _enforce_rate_limit(request, "analyze")
    workspace_id = _resolve_workspace(x_workspace_id)
    if not is_valid_timezone(payload.default_timezone):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported default timezone '{payload.default_timezone}'. Use UTC, EET, CET, EST, PST, an offset like +02:00, or an IANA zone.",
        )
    if len(payload.raw_transcript) > settings.max_transcript_chars:
        raise HTTPException(
            status_code=400,
            detail=f"Transcript exceeds maximum length of {settings.max_transcript_chars} characters.",
        )
    record = engine.run(workspace_id, payload)
    saved = store.save_incident(record)
    return saved


@app.post("/api/incidents/analyze/stream")
def analyze_incident_stream(
    payload: AnalyzeRequest,
    request: Request,
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> StreamingResponse:
    _enforce_rate_limit(request, "analyze")
    workspace_id = _resolve_workspace(x_workspace_id)
    if not is_valid_timezone(payload.default_timezone):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported default timezone '{payload.default_timezone}'. Use UTC, EET, CET, EST, PST, an offset like +02:00, or an IANA zone.",
        )
    if len(payload.raw_transcript) > settings.max_transcript_chars:
        raise HTTPException(
            status_code=400,
            detail=f"Transcript exceeds maximum length of {settings.max_transcript_chars} characters.",
        )

    def event_iter() -> Iterator[str]:
        try:
            for event_name, data in engine.stream(workspace_id, payload):
                if event_name == "completed":
                    record = IncidentRecord.model_validate(data)
                    saved = store.save_incident(record)
                    data = saved.model_dump()
                yield f"event: {event_name}\ndata: {json.dumps(data)}\n\n"
        except Exception as exc:
            logger.error("SSE stream error: %s", type(exc).__name__)
            err_payload = {"detail": "Pipeline execution failed."}
            yield f"event: error\ndata: {json.dumps(err_payload)}\n\n"

    return StreamingResponse(
        event_iter(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/incidents/{incident_id}", response_model=IncidentRecord)
def get_incident(
    incident_id: str,
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> IncidentRecord:
    workspace_id = _resolve_workspace(x_workspace_id)
    safe_id = _validate_incident_id(incident_id)
    record = store.get_incident(workspace_id, safe_id)
    if not record:
        raise HTTPException(status_code=404, detail="Incident report not found.")
    return record


@app.patch("/api/incidents/{incident_id}/whys", response_model=IncidentRecord)
def patch_why(
    incident_id: str,
    payload: UpdateWhyRequest,
    request: Request,
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> IncidentRecord:
    _enforce_rate_limit(request, "mutate")
    workspace_id = _resolve_workspace(x_workspace_id)
    safe_id = _validate_incident_id(incident_id)
    record = store.get_incident(workspace_id, safe_id)
    if not record:
        raise HTTPException(status_code=404, detail="Incident report not found.")

    try:
        updated_whys = update_why_node(
            record.whys,
            record.timeline,
            why_id=payload.why_id,
            action=payload.action,
            statement=payload.statement,
            supporting_event_ids=payload.supporting_event_ids,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    rescanned_findings = rescan_why_blame_findings(record.blame_findings, updated_whys)
    updated = record.model_copy(
        update={
            "whys": updated_whys,
            "blame_findings": rescanned_findings,
            "updated_at": _utc_now_iso(),
        }
    )
    saved = store.save_incident(updated)
    engine.sync_thread_state(
        safe_id,
        {
            "whys": [w.model_dump() for w in saved.whys],
            "blame_findings": [f.model_dump() for f in saved.blame_findings],
        },
    )
    return saved


@app.patch("/api/incidents/{incident_id}/blame", response_model=IncidentRecord)
def patch_blame(
    incident_id: str,
    payload: UpdateBlameRequest,
    request: Request,
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> IncidentRecord:
    _enforce_rate_limit(request, "mutate")
    workspace_id = _resolve_workspace(x_workspace_id)
    safe_id = _validate_incident_id(incident_id)
    record = store.get_incident(workspace_id, safe_id)
    if not record:
        raise HTTPException(status_code=404, detail="Incident report not found.")

    try:
        updated_findings, updated_whys = resolve_blame_finding(
            record.blame_findings,
            record.whys,
            finding_id=payload.finding_id,
            action=payload.action,
            custom_rewrite=payload.custom_rewrite,
            note=payload.note,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    updated = record.model_copy(
        update={
            "blame_findings": updated_findings,
            "whys": updated_whys,
            "updated_at": _utc_now_iso(),
        }
    )
    saved = store.save_incident(updated)
    engine.sync_thread_state(
        safe_id,
        {
            "whys": [w.model_dump() for w in saved.whys],
            "blame_findings": [f.model_dump() for f in saved.blame_findings],
        },
    )
    return saved


@app.post("/api/incidents/{incident_id}/review", response_model=IncidentRecord)
def review_incident(
    incident_id: str,
    payload: ReviewRequest,
    request: Request,
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> IncidentRecord:
    _enforce_rate_limit(request, "mutate")
    workspace_id = _resolve_workspace(x_workspace_id)
    safe_id = _validate_incident_id(incident_id)
    record = store.get_incident(workspace_id, safe_id)
    if not record:
        raise HTTPException(status_code=404, detail="Incident report not found.")

    try:
        reviewed = engine.apply_review(
            record,
            decision=payload.decision,
            reviewer_name=payload.reviewer_name,
            note=payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    return store.save_incident(reviewed)


@app.patch("/api/incidents/{incident_id}/actions/{action_id}", response_model=IncidentRecord)
def patch_action_item(
    incident_id: str,
    action_id: str,
    payload: UpdateActionRequest,
    request: Request,
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> IncidentRecord:
    _enforce_rate_limit(request, "mutate")
    workspace_id = _resolve_workspace(x_workspace_id)
    safe_id = _validate_incident_id(incident_id)
    record = store.get_incident(workspace_id, safe_id)
    if not record:
        raise HTTPException(status_code=404, detail="Incident report not found.")

    found = False
    new_items = []
    for item in record.action_items:
        if item.id != action_id:
            new_items.append(item)
            continue
        found = True
        updates: dict[str, object] = {}
        if payload.status is not None:
            updates["status"] = payload.status
        if payload.title is not None:
            cleaned_title = payload.title.strip()
            updates["title"] = cleaned_title
            updates["quality_warning"] = evaluate_action_quality(cleaned_title)
        if payload.owner_role is not None:
            updates["owner_role"] = payload.owner_role.strip()
        if payload.priority is not None:
            updates["priority"] = payload.priority
        if payload.due_days is not None:
            updates["due_days"] = payload.due_days
        new_items.append(item.model_copy(update=updates))

    if not found:
        raise HTTPException(status_code=404, detail="Action item not found.")

    updated = record.model_copy(update={"action_items": new_items, "updated_at": _utc_now_iso()})
    return store.save_incident(updated)


@app.delete("/api/incidents/{incident_id}")
def delete_incident(
    incident_id: str,
    request: Request,
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> dict[str, bool]:
    _enforce_rate_limit(request, "mutate")
    workspace_id = _resolve_workspace(x_workspace_id)
    safe_id = _validate_incident_id(incident_id)
    deleted = store.delete_incident(workspace_id, safe_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Incident report not found.")
    engine.forget_thread(safe_id)
    return {"deleted": True}


@app.get("/api/actions", response_model=ActionListResponse)
def list_actions(
    category: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    status: str | None = Query(default=None),
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> ActionListResponse:
    workspace_id = _resolve_workspace(x_workspace_id)
    items, total_incidents, truncated = store.list_actions(
        workspace_id,
        category=category,
        priority=priority,
        status=status,
    )
    return ActionListResponse(
        items=items,
        total=len(items),
        total_incidents=total_incidents,
        truncated=truncated,
    )


@app.get("/api/actions/export.csv")
def export_actions(
    category: str | None = Query(default=None),
    priority: str | None = Query(default=None),
    status: str | None = Query(default=None),
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> Response:
    workspace_id = _resolve_workspace(x_workspace_id)
    items, _, _ = store.list_actions(workspace_id, category=category, priority=priority, status=status)
    csv_body = export_actions_csv(items)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="postmortemgraph-actions.csv"'},
    )


@app.get("/api/incidents/{incident_id}/export.md")
def export_markdown(
    incident_id: str,
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
) -> PlainTextResponse:
    workspace_id = _resolve_workspace(x_workspace_id)
    safe_id = _validate_incident_id(incident_id)
    record = store.get_incident(workspace_id, safe_id)
    if not record:
        raise HTTPException(status_code=404, detail="Incident report not found.")
    slug = re.sub(r"[^a-z0-9]+", "-", record.title.lower()).strip("-")[:48] or safe_id
    md_body = export_incident_markdown(record)
    return PlainTextResponse(
        content=md_body,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{slug}.md"'},
    )
