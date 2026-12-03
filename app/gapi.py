"""Google OAuth (bir nechta akkaunt) + Calendar + Gmail. Oddiy REST, httpx orqali."""
import asyncio
import base64
import hashlib
import hmac
import logging
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import urlencode

import httpx
from sqlalchemy import delete, select

from app.config import settings
from app.crypto import dec, enc
from app.db import GoogleLink

log = logging.getLogger("gapi")

SCOPES = " ".join([
    "openid", "email", "profile",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",  # faqat qoralama uchun
])
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO = "https://openidconnect.googleapis.com/v1/userinfo"
CAL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"


class NotLinked(Exception):
    pass


def redirect_uri() -> str:
    return settings.public_url.rstrip("/") + "/auth/google/callback"


def _sig(payload: str) -> str:
    return hmac.new(settings.bot_token.encode(), payload.encode(), hashlib.sha256).hexdigest()[:24]


def make_state(tg_id: int) -> str:
    ts = int(time.time())
    return f"{tg_id}.{ts}.{_sig(f'{tg_id}.{ts}')}"


def read_state(state: str) -> int | None:
    try:
        tg_id, ts, sig = state.split(".")
        if not hmac.compare_digest(sig, _sig(f"{tg_id}.{ts}")) or time.time() - int(ts) > 900:
            return None
        return int(tg_id)
    except ValueError:
        return None


def auth_url(tg_id: int) -> str:
    q = {"client_id": settings.google_client_id, "redirect_uri": redirect_uri(),
         "response_type": "code", "scope": SCOPES, "access_type": "offline",
         "prompt": "select_account consent",  # boshqa Gmail tanlash imkoni
         "state": make_state(tg_id)}
    return f"{AUTH_URL}?{urlencode(q)}"


async def exchange_code(code: str) -> dict:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(TOKEN_URL, data={
            "code": code, "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": redirect_uri(), "grant_type": "authorization_code"})
    r.raise_for_status()
    return r.json()


async def ghttp(token: str, method: str, url: str, **kw) -> dict:
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.request(method, url, headers={"Authorization": f"Bearer {token}"}, **kw)
    if r.status_code == 204:
        return {}
    if r.status_code >= 400:
        raise RuntimeError(f"Google {r.status_code}: {r.text[:200]}")
    return r.json()


# ---------- akkauntlar ----------
async def links(s, user) -> list[GoogleLink]:
    q = select(GoogleLink).where(GoogleLink.user_id == user.id).order_by(GoogleLink.id)
    return list((await s.scalars(q)).all())


async def is_linked(s, user) -> bool:
    return bool(await links(s, user))


async def _link_by_id(s, user, link_id) -> GoogleLink:
    link = await s.scalar(select(GoogleLink).where(
        GoogleLink.id == int(link_id), GoogleLink.user_id == user.id))
    if not link:
        raise NotLinked()
    return link


async def save_link(s, user, tok: dict) -> GoogleLink:
    info = await ghttp(tok["access_token"], "GET", USERINFO)
    email = info["email"].lower()
    link = await s.scalar(select(GoogleLink).where(
        GoogleLink.user_id == user.id, GoogleLink.email == email))
    if not link:
        if not tok.get("refresh_token"):
            raise RuntimeError("refresh_token kelmadi")
        link = GoogleLink(user_id=user.id, email=email, refresh_token_enc=enc(tok["refresh_token"]))
        s.add(link)
    elif tok.get("refresh_token"):
        link.refresh_token_enc = enc(tok["refresh_token"])
    link.name = info.get("name", "")
    link.picture = info.get("picture", "")
    link.access_token_enc = enc(tok["access_token"])
    link.expires_at = datetime.now(timezone.utc) + timedelta(seconds=tok.get("expires_in", 3600) - 60)
    await s.commit()
    return link


async def unlink(s, user, link_id: int | None = None) -> None:
    q = delete(GoogleLink).where(GoogleLink.user_id == user.id)
    if link_id:
        q = q.where(GoogleLink.id == link_id)
    await s.execute(q)
    await s.commit()


async def get_access(s, link: GoogleLink) -> str:
    if link.access_token_enc and link.expires_at and link.expires_at > datetime.now(timezone.utc):
        return dec(link.access_token_enc)
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(TOKEN_URL, data={
            "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
            "refresh_token": dec(link.refresh_token_enc), "grant_type": "refresh_token"})
    if r.status_code != 200:  # ruxsat bekor qilingan yoki muddati o'tgan
        raise NotLinked()
    tok = r.json()
    link.access_token_enc = enc(tok["access_token"])
    link.expires_at = datetime.now(timezone.utc) + timedelta(seconds=tok.get("expires_in", 3600) - 60)
    await s.commit()
    return tok["access_token"]


