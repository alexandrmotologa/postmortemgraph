"""Dual persistence layer: Supabase Postgres (anon + RLS) and SQLite WAL fallback."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from postmortemgraph.config import Settings
from postmortemgraph.models import ActionItem, IncidentRecord

logger = logging.getLogger("postmortemgraph.storage")


def _utc_now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _record_to_row(record: IncidentRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "workspace_id": record.workspace_id,
        "title": record.title,
        "severity": record.severity,
        "service_name": record.service_name,
        "status": record.status,
        "incident_date": record.incident_date,
        "default_timezone": record.default_timezone,
        "raw_transcript": record.raw_transcript,
        "summary": record.summary,
        "metrics_json": record.metrics.model_dump(),
        "timeline_json": [e.model_dump() for e in record.timeline],
        "whys_json": [w.model_dump() for w in record.whys],
        "blame_findings": [b.model_dump() for b in record.blame_findings],
        "action_items": [a.model_dump() for a in record.action_items],
        "pipeline_log": [s.model_dump() for s in record.pipeline_log],
        "reviewer_name": record.reviewer_name,
        "review_note": record.review_note,
        "approved_at": record.approved_at,
        "llm_mode": record.llm_mode,
        "created_at": record.created_at,
        "updated_at": record.updated_at,
    }


def _row_to_record(row: dict[str, Any]) -> IncidentRecord:
    def _loads(value: Any) -> Any:
        if isinstance(value, str):
            return json.loads(value)
        return value

    return IncidentRecord(
        id=row["id"],
        workspace_id=row["workspace_id"],
        title=row["title"],
        severity=row["severity"],
        service_name=row["service_name"],
        status=row["status"],
        incident_date=row["incident_date"],
        default_timezone=row.get("default_timezone", "UTC"),
        raw_transcript=row["raw_transcript"],
        summary=row.get("summary", ""),
        metrics=_loads(row.get("metrics_json", {})),
        timeline=_loads(row.get("timeline_json", [])),
        whys=_loads(row.get("whys_json", [])),
        blame_findings=_loads(row.get("blame_findings", [])),
        action_items=_loads(row.get("action_items", [])),
        pipeline_log=_loads(row.get("pipeline_log", [])),
        reviewer_name=row.get("reviewer_name"),
        review_note=row.get("review_note"),
        approved_at=row.get("approved_at"),
        llm_mode=row.get("llm_mode", "deterministic"),
        created_at=str(row.get("created_at", _utc_now_iso())),
        updated_at=str(row.get("updated_at", _utc_now_iso())),
    )


class SQLiteStore:
    """Thread-safe SQLite WAL fallback storage matching the Supabase schema."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS postmortemgraph_incidents (
                  id TEXT PRIMARY KEY,
                  workspace_id TEXT NOT NULL,
                  title TEXT NOT NULL,
                  severity TEXT NOT NULL,
                  service_name TEXT NOT NULL,
                  status TEXT NOT NULL,
                  incident_date TEXT NOT NULL,
                  default_timezone TEXT NOT NULL DEFAULT 'UTC',
                  raw_transcript TEXT NOT NULL,
                  summary TEXT NOT NULL DEFAULT '',
                  metrics_json TEXT NOT NULL DEFAULT '{}',
                  timeline_json TEXT NOT NULL DEFAULT '[]',
                  whys_json TEXT NOT NULL DEFAULT '[]',
                  blame_findings TEXT NOT NULL DEFAULT '[]',
                  action_items TEXT NOT NULL DEFAULT '[]',
                  pipeline_log TEXT NOT NULL DEFAULT '[]',
                  reviewer_name TEXT,
                  review_note TEXT,
                  approved_at TEXT,
                  llm_mode TEXT NOT NULL DEFAULT 'deterministic',
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pmg_inc_ws_created
                  ON postmortemgraph_incidents (workspace_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS postmortemgraph_rate_limits (
                  bucket TEXT PRIMARY KEY,
                  window_start REAL NOT NULL,
                  request_count INTEGER NOT NULL
                );
                """
            )

    def save_incident(self, record: IncidentRecord) -> IncidentRecord:
        row = _record_to_row(record)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO postmortemgraph_incidents (
                  id, workspace_id, title, severity, service_name, status, incident_date,
                  default_timezone, raw_transcript, summary, metrics_json, timeline_json,
                  whys_json, blame_findings, action_items, pipeline_log, reviewer_name,
                  review_note, approved_at, llm_mode, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                  title=excluded.title,
                  severity=excluded.severity,
                  service_name=excluded.service_name,
                  status=excluded.status,
                  summary=excluded.summary,
                  metrics_json=excluded.metrics_json,
                  timeline_json=excluded.timeline_json,
                  whys_json=excluded.whys_json,
                  blame_findings=excluded.blame_findings,
                  action_items=excluded.action_items,
                  pipeline_log=excluded.pipeline_log,
                  reviewer_name=excluded.reviewer_name,
                  review_note=excluded.review_note,
                  approved_at=excluded.approved_at,
                  llm_mode=excluded.llm_mode,
                  updated_at=excluded.updated_at
                WHERE postmortemgraph_incidents.workspace_id = excluded.workspace_id
                """,
                (
                    row["id"],
                    row["workspace_id"],
                    row["title"],
                    row["severity"],
                    row["service_name"],
                    row["status"],
                    row["incident_date"],
                    row["default_timezone"],
                    row["raw_transcript"],
                    row["summary"],
                    json.dumps(row["metrics_json"]),
                    json.dumps(row["timeline_json"]),
                    json.dumps(row["whys_json"]),
                    json.dumps(row["blame_findings"]),
                    json.dumps(row["action_items"]),
                    json.dumps(row["pipeline_log"]),
                    row["reviewer_name"],
                    row["review_note"],
                    row["approved_at"],
                    row["llm_mode"],
                    row["created_at"],
                    row["updated_at"],
                ),
            )
            if cur.rowcount == 0:
                raise PermissionError("Incident identifier belongs to a different workspace.")
        return record

    def get_incident(self, workspace_id: str, incident_id: str) -> IncidentRecord | None:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "SELECT * FROM postmortemgraph_incidents WHERE workspace_id = ? AND id = ? LIMIT 1",
                (workspace_id, incident_id),
            )
            row = cur.fetchone()
        return _row_to_record(dict(row)) if row else None

    def list_incidents(self, workspace_id: str, limit: int = 25, offset: int = 0) -> tuple[list[IncidentRecord], int]:
        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        with self._lock, self._connect() as conn:
            total = int(
                conn.execute(
                    "SELECT COUNT(*) FROM postmortemgraph_incidents WHERE workspace_id = ?",
                    (workspace_id,),
                ).fetchone()[0]
            )
            rows = conn.execute(
                "SELECT * FROM postmortemgraph_incidents WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (workspace_id, safe_limit, safe_offset),
            ).fetchall()
        return [_row_to_record(dict(r)) for r in rows], total

    def list_action_rows(self, workspace_id: str, limit: int = 100) -> tuple[list[dict[str, Any]], int, bool]:
        safe_limit = max(1, min(limit, 500))
        with self._lock, self._connect() as conn:
            total = int(
                conn.execute(
                    "SELECT COUNT(*) FROM postmortemgraph_incidents WHERE workspace_id = ?",
                    (workspace_id,),
                ).fetchone()[0]
            )
            rows = conn.execute(
                "SELECT id, title, severity, action_items FROM postmortemgraph_incidents WHERE workspace_id = ? ORDER BY created_at DESC LIMIT ?",
                (workspace_id, safe_limit),
            ).fetchall()
        return [dict(r) for r in rows], total, total > safe_limit

    def delete_incident(self, workspace_id: str, incident_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM postmortemgraph_incidents WHERE workspace_id = ? AND id = ?",
                (workspace_id, incident_id),
            )
            return cur.rowcount > 0

    def consume_rate_limit(self, bucket: str, limit: int, window_seconds: int = 60) -> bool:
        now = time.time()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT window_start, request_count FROM postmortemgraph_rate_limits WHERE bucket = ?",
                (bucket,),
            ).fetchone()
            if not row or (now - float(row["window_start"])) >= window_seconds:
                conn.execute(
                    """
                    INSERT INTO postmortemgraph_rate_limits (bucket, window_start, request_count)
                    VALUES (?, ?, 1)
                    ON CONFLICT(bucket) DO UPDATE SET window_start=excluded.window_start, request_count=1
                    """,
                    (bucket, now),
                )
                return True
            new_count = int(row["request_count"]) + 1
            conn.execute(
                "UPDATE postmortemgraph_rate_limits SET request_count = ? WHERE bucket = ?",
                (new_count, bucket),
            )
            return new_count <= limit


