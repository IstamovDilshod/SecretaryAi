"""Mini App API (Telegram initData bilan himoyalangan) va Google OAuth callback."""
import hashlib
import hmac
import json
import logging
import re
import time
from datetime import date, datetime
from urllib.parse import parse_qsl
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app import agent, gapi, llm
from app import services as svc
from app.config import settings
from app.db import SessionLocal
from app.timeutil import day_bounds, fmt, valid_tz
from app.tools import dispatch, merged_events

log = logging.getLogger("api")
router = APIRouter(prefix="/api")
auth_router = APIRouter()


def check_init_data(init_data: str) -> dict:
    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received = parsed.pop("hash", None)
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret = hmac.new(b"WebAppData", settings.bot_token.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, data_check.encode(), hashlib.sha256).hexdigest()
    if not received or not hmac.compare_digest(calc, received):
        raise HTTPException(401, "initData noto'g'ri")
    if time.time() - int(parsed.get("auth_date", 0)) > 86400:
        raise HTTPException(401, "initData eskirgan")
    return json.loads(parsed["user"])


async def current(x_init_data: str = Header(...)):
    tg = check_init_data(x_init_data)
    async with SessionLocal() as s:
        user = await svc.get_or_create_user(s, tg["id"], tg.get("first_name", ""))
        yield s, user


class TaskIn(BaseModel):
    title: str
    due_at: str | None = None
    priority: int = 2


class EventIn(BaseModel):
    title: str
    start_at: str
    end_at: str | None = None


class ChatIn(BaseModel):
    text: str


class RegisterIn(BaseModel):
    full_name: str
    phone: str = ""
    tz: str


def task_dict(t, tz):
    return {"id": t.id, "title": t.title, "due": fmt(t.due_at, tz),
            "priority": t.priority, "done": t.done}


# ---------- profil va ro'yxatdan o'tish ----------
def profile(user) -> dict:
    return {"registered": bool(user.registered), "full_name": user.full_name or user.name or "",
            "phone": user.phone or "", "tz": user.tz}


@router.get("/me")
async def me(ctx=Depends(current)):
    _, user = ctx
    return profile(user)


@router.post("/register")
async def register(body: RegisterIn, request: Request, ctx=Depends(current)):
    s, user = ctx
    name = " ".join(body.full_name.split())[:100]
    if len(name) < 2:
        raise HTTPException(400, "Ism juda qisqa")
    phone = re.sub(r"[^\d+]", "", body.phone)[:20]
    if phone and not re.fullmatch(r"\+?\d{7,15}", phone):
        raise HTTPException(400, "Telefon raqami noto'g'ri")
    if not valid_tz(body.tz):
        raise HTTPException(400, "Vaqt zonasi noto'g'ri")
    user.full_name, user.phone, user.tz, user.registered = name, phone, body.tz, True
    s.add(user)
    await s.commit()
    try:
        await request.app.state.bot.send_message(
            user.tg_id, f"✅ Ro‘yxatdan o‘tdingiz, {name.split()[0]}! Endi menga yozing yoki ovozli xabar yuboring.")
    except Exception:
        pass
    return profile(user)


# ---------- vazifa va kalendar ----------
@router.get("/today")
async def today(ctx=Depends(current)):
    s, user = ctx
    day = datetime.now(ZoneInfo(user.tz)).date()
    a, b = day_bounds(day, user.tz)
    evs = await merged_events(s, user, a, b)
    return {
        "events": [{"id": e["id"], "title": e["title"], "time": fmt(e["start"], user.tz)[-5:],
                    "date": fmt(e["start"], user.tz)[:10]} for e in evs],
        "tasks": [task_dict(t, user.tz) for t in await svc.list_tasks(s, user, only_open=False)],
    }


@router.get("/month")
async def month(y: int, m: int, ctx=Depends(current)):
    if not 1 <= m <= 12:
        raise HTTPException(400)
    s, user = ctx
    a, _ = day_bounds(date(y, m, 1), user.tz)
    b, _ = day_bounds(date(y + (m == 12), m % 12 + 1, 1), user.tz)
    items = []
    for e in await merged_events(s, user, a, b):
        f = fmt(e["start"], user.tz)
        items.append({"date": f[:10], "kind": "meeting", "title": e["title"], "time": f[-5:]})
    for t in await svc.list_tasks(s, user):
        if t.due_at and a <= t.due_at < b:
            f = fmt(t.due_at, user.tz)
            items.append({"date": f[:10], "kind": "deadline", "title": t.title, "time": f[-5:]})
    return {"items": items}