async def _primary_token(s, user) -> str:
    ls = await links(s, user)
    if not ls:
        raise NotLinked()
    return await get_access(s, ls[0])  # Calendar birinchi ulangan akkaunt bilan ishlaydi


# ---------- Calendar ----------
def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


async def cal_list(s, user, start: datetime, end: datetime) -> list[dict]:
    token = await _primary_token(s, user)
    d = await ghttp(token, "GET", CAL, params={
        "timeMin": start.isoformat(), "timeMax": end.isoformat(),
        "singleEvents": "true", "orderBy": "startTime", "maxResults": 50})
    out = []
    for it in d.get("items", []):
        if "dateTime" not in it.get("start", {}):
            continue  # butun kunlik tadbirlar o'tkazib yuboriladi
        out.append({"id": it["id"], "title": it.get("summary", "(nomsiz)"),
                    "start": _dt(it["start"]["dateTime"]), "end": _dt(it["end"]["dateTime"])})
    return out


async def cal_create(s, user, title: str, start: datetime, end: datetime) -> str:
    token = await _primary_token(s, user)
    d = await ghttp(token, "POST", CAL, json={
        "summary": title,
        "start": {"dateTime": start.isoformat(), "timeZone": user.tz},
        "end": {"dateTime": end.isoformat(), "timeZone": user.tz}})
    return d["id"]


async def cal_delete(s, user, event_id: str) -> None:
    token = await _primary_token(s, user)
    await ghttp(token, "DELETE", f"{CAL}/{event_id}")


# ---------- Gmail ----------
def _acc(link: GoogleLink) -> dict:
    return {"id": link.id, "email": link.email, "name": link.name, "picture": link.picture}


async def _mail_for(token: str, link: GoogleLink, query: str, limit: int) -> list[dict]:
    d = await ghttp(token, "GET", f"{GMAIL}/messages", params={"q": query, "maxResults": limit})

    async def one(mid: str) -> dict:
        x = await ghttp(token, "GET", f"{GMAIL}/messages/{mid}", params={
            "format": "metadata", "metadataHeaders": ["From", "Subject"]})
        hd = {h["name"].lower(): h["value"] for h in x["payload"]["headers"]}
        return {"id": f"{link.id}:{mid}", "from": hd.get("from", ""), "subject": hd.get("subject", ""),
                "snippet": x.get("snippet", ""), "ts": int(x.get("internalDate", 0)),
                "account": _acc(link)}

    return list(await asyncio.gather(*[one(m["id"]) for m in d.get("messages", [])]))


async def mail_list(s, user, query: str = "is:unread newer_than:3d", limit: int = 8) -> list[dict]:
    ls = await links(s, user)
    if not ls:
        raise NotLinked()
    out: list[dict] = []
    for link in ls:  # har bir akkaunt alohida: biri ishlamasa, qolganlari ishlayveradi
        try:
            token = await get_access(s, link)
            out += await _mail_for(token, link, query, limit)
        except Exception:
            log.exception("Gmail o'qilmadi: %s", link.email)
    return sorted(out, key=lambda m: -m["ts"])


def _body(part: dict) -> str:
    data = part.get("body", {}).get("data")
    if part.get("mimeType") == "text/plain" and data:
        return base64.urlsafe_b64decode(data + "==").decode("utf-8", "replace")
    for sub in part.get("parts") or []:
        text = _body(sub)
        if text:
            return text
    return ""


async def mail_get(s, user, msg_id: str) -> dict:
    link_id, _, mid = msg_id.partition(":")
    link = await _link_by_id(s, user, link_id)
    token = await get_access(s, link)
    x = await ghttp(token, "GET", f"{GMAIL}/messages/{mid}", params={"format": "full"})
    hd = {h["name"].lower(): h["value"] for h in x["payload"]["headers"]}
    return {"id": mid, "link_id": link.id, "thread": x.get("threadId"),
            "from": hd.get("reply-to") or hd.get("from", ""),
            "subject": hd.get("subject", ""), "message_id": hd.get("message-id", ""),
            "body": _body(x["payload"]) or x.get("snippet", "")}


async def mail_draft(s, user, m: dict, text: str) -> dict:
    link = await _link_by_id(s, user, m["link_id"])
    token = await get_access(s, link)
    em = EmailMessage()
    em["To"] = m["from"]
    em["Subject"] = m["subject"] if m["subject"].lower().startswith("re:") else "Re: " + m["subject"]
    if m["message_id"]:
        em["In-Reply-To"] = m["message_id"]
        em["References"] = m["message_id"]
    em.set_content(text)
    raw = base64.urlsafe_b64encode(em.as_bytes()).decode()
    return await ghttp(token, "POST", f"{GMAIL}/drafts",
                       json={"message": {"raw": raw, "threadId": m["thread"]}})
