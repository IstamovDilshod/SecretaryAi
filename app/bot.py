import logging
import tempfile
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup,
                           Message, WebAppInfo)

from app import gapi, llm
from app import services as svc
from app.agent import history as memory
from app.agent import run_agent
from app.config import settings
from app.db import SessionLocal
from app.scheduler import build_text

log = logging.getLogger("bot")
router = Router()

ZONES = [("Toshkent", "Asia/Tashkent"), ("Moskva", "Europe/Moscow"),
         ("Olmaota", "Asia/Almaty"), ("Istanbul", "Europe/Istanbul")]
MAX_VOICE_SEC = 120


def open_btn() -> list:
    if not settings.app_url:
        return []
    return [InlineKeyboardButton(text="Open", web_app=WebAppInfo(url=settings.app_url))]


def tz_kb(with_open: bool = False) -> InlineKeyboardMarkup:
    b = [InlineKeyboardButton(text=n, callback_data=f"tz:{z}") for n, z in ZONES]
    rows = [b[:2], b[2:]]
    if with_open and settings.app_url:
        rows.append(open_btn())
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def load_user(s, tg_user):
    return await svc.get_or_create_user(s, tg_user.id, tg_user.full_name)


@router.message(CommandStart())
async def start(m: Message):
    async with SessionLocal() as s:
        user = await load_user(s, m.from_user)
    if not user.registered and settings.app_url:
        await m.answer(
            "Salom! Men shaxsiy kotibingizman.\n"
            "Boshlash uchun pastdagi Open tugmasini bosing va ro‘yxatdan o‘ting (bir daqiqa).",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[open_btn()]))
        return
    await m.answer(
        "Salom! Men shaxsiy kotibingizman.\n"
        "Ovozli yoki matnli xabar yuboring, masalan: «Ertaga soat 10 da IELTS darsim borligini eslat».\n\n"
        f"Vaqt zonangiz: {user.tz}. Noto‘g‘ri bo‘lsa, quyidan tanlang:", reply_markup=tz_kb(with_open=True))


@router.message(Command("help"))
async def help_cmd(m: Message):
    await m.answer(
        "Vazifa, eslatma, uchrashuv, kunlik reja va pochta uchun ovozli yoki matnli yozing.\n\n"
        "/plan: bugungi reja (/plan kech: kun xulosasi)\n/app: Mini App\n"
        "/connect: Google Calendar va Gmail ulash (yana bir akkaunt qo‘shish uchun qayta yozing)\n"
        "/disconnect: barcha Google akkauntlarni uzish\n/me: holat\n/timezone: vaqt zonasi")


@router.message(Command("unregister"))
async def unregister(m: Message):
    """Sinov uchun: ro'yxatdan o'tish oynasini qayta ko'rish."""
    async with SessionLocal() as s:
        user = await load_user(s, m.from_user)
        user.registered = False
        s.add(user)
        await s.commit()
    await m.answer("Ro‘yxatdan o‘tish bekor qilindi. Open tugmasini bosing, oyna qayta chiqadi.",
                   reply_markup=InlineKeyboardMarkup(inline_keyboard=[open_btn()]) if settings.app_url else None)


@router.message(Command("me"))
async def me(m: Message):
    async with SessionLocal() as s:
        user = await load_user(s, m.from_user)
        n = len(await svc.list_tasks(s, user))
        accs = await gapi.links(s, user)
    g = ", ".join(a.email for a in accs) if accs else "ulanmagan (/connect)"
    await m.answer(f"Vaqt zonasi: {user.tz}\nOchiq vazifalar: {n}\nGoogle: {g}")


@router.message(Command("timezone"))
async def timezone_cmd(m: Message, command: CommandObject):
    if not command.args:
        await m.answer("Tanlang yoki yozing: /timezone Asia/Tashkent", reply_markup=tz_kb())
        return
    async with SessionLocal() as s:
        user = await load_user(s, m.from_user)
        ok = await svc.set_timezone(s, user, command.args.strip())
    await m.answer(f"Vaqt zonasi o‘rnatildi: {command.args.strip()}" if ok
                   else "Bunday vaqt zonasi topilmadi. Namuna: Asia/Tashkent")


