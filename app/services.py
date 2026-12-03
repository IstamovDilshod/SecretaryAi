from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import Event, Memory, Task, User
from app.timeutil import day_bounds, fmt, parse_local, valid_tz  # noqa: F401

UTC = timezone.utc


async def get_or_create_user(s: AsyncSession, tg_id: int, name: str = "") -> User:
    user = await s.scalar(select(User).where(User.tg_id == tg_id))
    if not user:
        user = User(tg_id=tg_id, name=name)
        s.add(user)
        await s.commit()
    return user


async def set_timezone(s, user, tz: str) -> bool:
    if not valid_tz(tz):
        return False
    user.tz = tz
    s.add(user)
    await s.commit()
    return True


# ---------- vazifalar ----------
async def add_task(s, user, title, due_at=None, priority=2) -> Task:
    task = Task(user_id=user.id, title=title, priority=priority,
                due_at=parse_local(due_at, user.tz) if due_at else None)
    s.add(task)
    await s.commit()
    return task


async def list_tasks(s, user, only_open=True) -> list[Task]:
    q = select(Task).where(Task.user_id == user.id)
    if only_open:
        q = q.where(Task.done.is_(False))
    q = q.order_by(Task.priority, Task.due_at.nulls_last(), Task.id)
    return list((await s.scalars(q)).all())


async def get_task(s, user, task_id: int) -> Task | None:
    return await s.scalar(select(Task).where(Task.id == task_id, Task.user_id == user.id))


async def set_done(s, user, task_id: int, done: bool = True) -> Task | None:
    task = await get_task(s, user, task_id)
    if task:
        task.done = done
        task.completed_at = datetime.now(UTC) if done else None
        await s.commit()
    return task


async def update_task(s, user, task_id, title=None, due_at=None, priority=None) -> Task | None:
    task = await get_task(s, user, task_id)
    if not task:
        return None
    if title:
        task.title = title
    if due_at:
        task.due_at = parse_local(due_at, user.tz)
        task.reminded = False
    if priority:
        task.priority = priority
    await s.commit()
    return task


async def snooze_task(s, user, task_id: int, minutes: int = 10) -> Task | None:
    task = await get_task(s, user, task_id)
    if task:
        task.due_at = datetime.now(UTC) + timedelta(minutes=minutes)
        task.reminded = False
        await s.commit()
    return task


async def delete_task(s, user, task_id: int) -> Task | None:
    task = await get_task(s, user, task_id)
    if task:
        await s.delete(task)
        await s.commit()
    return task


async def tasks_due_on(s, user, day: date) -> list[Task]:
    a, b = day_bounds(day, user.tz)
    q = select(Task).where(Task.user_id == user.id, Task.done.is_(False),
                           Task.due_at >= a, Task.due_at < b)
    return list((await s.scalars(q.order_by(Task.due_at))).all())


# ---------- uchrashuvlar ----------
async def add_event(s, user, title, start_at, end_at=None, remind_before_min=30) -> Event:
    ev = Event(user_id=user.id, title=title, start_at=parse_local(start_at, user.tz),
               end_at=parse_local(end_at, user.tz) if end_at else None,
               remind_before_min=remind_before_min)
    s.add(ev)
    await s.commit()
    return ev


async def get_event(s, user, event_id: int) -> Event | None:
    return await s.scalar(select(Event).where(Event.id == event_id, Event.user_id == user.id))


async def events_between(s, user, a: datetime, b: datetime) -> list[Event]:
    q = select(Event).where(Event.user_id == user.id, Event.start_at >= a, Event.start_at < b)
    return list((await s.scalars(q.order_by(Event.start_at))).all())


async def events_on(s, user, day: date) -> list[Event]:
    a, b = day_bounds(day, user.tz)
    return await events_between(s, user, a, b)


async def local_conflicts(s, user, start: datetime, end: datetime) -> list[Event]:
    near = await events_between(s, user, start - timedelta(hours=6), end)
    return [e for e in near
            if e.start_at < end and (e.end_at or e.start_at + timedelta(hours=1)) > start]


async def delete_event(s, user, event_id: int) -> Event | None:
    ev = await get_event(s, user, event_id)
    if ev:
        await s.delete(ev)
        await s.commit()
    return ev


async def reschedule_event(s, user, event_id, start_at, end_at=None) -> Event | None:
    ev = await get_event(s, user, event_id)
    if not ev:
        return None
    ev.start_at = parse_local(start_at, user.tz)
    ev.end_at = parse_local(end_at, user.tz) if end_at else None
    ev.reminded = False
    await s.commit()
    return ev


# ---------- xotira ----------
async def add_memory(s, user, text_: str) -> Memory:
    m = Memory(user_id=user.id, text=text_[:300])
    s.add(m)
    await s.commit()
    return m


async def list_memory(s, user) -> list[Memory]:
    q = select(Memory).where(Memory.user_id == user.id).order_by(Memory.id).limit(30)
    return list((await s.scalars(q)).all())


async def delete_memory(s, user, memory_id: int) -> bool:
    m = await s.scalar(select(Memory).where(Memory.id == memory_id, Memory.user_id == user.id))
    if m:
        await s.delete(m)
        await s.commit()
    return bool(m)


# ---------- statistika ----------
async def week_stats(s, user) -> dict:
    now = datetime.now(ZoneInfo(user.tz))
    a, _ = day_bounds((now - timedelta(days=now.weekday())).date(), user.tz)
    done = (await s.scalars(select(Task.id).where(
        Task.user_id == user.id, Task.completed_at >= a))).all()
    open_ = await list_tasks(s, user)
    overdue = [t for t in open_ if t.due_at and t.due_at < datetime.now(UTC)]
    return {"done": len(done), "open": len(open_), "overdue": len(overdue)}