class SupabaseStore:
    """Supabase PostgREST client using anonymous key + header-scoped RLS."""

    def __init__(self, url: str, anon_key: str) -> None:
        self.base_url = url.rstrip("/")
        self.anon_key = anon_key
        self._fallback_lock = threading.Lock()
        self._fallback_buckets: dict[str, tuple[float, int]] = {}

    def _headers(self, workspace_id: str | None = None, rl_bucket: str | None = None, prefer: str | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.anon_key,
            "Authorization": f"Bearer {self.anon_key}",
            "Content-Type": "application/json",
        }
        if workspace_id:
            headers["x-postmortemgraph-workspace-id"] = workspace_id
        if rl_bucket:
            headers["x-postmortemgraph-rl-bucket"] = rl_bucket
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def save_incident(self, record: IncidentRecord) -> IncidentRecord:
        row = _record_to_row(record)
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"{self.base_url}/rest/v1/postmortemgraph_incidents?on_conflict=id",
                headers=self._headers(
                    workspace_id=record.workspace_id,
                    prefer="resolution=merge-duplicates,return=representation",
                ),
                json=row,
            )
        resp.raise_for_status()
        data = resp.json()
        return _row_to_record(data[0]) if data else record

    def get_incident(self, workspace_id: str, incident_id: str) -> IncidentRecord | None:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                f"{self.base_url}/rest/v1/postmortemgraph_incidents",
                params={"id": f"eq.{incident_id}", "select": "*", "limit": "1"},
                headers=self._headers(workspace_id=workspace_id),
            )
        resp.raise_for_status()
        rows = resp.json()
        return _row_to_record(rows[0]) if rows else None

    def list_incidents(self, workspace_id: str, limit: int = 25, offset: int = 0) -> tuple[list[IncidentRecord], int]:
        safe_limit = max(1, min(limit, 100))
        safe_offset = max(0, offset)
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                f"{self.base_url}/rest/v1/postmortemgraph_incidents",
                params={
                    "select": "*",
                    "order": "created_at.desc",
                    "limit": str(safe_limit),
                    "offset": str(safe_offset),
                },
                headers=self._headers(workspace_id=workspace_id, prefer="count=exact"),
            )
        resp.raise_for_status()
        rows = resp.json()
        content_range = resp.headers.get("content-range", "")
        total = len(rows)
        if "/" in content_range:
            suffix = content_range.rsplit("/", 1)[1]
            if suffix.isdigit():
                total = int(suffix)
        return [_row_to_record(r) for r in rows], total

    def list_action_rows(self, workspace_id: str, limit: int = 100) -> tuple[list[dict[str, Any]], int, bool]:
        safe_limit = max(1, min(limit, 500))
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                f"{self.base_url}/rest/v1/postmortemgraph_incidents",
                params={
                    "select": "id,title,severity,action_items",
                    "order": "created_at.desc",
                    "limit": str(safe_limit),
                },
                headers=self._headers(workspace_id=workspace_id, prefer="count=exact"),
            )
        resp.raise_for_status()
        rows = resp.json()
        content_range = resp.headers.get("content-range", "")
        total = len(rows)
        if "/" in content_range:
            suffix = content_range.rsplit("/", 1)[1]
            if suffix.isdigit():
                total = int(suffix)
        return rows, total, total > safe_limit

    def delete_incident(self, workspace_id: str, incident_id: str) -> bool:
        with httpx.Client(timeout=10.0) as client:
            resp = client.delete(
                f"{self.base_url}/rest/v1/postmortemgraph_incidents",
                params={"id": f"eq.{incident_id}"},
                headers=self._headers(workspace_id=workspace_id, prefer="return=representation"),
            )
        resp.raise_for_status()
        return len(resp.json()) > 0

    def _consume_fallback_rate_limit(self, bucket: str, limit: int, window_seconds: int) -> bool:
        now = time.time()
        with self._fallback_lock:
            if len(self._fallback_buckets) > 1024:
                expired = [k for k, (ws, _) in self._fallback_buckets.items() if (now - ws) >= window_seconds]
                for k in expired:
                    del self._fallback_buckets[k]
            existing = self._fallback_buckets.get(bucket)
            if not existing or (now - existing[0]) >= window_seconds:
                self._fallback_buckets[bucket] = (now, 1)
                return 1 <= limit
            new_count = existing[1] + 1
            self._fallback_buckets[bucket] = (existing[0], new_count)
            return new_count <= limit

    def consume_rate_limit(self, bucket: str, limit: int, window_seconds: int = 60) -> bool:
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.post(
                    f"{self.base_url}/rest/v1/rpc/postmortemgraph_consume_rate_limit",
                    headers=self._headers(rl_bucket=bucket),
                    json={"p_bucket": bucket, "p_limit": limit, "p_window_seconds": window_seconds},
                )
            resp.raise_for_status()
            rows = resp.json()
            if isinstance(rows, list) and rows:
                return bool(rows[0].get("allowed", False))
            return self._consume_fallback_rate_limit(bucket, limit, window_seconds)
        except Exception as exc:
            logger.warning("Supabase rate-limit RPC unavailable, using local fallback limiter: %s", type(exc).__name__)
            return self._consume_fallback_rate_limit(bucket, limit, window_seconds)