@router.callback_query(F.data.startswith("tz:"))
async def pick_tz(c: CallbackQuery):
    zone = c.data[3:]
    async with SessionLocal() as s:
        user = await load_user(s, c.from_user)
        ok = await svc.set_timezone(s, user, zone)
    await c.message.edit_text(f"Vaqt zonasi o‘rnatildi: {zone}" if ok else "Vaqt zonasi noto‘g‘ri.")
    await c.answer()


@router.callback_query(F.data.startswith(("td:", "sn:")))
async def task_buttons(c: CallbackQuery):
    kind, _, tid = c.data.partition(":")
    async with SessionLocal() as s:
        user = await load_user(s, c.from_user)
        if kind == "td":
            t, label = await svc.set_done(s, user, int(tid)), "✅ Bajarildi"
        else:
            t, label = await svc.snooze_task(s, user, int(tid), 10), "⏰ 10 daqiqaga kechiktirildi"
    await c.message.edit_text(f"{label}: {t.title}" if t else "Vazifa topilmadi.")
    await c.answer()


@router.message(Command("app"))
async def open_app(m: Message):
    if not settings.app_url:
        await m.answer("PUBLIC_URL hali sozlanmagan.")
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Open", web_app=WebAppInfo(url=settings.app_url))]])
    await m.answer("Sizning rejangiz:", reply_markup=kb)


@router.message(Command("connect"))
async def connect(m: Message):
    if not (settings.public_url and settings.google_client_id and settings.token_key):
        await m.answer("Google sozlanmagan: .env da PUBLIC_URL, GOOGLE_CLIENT_ID, "
                       "GOOGLE_CLIENT_SECRET va TOKEN_KEY bo‘lishi kerak.")
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Google’ni ulash", url=gapi.auth_url(m.from_user.id))]])
    await m.answer("Calendar va Gmail ni ulash uchun tugmani bosing (havola 15 daqiqa amal qiladi). "
                   "Boshqa Gmail qo‘shish uchun /connect ni qayta yozing.", reply_markup=kb)


@router.message(Command("disconnect"))
async def disconnect(m: Message):
    async with SessionLocal() as s:
        user = await load_user(s, m.from_user)
        await gapi.unlink(s, user)
    await m.answer("Barcha Google akkauntlar uzildi. To‘liq bekor qilish uchun "
                   "myaccount.google.com/permissions sahifasidan ruxsatni ham olib tashlang.")


@router.message(Command("plan"))
async def plan_now(m: Message, command: CommandObject):
    kind = "evening" if command.args and command.args.strip().startswith("kech") else "morning"
    await m.bot.send_chat_action(m.chat.id, "typing")
    async with SessionLocal() as s:
        user = await load_user(s, m.from_user)
        day = datetime.now(ZoneInfo(user.tz)).date()
        text = await build_text(s, user, kind, day)
    await m.answer(text)


async def handle(m: Message, text: str):
    try:
        async with SessionLocal() as s:
            user = await load_user(s, m.from_user)
            answer = await run_agent(s, user, text, list(memory[m.from_user.id]))
    except Exception as exc:
        log.exception("Agent xatosi")
        await m.answer(f"Xatolik yuz berdi ({type(exc).__name__}). Qayta urinib ko‘ring.")
        return
    memory[m.from_user.id].extend([{"role": "user", "content": text},
                                   {"role": "assistant", "content": answer}])
    await m.answer(answer)


@router.message(F.voice)
async def on_voice(m: Message):
    if m.voice.duration > MAX_VOICE_SEC:
        await m.answer("Ovozli xabar juda uzun. 2 daqiqadan qisqaroq yuboring.")
        return
    await m.bot.send_chat_action(m.chat.id, "typing")
    try:
        with tempfile.NamedTemporaryFile(suffix=".ogg") as tmp:
            await m.bot.download(m.voice, destination=tmp.name)
            text = await llm.transcribe(tmp.name)
    except Exception:
        log.exception("Ovoz xatosi")
        await m.answer("Ovozni taniy olmadim. Qayta yuboring yoki matn bilan yozing.")
        return
    if not text:
        await m.answer("Hech narsa eshitilmadi. Aniqroq gapirib qayta yuboring.")
        return
    await m.answer(f"🎙 {text}")
    await handle(m, text)


@router.message(F.text & ~F.text.startswith("/"))
async def on_text(m: Message):
    await m.bot.send_chat_action(m.chat.id, "typing")
    await handle(m, m.text)
