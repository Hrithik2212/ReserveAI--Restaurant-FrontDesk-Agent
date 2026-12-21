"""FastAPI backend exposing the GoodFoods Hearth USER_MESSAGE flow."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agent.proactive_triggers import (
    scan_abandoned_threads,
    scan_winback_candidates,
)
from agent.scheduler import (
    fire_scheduled_event,
    list_scheduled_events,
    process_due_events,
)
from agent.service import (
    DEMO_GUEST_PRESETS,
    create_conversation,
    find_user_by_phone,
    get_conversation_detail,
    handle_user_message,
    list_available_models,
    list_conversations,
    login_or_create_user,
    normalize_phone_e164,
    sanitize_guest_name,
)
from db import ensure_message_columns, get_conn
from tools.memory import delete_memory, list_memories
from tools.reactions import react_to_message

logger = logging.getLogger(__name__)


async def _scheduler_loop(poll_seconds: float) -> None:
    proactive_scan = (os.environ.get("PROACTIVE_SCAN_ENABLED") or "false").strip().lower() in ("1", "true", "yes")
    while True:
        try:
            if proactive_scan:
                await asyncio.to_thread(scan_abandoned_threads)
                await asyncio.to_thread(scan_winback_candidates)
            summary = await asyncio.to_thread(process_due_events)
            if summary.get("claimed"):
                logger.info(
                    "Scheduler processed %s event(s): sent=%s cancelled=%s skipped=%s errors=%s",
                    summary["claimed"],
                    summary["sent"],
                    summary["cancelled"],
                    summary["skipped"],
                    len(summary["errors"]),
                )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Scheduler poll error: %s: %s", type(exc).__name__, exc)
        await asyncio.sleep(poll_seconds)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_message_columns()
    enabled = (os.environ.get("SCHEDULER_ENABLED") or "true").strip().lower() not in ("0", "false", "no")
    poll_seconds = max(5.0, float(os.environ.get("SCHEDULER_POLL_SECONDS") or "30"))
    task: asyncio.Task | None = None
    if enabled:
        task = asyncio.create_task(_scheduler_loop(poll_seconds))
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title="GoodFoods Hearth API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LoginRequest(BaseModel):
    phone: str = Field(..., min_length=8)
    name: str | None = None
    channel: Literal["web", "imessage"] = "web"


class CreateConversationRequest(BaseModel):
    user_id: str
    title: str = "New conversation"


class SendMessageRequest(BaseModel):
    text: str = Field(..., min_length=1)
    channel: Literal["web", "imessage"] = "web"
    provider: str | None = None
    model: str | None = None


class ReactionRequest(BaseModel):
    reaction: str
    action: Literal["set", "remove"] = "set"
    channel: Literal["web", "imessage"] = "web"


@app.get("/api/health")
def health():
    counts = {}
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM venues) AS venues,
                    (SELECT COUNT(*) FROM menu_items) AS menu_items,
                    (SELECT COUNT(*) FROM users) AS users,
                    (SELECT COUNT(*) FROM conversations) AS conversations,
                    (SELECT COUNT(*) FROM messages) AS messages
                """
            )
            counts = cur.fetchone()
    models_info = list_available_models()
    return {
        "ok": True,
        "db": counts,
        "defaultProvider": models_info["defaultProvider"],
        "defaultModel": models_info["defaultModel"],
        "hasLiveProvider": models_info["hasLiveProvider"],
    }


@app.get("/api/models")
def get_models():
    return list_available_models()


@app.get("/api/auth/presets")
def get_demo_presets():
    return {"presets": list(DEMO_GUEST_PRESETS)}


@app.post("/api/auth/login")
def login(req: LoginRequest):
    try:
        existing = find_user_by_phone(req.phone)
        if existing is not None:
            return {"user": existing, "needsName": False, "isNewUser": False}

        clean_name = sanitize_guest_name(req.name)
        if not clean_name:
            return {
                "needsName": True,
                "isNewUser": True,
                "phone": normalize_phone_e164(req.phone),
            }

        user = login_or_create_user(req.phone, clean_name, channel=req.channel)
        return {"user": user, "needsName": False, "isNewUser": True}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/conversations")
def get_conversations(user_id: str = Query(...)):
    try:
        return {"conversations": list_conversations(user_id)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/conversations")
def new_conversation(req: CreateConversationRequest):
    try:
        conv = create_conversation(req.user_id, title=req.title)
        return {"conversation": conv}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/conversations/{conversation_id}")
def conversation_detail(conversation_id: str):
    conv = get_conversation_detail(conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"conversation": conv}


@app.post("/api/conversations/{conversation_id}/messages")
def send_message(conversation_id: str, req: SendMessageRequest):
    try:
        return handle_user_message(
            conversation_id,
            req.text,
            channel=req.channel,
            provider=req.provider,
            model=req.model,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Turn failed: {type(exc).__name__}: {exc}") from exc


@app.post("/api/messages/{message_id}/reaction")
def set_message_reaction(message_id: str, req: ReactionRequest):
    res = react_to_message(
        message_id=message_id,
        reaction=req.reaction,
        action=req.action,
        actor="user",
        channel=req.channel,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error") or "Reaction failed")
    return res


@app.get("/api/memories")
def get_memories(
    user_id: str = Query(...),
    include_inactive: bool = Query(default=False),
):
    res = list_memories(user_id=user_id, include_inactive=include_inactive)
    if not res.get("ok"):
        raise HTTPException(status_code=404, detail=res.get("error") or "User not found")
    return res["data"]


@app.delete("/api/memories/{memory_id}")
def remove_memory(memory_id: str, user_id: str = Query(...)):
    res = delete_memory(user_id=user_id, memory_id=memory_id)
    if not res.get("ok"):
        status = 400 if "Invalid" in (res.get("error") or "") else 404
        raise HTTPException(status_code=status, detail=res.get("error") or "Memory not found")
    return res["data"]


@app.get("/api/scheduled-events")
def get_scheduled_events(
    user_id: str | None = Query(default=None),
    reservation_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
):
    try:
        return {
            "events": list_scheduled_events(
                user_id=user_id,
                reservation_id=reservation_id,
                status=status,
                limit=limit,
            )
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/scheduled-events/run-due")
def run_due_scheduled_events(limit: int = Query(default=10, ge=1, le=50)):
    return process_due_events(limit=limit)


@app.post("/api/scheduled-events/{event_id}/fire")
def force_fire_scheduled_event(event_id: str, channel: Literal["web", "imessage"] = "web"):
    try:
        return fire_scheduled_event(event_id, force=True, channel=channel)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Trigger fire failed: {type(exc).__name__}: {exc}") from exc


@app.post("/api/proactive/scan-abandoned")
def trigger_scan_abandoned(
    conversation_id: str | None = Query(default=None),
    min_idle_minutes: int = Query(default=120, ge=0, le=10080),
    force_due: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
):
    try:
        return scan_abandoned_threads(
            conversation_id=conversation_id,
            min_idle_minutes=min_idle_minutes,
            force_due=force_due,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Scan failed: {type(exc).__name__}: {exc}") from exc


@app.post("/api/proactive/scan-winback")
def trigger_scan_winback(
    user_id: str | None = Query(default=None),
    min_days: int = Query(default=21, ge=0, le=365),
    max_days: int = Query(default=30, ge=1, le=365),
    force_due: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
):
    try:
        return scan_winback_candidates(
            user_id=user_id,
            min_days=min_days,
            max_days=max_days,
            force_due=force_due,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Scan failed: {type(exc).__name__}: {exc}") from exc
