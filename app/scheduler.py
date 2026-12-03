"""Eslatmalar, kunlik xabarlar va proaktiv tekshiruvlar."""
import logging
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app import services as svc
from app.agent import run_agent
from app.db import Event, SessionLocal, Task, User
from app.timeutil import day_bounds, fmt
from app.tools import merged_events

log = logging.getLogger("scheduler")

SLOTS = {"morning": (8, 0), "noon": (12, 0), "evening": (21, 0)}  # + yakshanba 20:00 haftalik
sent: dict[tuple[int, str], str] = {}  # (user_id, tur) -> oxirgi yuborilgan sana


def reminder_kb(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Bajarildi", callback_data=f"td:{task_id}"),
        InlineKeyboardButton(text="⏰ +10 daqiqa", callback_data=f"sn:{task_id}")]])


async def send(bot, tg_id: int, text: str, kb=None) -> bool:
    try:
        await bot.send_message(tg_id, text, reply_markup=kb)
        return True
    except Exception:
        log.exception("Xabar yuborilmadi: %s", tg_id)
        return False


async def remind_tasks(bot):
    now = datetime.now(timezone.utc)
    async with SessionLocal() as s:
        q = (select(Task, User).join(User, Task.user_id == User.id)
             .where(Task.done.is_(False), Task.reminded.is_(False), Task.due_at.is_not(None),
                    Task.due_at <= now, Task.due_at > now - timedelta(days=1)))
        for task, user in (await s.execute(q)).all():
            if await send(bot, user.tg_id, f"⏰ Eslatma: {task.title}", reminder_kb(task.id)):
                task.reminded = True
        await s.commit()


async def remind_events(bot):
    now = datetime.now(timezone.utc)
    async with SessionLocal() as s:
        q = (select(Event, User).join(User, Event.user_id == User.id)
             .where(Event.reminded.is_(False), Event.start_at > now))
        for ev, user in (await s.execute(q)).all():
            if ev.start_at - timedelta(minutes=ev.remind_before_min) > now:
                continue
            mins = max(1, round((ev.start_at - now).total_seconds() / 60))
            when = fmt(ev.start_at, user.tz)[-5:]
            if await send(bot, user.tg_id, f"📅 {mins} daqiqadan keyin: {ev.title} ({when})"):
                ev.reminded = True
        await s.commit()


def overlaps(rows: list[dict]) -> list[tuple[dict, dict]]:
    out = []
    for i, a in enumerate(rows):
        a_end = a["end"] or a["start"] + timedelta(hours=1)
        out += [(a, b) for b in rows[i + 1:] if b["start"] < a_end]
    return out


async def plain_plan(s, user, day: date, title: str) -> str:
    """AI ishlamasa yuboriladigan oddiy variant."""
    a, b = day_bounds(day, user.tz)
    evs = await merged_events(s, user, a, b)
    due = await svc.tasks_due_on(s, user, day)
    free = [t for t in await svc.list_tasks(s, user) if t.due_at is None]
    lines = [title]
    if evs:
        lines += ["", "Uchrashuvlar:"] + [f"• {fmt(e['start'], user.tz)[-5:]} {e['title']}" for e in evs]
    if due:
        lines += ["", "Vazifalar:"] + [f"• {fmt(t.due_at, user.tz)[-5:]} {t.title}" for t in due]
    if free:
        lines += ["", "Muddatsiz:"] + [f"• {t.title}" for t in free[:5]]
    if len(lines) == 1:
        lines.append("Reja bo‘sh.")
    return "\n".join(lines)


