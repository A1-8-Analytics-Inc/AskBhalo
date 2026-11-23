"""Finalize capture/ingestion rows left RUNNING after the OS process died.

Does not delete runs, artifacts, versions, or canonical rows.
A database status of RUNNING is not treated as a live worker.
"""

from __future__ import annotations

import os
import subprocess
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from data_platform.models.forecast import CaptureRun
from data_platform.models.source import SourceIngestion

ACTIVE_STATUSES = ("started", "running", "RUNNING")
INGEST_NEEDLE = "data_platform.cli ingest"
SYSTEM_RESTART = "SYSTEM_RESTART"


def live_ingest_processes(*, exclude_pid: int | None = None) -> list[dict]:
    """Return live OS processes that look like Ask Bhalo ingest workers."""
    exclude = {os.getpid(), os.getppid()}
    if exclude_pid is not None:
        exclude.add(exclude_pid)
    found: list[dict] = []
    try:
        import psutil  # type: ignore

        for proc in psutil.process_iter(["pid", "name", "cmdline"]):
            pid = proc.info["pid"]
            if pid in exclude:
                continue
            name = (proc.info.get("name") or "").lower()
            if "python" not in name:
                continue
            cmdline = " ".join(proc.info.get("cmdline") or [])
            if INGEST_NEEDLE in cmdline:
                found.append({"pid": pid, "cmdline": cmdline})
        return found
    except Exception:
        pass
    if os.name == "nt":
        script = (
            "Get-CimInstance Win32_Process | "
            "Where-Object { $_.Name -match 'python' -and $_.CommandLine -match 'data_platform\\.cli ingest' } | "
            "ForEach-Object { '{0}|{1}' -f $_.ProcessId, $_.CommandLine }"
        )
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                capture_output=True,
                text=True,
                timeout=20,
            )
        except Exception:
            return found
        for line in (result.stdout or "").splitlines():
            line = line.strip()
            if not line or "|" not in line:
                continue
            pid, cmdline = line.split("|", 1)
            if int(pid.strip()) in exclude:
                continue
            found.append({"pid": pid.strip(), "cmdline": cmdline.strip()})
        return found
    try:
        result = subprocess.run(["pgrep", "-af", INGEST_NEEDLE], capture_output=True, text=True, timeout=10)
        for line in (result.stdout or "").splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2 and int(parts[0]) not in exclude:
                found.append({"pid": parts[0], "cmdline": parts[1]})
    except Exception:
        pass
    return found


def _committed_work(run: CaptureRun) -> int:
    extra = run.extra if isinstance(run.extra, dict) else {}
    return int(
        (run.ingest_success or 0)
        + (run.known_files or 0)
        + (run.raw_artifacts_stored or 0)
        + (run.new_files or 0)
        + int(extra.get("published") or 0)
        + int(extra.get("new_artifacts") or 0)
    )


def finalize_orphaned_runs(
    session: Session,
    *,
    reason: str = SYSTEM_RESTART,
    live_processes: list[dict] | None = None,
) -> dict:
    """Mark orphaned RUNNING rows INTERRUPTED/PARTIAL. Preserve committed counters."""
    live = live_processes if live_processes is not None else live_ingest_processes()
    if live:
        return {
            "repaired_capture_runs": [],
            "repaired_ingestions": [],
            "skipped_because_live_process": True,
            "live_processes": live,
        }
    now = datetime.now(timezone.utc)
    capture_rows = []
    for run in session.scalars(select(CaptureRun).where(CaptureRun.status.in_(ACTIVE_STATUSES))).all():
        extra = dict(run.extra or {})
        lifecycle = "PARTIAL" if _committed_work(run) else "INTERRUPTED"
        extra["lifecycle"] = lifecycle
        extra["interruption_reason"] = reason
        extra["orphaned_by_system_restart"] = reason == SYSTEM_RESTART
        extra["stopped_reason"] = extra.get("stopped_reason") or reason
        run.status = "interrupted"
        run.completed_at = run.completed_at or now
        run.extra = extra
        if not run.failure_message:
            run.failure_message = f"[{reason}] Capture process not found after host restart. Committed work preserved."
        capture_rows.append(
            {
                "id": str(run.id),
                "adapter_key": run.adapter_key,
                "lifecycle": lifecycle,
                "ingest_success": run.ingest_success,
                "known_files": run.known_files,
            }
        )
    ingestion_rows = []
    for ingestion in session.scalars(
        select(SourceIngestion).where(SourceIngestion.status.in_(ACTIVE_STATUSES))
    ).all():
        published = int(ingestion.records_published or ingestion.source_records_published or 0)
        ingestion.status = "partial" if published else "interrupted"
        ingestion.completed_at = ingestion.completed_at or now
        ingestion.completeness_state = reason
        if not ingestion.error_message:
            ingestion.error_message = f"[{reason}] Ingestion process not found after host restart. Committed work preserved."
        ingestion_rows.append(
            {
                "id": str(ingestion.id),
                "source_file_name": ingestion.source_file_name,
                "status": ingestion.status,
                "records_published": published,
            }
        )
    session.flush()
    return {
        "repaired_capture_runs": capture_rows,
        "repaired_ingestions": ingestion_rows,
        "skipped_because_live_process": False,
        "live_processes": [],
        "reason": reason,
    }
