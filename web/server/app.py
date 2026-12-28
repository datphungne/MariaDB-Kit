"""Local-only FastAPI console for MariaDB-KIT real 3-node practice."""
from __future__ import annotations

import asyncio
import codecs
import json
import os
import re
import select
import signal
import struct
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Literal

if os.name == "posix":
    import fcntl
    import pty
    import termios
    import tty

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from markdown_it import MarkdownIt
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "web" / "static"
sys.path.insert(0, str(ROOT))

from lib import db, progress
from lib.lab_runner import run_cleanup, run_doctor, run_setup, run_verify
from lib.labs_data import LABS, MAX_LAB, catalog_summary, get_lab

PORT = int(os.environ.get("PORT", "8766"))
JOB_TTL = 3600
MAX_TERMINALS = 4

md_renderer = MarkdownIt("commonmark", {"html": True, "breaks": False}).enable("table")


def local_origin(headers) -> bool:
    host = headers.get("host", "")
    allowed_hosts = {f"localhost:{PORT}", f"127.0.0.1:{PORT}", "testserver"}
    if host == "testserver":
        return True
    return host in allowed_hosts and headers.get("origin") == f"http://{host}"


app = FastAPI(title="MariaDB-KIT Local Lab", docs_url=None, redoc_url=None)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["127.0.0.1", "localhost", f"127.0.0.1:{PORT}", f"localhost:{PORT}", "testserver"],
)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")

_jobs: dict[str, dict] = {}
_job_lock = threading.Lock()
_busy = threading.Lock()
_terminals: set[str] = set()