@router.post("/tasks")
async def create_task(body: TaskIn, ctx=Depends(current)):
    s, user = ctx
    return task_dict(await svc.add_task(s, user, body.title, body.due_at, body.priority), user.tz)


@router.post("/tasks/{task_id}/done")
async def mark_done(task_id: int, done: bool = True, ctx=Depends(current)):
    s, user = ctx
    t = await svc.set_done(s, user, task_id, done)
    if not t:
        raise HTTPException(404)
    return task_dict(t, user.tz)


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, ctx=Depends(current)):
    s, user = ctx
    if not await svc.delete_task(s, user, task_id):
        raise HTTPException(404)
    return {"ok": True}


@router.post("/events")
async def create_event(body: EventIn, ctx=Depends(current)):
    s, user = ctx
    return await dispatch("create_event", body.model_dump(exclude_none=True), s, user)


# ---------- Google akkauntlar va pochta ----------
def google_ready() -> bool:
    return bool(settings.public_url and settings.google_client_id and settings.token_key)


@router.get("/accounts")
async def accounts(ctx=Depends(current)):
    s, user = ctx
    return {"configured": google_ready(),
            "accounts": [{"id": a.id, "email": a.email, "name": a.name, "picture": a.picture}
                         for a in await gapi.links(s, user)]}


@router.get("/accounts/connect")
async def connect_url(ctx=Depends(current)):
    _, user = ctx
    if not google_ready():
        raise HTTPException(400, "Google sozlanmagan")
    return {"url": gapi.auth_url(user.tg_id)}


@router.delete("/accounts/{link_id}")
async def remove_account(link_id: int, ctx=Depends(current)):
    s, user = ctx
    await gapi.unlink(s, user, link_id)
    return {"ok": True}


@router.get("/inbox")
async def inbox(ctx=Depends(current)):
    s, user = ctx
    try:
        return {"linked": True, "emails": await gapi.mail_list(s, user, limit=8)}
    except gapi.NotLinked:
        return {"linked": False, "emails": []}
    except Exception:
        log.exception("Inbox xatosi")
        return {"linked": True, "emails": []}


@router.post("/inbox/{msg_id}/draft")
async def draft(msg_id: str, ctx=Depends(current)):
    s, user = ctx
    r = await dispatch("draft_email_reply",
                       {"message_id": msg_id, "guidance": "Write a short, polite reply"}, s, user)
    if "error" in r:
        raise HTTPException(400, r["error"])
    return r


# ---------- AI chat va ovoz ----------
@router.post("/chat")
async def chat(body: ChatIn, ctx=Depends(current)):
    s, user = ctx
    text = body.text.strip()[:2000]
    if not text:
        raise HTTPException(400)
    hist = list(agent.history[user.tg_id])
    try:
        answer = await agent.run_agent(s, user, text, hist)
    except Exception:
        log.exception("Chat xatosi")
        raise HTTPException(500, "AI xatosi")
    agent.history[user.tg_id].extend([{"role": "user", "content": text},
                                      {"role": "assistant", "content": answer}])
    return {"answer": answer}


@router.post("/voice")
async def voice(request: Request, ctx=Depends(current)):
    data = await request.body()
    if not data or len(data) > 5_000_000:
        raise HTTPException(400, "Ovoz bo'sh yoki juda katta")
    mime = request.headers.get("content-type", "audio/wav").split(";")[0]
    try:
        return {"text": await llm.transcribe_bytes(data, mime)}
    except Exception:
        log.exception("Ovoz xatosi")
        raise HTTPException(500, "Ovozni taniy olmadim")


@auth_router.get("/auth/google/callback")
async def google_callback(request: Request, code: str | None = None, state: str = "",
                          error: str | None = None):
    tg_id = gapi.read_state(state)
    if error or not code or not tg_id:
        return HTMLResponse("Ulash bekor qilindi yoki havola eskirgan. Botda /connect ni qayta bosing.", 400)
    try:
        tok = await gapi.exchange_code(code)
        async with SessionLocal() as s:
            user = await svc.get_or_create_user(s, tg_id)
            link = await gapi.save_link(s, user, tok)
    except Exception:
        log.exception("Google callback xatosi")
        return HTMLResponse("Ulashda xatolik. Botda /connect ni qayta bosing.", 500)
    try:
        await request.app.state.bot.send_message(tg_id, f"✅ Google ulandi: {link.email}")
    except Exception:
        pass
    return HTMLResponse("<h2>Ulandi ✅</h2><p>Telegramga qaytishingiz mumkin.</p>")