async def build_text(s, user, kind: str, day: date) -> str:
    tomorrow = day + timedelta(days=1)
    if kind == "morning":
        title = "☀️ Xayrli tong! Bugungi reja"
        prompt = (f"Bugungi ({day}) kun uchun reja tuz. get_day vositasini shu sana bilan chaqir. "
                  "Uchrashuvlar va muddatli vazifalarni vaqt bo'yicha, muddatsizlarni ustuvorlik bo'yicha "
                  "joylashtir. Agar Gmail ulangan bo'lsa, check_email bilan eng muhim 3 tagacha xatni "
                  "bir qatordan yoz (ulanmagan bo'lsa, buni tilga olma). Qisqa va aniq yoz.")
    else:
        title = "🌙 Kun xulosasi"
        prompt = (f"Kunni yakunla ({day}). list_tasks vositasini only_open=false bilan chaqirib "
                  "nechta vazifa bajarilganini ayt. get_day bilan bugun bajarilmay qolganlarni, "
                  f"keyin {tomorrow} uchun ertangi rejani ko'r. Qisqa umumlashtir va ertaga uchun "
                  "1-2 ta tavsiya ber.")
    try:
        return await run_agent(s, user, prompt)
    except Exception:
        log.exception("AI reja xatosi, oddiy variant yuboriladi")
        return await plain_plan(s, user, day, title)


async def tomorrow_conflicts(s, user, day: date) -> str:
    a, b = day_bounds(day, user.tz)
    pairs = overlaps(await merged_events(s, user, a, b))
    if not pairs:
        return ""
    lines = [f"{x['title']} ({fmt(x['start'], user.tz)[-5:]}) va {y['title']} ({fmt(y['start'], user.tz)[-5:]})"
             for x, y in pairs[:3]]
    return "\n\n⚠️ Ertaga to‘qnashuv bor:\n" + "\n".join(f"• {l}" for l in lines)


async def noon_text(s, user, now) -> str | None:
    late = [t for t in await svc.list_tasks(s, user) if t.due_at and t.due_at < now]
    if not late:
        return None
    return "⚠️ Muddati o‘tgan vazifalar:\n" + "\n".join(
        f"• {t.title} ({fmt(t.due_at, user.tz)})" for t in late[:5])


async def weekly_text(s, user) -> str:
    st = await svc.week_stats(s, user)
    return (f"📊 Haftalik hisobot\n✅ Bajarilgan: {st['done']}\n"
            f"📌 Ochiq: {st['open']}\n⚠️ Muddati o‘tgan: {st['overdue']}")


def due_slot(user, now_utc: datetime) -> str | None:
    local = now_utc.astimezone(ZoneInfo(user.tz))
    mins = local.hour * 60 + local.minute
    for kind, (hh, mm) in SLOTS.items():
        if hh * 60 + mm <= mins < hh * 60 + mm + 10:
            return kind
    if local.weekday() == 6 and 20 * 60 <= mins < 20 * 60 + 10:
        return "weekly"
    return None


async def make_message(s, user, kind: str, day: date, now) -> str | None:
    if kind == "noon":
        return await noon_text(s, user, now)
    if kind == "weekly":
        return await weekly_text(s, user)
    if not await svc.events_on(s, user, day) and not await svc.list_tasks(s, user):
        return None  # bo'sh foydalanuvchiga bekor xabar yubormaymiz
    text = await build_text(s, user, kind, day)
    if kind == "evening":
        text += await tomorrow_conflicts(s, user, day + timedelta(days=1))
    return text


async def daily_messages(bot):
    now = datetime.now(timezone.utc)
    async with SessionLocal() as s:
        for user in (await s.scalars(select(User))).all():
            kind = due_slot(user, now)
            day = now.astimezone(ZoneInfo(user.tz)).date()
            if not kind or sent.get((user.id, kind)) == day.isoformat():
                continue
            text = await make_message(s, user, kind, day, now)
            if text is None or await send(bot, user.tg_id, text):
                sent[(user.id, kind)] = day.isoformat()


async def tick(bot):
    for job in (remind_tasks, remind_events, daily_messages):
        try:
            await job(bot)
        except Exception:
            log.exception("Scheduler xatosi: %s", job.__name__)


def setup_scheduler(bot) -> AsyncIOScheduler:
    sch = AsyncIOScheduler(timezone="UTC")
    sch.add_job(tick, "interval", seconds=60, args=[bot], max_instances=1, coalesce=True, id="tick")
    return sch