class PostmortemStore:
    """Unified repository selecting Supabase Postgres or SQLite WAL automatically."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        if settings.storage_backend == "supabase":
            self.backend_name = "supabase"
            self.impl: SupabaseStore | SQLiteStore = SupabaseStore(
                settings.supabase_url,
                settings.supabase_anon_key,
            )
        else:
            self.backend_name = "sqlite"
            self.impl = SQLiteStore(settings.sqlite_path)

    def save_incident(self, record: IncidentRecord) -> IncidentRecord:
        return self.impl.save_incident(record)

    def get_incident(self, workspace_id: str, incident_id: str) -> IncidentRecord | None:
        return self.impl.get_incident(workspace_id, incident_id)

    def list_incidents(self, workspace_id: str, limit: int = 25, offset: int = 0) -> tuple[list[IncidentRecord], int]:
        return self.impl.list_incidents(workspace_id, limit=limit, offset=offset)

    def delete_incident(self, workspace_id: str, incident_id: str) -> bool:
        return self.impl.delete_incident(workspace_id, incident_id)

    def list_actions(
        self,
        workspace_id: str,
        category: str | None = None,
        priority: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> tuple[list[ActionItem], int, bool]:
        rows, total_incidents, truncated = self.impl.list_action_rows(workspace_id, limit=limit)
        actions: list[ActionItem] = []
        for row in rows:
            raw_items = row.get("action_items", [])
            if isinstance(raw_items, str):
                raw_items = json.loads(raw_items)
            for raw_item in raw_items:
                item = ActionItem.model_validate(raw_item)
                if category and item.category != category.upper():
                    continue
                if priority and item.priority != priority.upper():
                    continue
                if status and item.status != status.upper():
                    continue
                actions.append(
                    item.model_copy(
                        update={
                            "incident_id": row["id"],
                            "incident_title": row["title"],
                            "incident_severity": row["severity"],
                        }
                    )
                )
        priority_order = {"P0": 0, "P1": 1, "P2": 2}
        actions.sort(key=lambda a: (a.status == "DONE", priority_order.get(a.priority, 3), a.due_days))
        return actions, total_incidents, truncated

    def consume_rate_limit(self, bucket: str, limit: int, window_seconds: int = 60) -> bool:
        return self.impl.consume_rate_limit(bucket, limit=limit, window_seconds=window_seconds)