@app.middleware("http")
async def protect_local_api(request: Request, call_next):
    if request.method not in ("GET", "HEAD", "OPTIONS") and not local_origin(request.headers):
        return JSONResponse({"detail": "Same-origin localhost request required"}, status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        f"connect-src 'self' ws://127.0.0.1:{PORT} ws://localhost:{PORT}; frame-ancestors 'none'"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def safe_lab(lab_id: int) -> int:
    if not 1 <= lab_id <= MAX_LAB:
        raise HTTPException(400, f"Lab must be between 1 and {MAX_LAB}")
    return lab_id


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health():
    return {"ok": True, "mode": "LOCAL_REAL_MARIADB"}


@app.get("/api/curriculum")
def curriculum():
    return catalog_summary()


@app.get("/api/progress")
def get_progress():
    return {"passed": progress.load()}


@app.get("/api/status")
def status():
    snap = db.cluster_snapshot()
    primary = snap["nodes"][0] if snap["nodes"] else {}
    return {
        "ready": snap["readyNodes"] == snap["totalNodes"],
        "connected": snap["connected"],
        "readyNodes": snap["readyNodes"],
        "nodes": snap["totalNodes"],
        "version": primary.get("version", ""),
        "activeJob": next((j["id"] for j in list(_jobs.values())[::-1] if j["state"] == "running"), None),
        "error": "" if snap["connected"] else (primary.get("error") or "MariaDB nodes unreachable"),
    }


@app.get("/api/cluster")
def cluster():
    return db.cluster_snapshot()


@app.get("/api/lab/{lab_id}")
def lab_detail(lab_id: int):
    safe_lab(lab_id)
    lab = get_lab(lab_id)
    exercises_out = []
    for ex in lab["exercises"]:
        exercises_out.append(
            {
                "id": ex["id"],
                "title": ex["title"],
                "minutes": ex["minutes"],
                "mission_html": md_renderer.render(ex["mission"]),
                "pass_when": ex["pass_when"],
                "check_cmd": ex["check_cmd"],
                "hint": ex["hint"],
                "docs": ex["docs"],
                "solution": ex["solution"],
                "knowledge_html": md_renderer.render(ex["knowledge"]),
            }
        )
    return {
        "id": lab["id"],
        "code": f"LAB {lab['id']:02d}",
        "title": lab["title"],
        "subtitle": lab["subtitle"],
        "focus": lab["focus"],
        "workspace_note": f"Lưu file kết quả vào answers/ (đường dẫn hiện tại: /workspace/answers/lab{lab['id']:02d}/answers).",
        "exercises": exercises_out,
    }


class ActionReq(BaseModel):
    action: Literal["setup", "verify", "cleanup", "doctor"]
    lab: int = Field(default=1, ge=1, le=MAX_LAB)


def _run_job(job: dict, action: str, lab_id: int) -> None:
    def emit(line: str) -> None:
        with _job_lock:
            job["output"] = (job["output"] + line + "\n")[-120_000:]

    try:
        if action == "setup":
            ok = run_setup(lab_id, emit)
            code = 0 if ok else 1
        elif action == "cleanup":
            ok = run_cleanup(lab_id, emit)
            code = 0 if ok else 1
        elif action == "doctor":
            ok = run_doctor(emit)
            code = 0 if ok else 1
        elif action == "verify":
            results = run_verify(lab_id, emit)
            progress.record_results(results)
            with _job_lock:
                job["results"] = results
            code = 0 if all(r["status"] == "PASS" for r in results) else 1
        else:
            emit(f"Unknown action: {action}")
            code = 1
    except Exception as exc:
        emit(f"ERROR: {exc}")
        code = -1
    finally:
        with _job_lock:
            job["code"] = code
            job["state"] = "finished"
            job["ended"] = time.time()
        _busy.release()


@app.post("/api/action")
def trigger_action(req: ActionReq):
    safe_lab(req.lab)
    if not _busy.acquire(blocking=False):
        raise HTTPException(409, "Another lab action is already running")
    try:
        now = time.time()
        with _job_lock:
            for key in list(_jobs):
                if _jobs[key].get("ended", now) < now - JOB_TTL:
                    del _jobs[key]
            job_id = uuid.uuid4().hex[:12]
            job = {
                "id": job_id,
                "action": req.action,
                "lab": req.lab,
                "state": "running",
                "started": now,
                "output": f"$ mariadb-kit {req.action} --lab {req.lab:02d}\n",
                "results": [],
                "code": None,
            }
            _jobs[job_id] = job
        threading.Thread(target=_run_job, args=(job, req.action, req.lab), daemon=True).start()
        return {"id": job_id}
    except Exception:
        _busy.release()
        raise


@app.get("/api/job/{job_id}")
def get_job(job_id: str):
    if not re.fullmatch(r"[a-f0-9]{12}", job_id) or job_id not in _jobs:
        raise HTTPException(404, "Unknown job")
    with _job_lock:
        return dict(_jobs[job_id])


def _clamp_dims(cols_raw, rows_raw) -> tuple[int, int]:
    try:
        cols = max(40, min(240, int(cols_raw)))
    except (TypeError, ValueError):
        cols = 110
    try:
        rows = max(12, min(80, int(rows_raw)))
    except (TypeError, ValueError):
        rows = 28
    return cols, rows


@app.websocket("/ws/terminal/{lab_id}")
async def terminal_ws(ws: WebSocket, lab_id: int):
    if not 1 <= lab_id <= MAX_LAB or not local_origin(ws.headers) or len(_terminals) >= MAX_TERMINALS:
        await ws.close(code=1008)
        return
    if os.name != "posix":
        await ws.accept()
        await ws.send_text(
            "\r\n\x1b[1;33m[MariaDB-KIT]\x1b[0m Interactive PTY requires Docker (Linux container).\r\n"
            "Run: docker compose up --build\r\n"
        )
        await ws.close()
        return

    term_id = uuid.uuid4().hex[:10]
    _terminals.add(term_id)
    master = slave = -1
    child = None
    try:
        await ws.accept()
        progress.lab_answers_dir(lab_id)
        cols, rows = _clamp_dims(ws.query_params.get("cols"), ws.query_params.get("rows"))
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        env = os.environ.copy()
        env["MARIADB_LAB"] = f"{lab_id:02d}"
        env["TERM"] = "xterm-256color"
        rcfile = "/opt/mariadb-terminal.bashrc"
        if not Path(rcfile).exists():
            rcfile = str(ROOT / "web" / "terminal.bashrc")
        child = subprocess.Popen(
            ["bash", "--noprofile", "--rcfile", rcfile, "-i"],
            stdin=slave,
            stdout=slave,
            stderr=slave,
            env=env,
            start_new_session=True,
            close_fds=True,
        )
        os.close(slave)
        slave = -1

        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        loop = asyncio.get_running_loop()

        async def read_pty():
            while True:
                rlist, _, _ = await loop.run_in_executor(None, select.select, [master], [], [], 0.15)
                if rlist:
                    try:
                        chunk = os.read(master, 4096)
                    except OSError:
                        break
                    if not chunk:
                        break
                    await ws.send_text(decoder.decode(chunk))
                elif child.poll() is not None:
                    break

        async def recv_ws():
            while True:
                msg = await ws.receive_text()
                if msg.startswith("{"):
                    try:
                        payload = json.loads(msg)
                        if payload.get("type") == "resize":
                            c, r = _clamp_dims(payload.get("cols"), payload.get("rows"))
                            fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", r, c, 0, 0))
                            continue
                    except ValueError:
                        pass
                os.write(master, msg.encode("utf-8"))

        t_read = asyncio.create_task(read_pty())
        t_recv = asyncio.create_task(recv_ws())
        done, pending = await asyncio.wait({t_read, t_recv}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            task.exception() if not task.cancelled() else None
    except WebSocketDisconnect:
        pass
    finally:
        _terminals.discard(term_id)
        if slave >= 0:
            try:
                os.close(slave)
            except OSError:
                pass
        if master >= 0:
            try:
                os.close(master)
            except OSError:
                pass
        if child is not None and child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except OSError:
                pass
            child.wait(timeout=3)
