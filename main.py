import asyncio
import hashlib
import logging
import os
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.types import MenuButtonWebApp, Update, WebAppInfo
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles

from app.api import auth_router
from app.api import router as api_router
from app.bot import router as bot_router
from app.config import settings
from app.db import init_db
from app.scheduler import setup_scheduler


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

log = logging.getLogger("secretary")

# Webhook faqat serverda (Render > Environment > USE_WEBHOOK=true) yoqiladi.
# Kompyuterda (.env) bu o'zgaruvchi yo'q, shuning uchun u yerda oddiy polling ishlaydi.
USE_WEBHOOK = os.getenv("USE_WEBHOOK", "").lower() in ("1", "true", "yes")
WEBHOOK_PATH = "/telegram/webhook"
WEBHOOK_SECRET = hashlib.sha256(("wh:" + settings.bot_token).encode()).hexdigest()[:48]


def on_polling_done(task: asyncio.Task):
    if task.cancelled():
        log.info("Polling vazifasi bekor qilindi.")
        return

    exception = task.exception()

    if exception:
        log.error(
            "POLLING TO'XTADI: %r",
            exception,
            exc_info=(type(exception), exception, exception.__traceback__)
        )
    else:
        log.warning("Polling kutilmaganda yakunlandi.")


@asynccontextmanager
async def lifespan(application: FastAPI):
    await init_db()

    session = (
        AiohttpSession(proxy=settings.telegram_proxy)
        if settings.telegram_proxy
        else None
    )

    bot = Bot(settings.bot_token, session=session)

    polling = None
    scheduler = None
    application.state.tasks = set()

    try:
        me = await bot.get_me()
        log.info("Bot ulandi: @%s", me.username)

        # Chat pastidagi ko'k "Open" tugmasi (Mini App)
        if settings.app_url:
            try:
                await bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp(
                        text="Open",
                        web_app=WebAppInfo(url=settings.app_url)
                    )
                )
                log.info("Open tugmasi o'rnatildi: %s", settings.app_url)
            except Exception:
                log.exception("Open tugmasi o'rnatilmadi")

        application.state.bot = bot

        dp = Dispatcher()
        dp.include_router(bot_router)
        application.state.dp = dp

        # Scheduler
        scheduler = setup_scheduler(bot)
        scheduler.start()
        log.info("Scheduler ishga tushdi.")

        if USE_WEBHOOK and not settings.public_url:
            log.warning("USE_WEBHOOK yoqilgan, lekin PUBLIC_URL yo'q: polling ishlatiladi.")

        if USE_WEBHOOK and settings.public_url:
            # Server rejimi: Telegram xabarni o'zi yuboradi, Conflict xatosi bo'lmaydi
            url = settings.public_url.rstrip("/") + WEBHOOK_PATH
            await bot.set_webhook(
                url,
                secret_token=WEBHOOK_SECRET,
                allowed_updates=dp.resolve_used_update_types()
            )
            log.info("Webhook rejimi yoqildi: %s", url)
        else:
            # Kompyuter rejimi: polling
            await bot.delete_webhook(drop_pending_updates=False)

            polling = asyncio.create_task(
                dp.start_polling(
                    bot,
                    handle_signals=False
                ),
                name="telegram-polling"
            )

            polling.add_done_callback(on_polling_done)

            log.info("Telegram polling ishga tushirildi.")

        yield

    finally:
        log.info("Application to'xtatilmoqda...")

        # 1. Scheduler'ni to'xtatish
        if scheduler:
            scheduler.shutdown(wait=False)
            log.info("Scheduler to'xtatildi.")

        # 2. Polling'ni to'xtatish
        if polling:
            if not polling.done():
                polling.cancel()

            try:
                await polling
            except asyncio.CancelledError:
                log.info("Polling muvaffaqiyatli to'xtatildi.")
            except Exception:
                log.exception("Polling yopilishida xatolik.")

        # 3. Webhook orqali boshlangan ishlarni to'xtatish
        for t in list(application.state.tasks):
            t.cancel()

        # 4. Bot sessiyasini yopish
        await bot.session.close()

        log.info("Bot sessiyasi yopildi.")


app = FastAPI(
    title="AI Secretary",
    lifespan=lifespan
)

app.include_router(api_router)
app.include_router(auth_router)


# GET va HEAD ikkalasi ham ishlaydi: Render va uptime-monitorlar HEAD yuborishi mumkin
@app.api_route("/", methods=["GET", "HEAD"])
async def root():
    return {
        "status": "online",
        "message": "AI Secretary Bot is running"
    }


@app.api_route("/health", methods=["GET", "HEAD"])
async def health():
    return {"ok": True}


@app.post(WEBHOOK_PATH)
async def telegram_webhook(request: Request):
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != WEBHOOK_SECRET:
        raise HTTPException(403)

    bot, dp = request.app.state.bot, request.app.state.dp
    update = Update.model_validate(await request.json(), context={"bot": bot})

    # Fonda bajariladi: AI javobi uzoq bo'lsa ham Telegram darhol "ok" oladi
    # va xabarni qayta yubormaydi
    task = asyncio.create_task(dp.feed_update(bot, update))
    request.app.state.tasks.add(task)
    task.add_done_callback(request.app.state.tasks.discard)

    return {"ok": True}


app.mount(
    "/app",
    StaticFiles(directory="webapp", html=True),
    name="webapp"
)