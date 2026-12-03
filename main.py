
import asyncio
import logging
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from fastapi import FastAPI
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

    try:
        me = await bot.get_me()
        log.info("Bot ulandi: @%s", me.username)

        # Webhook rejimini o'chirib, polling rejimiga o'tamiz
        await bot.delete_webhook(drop_pending_updates=False)

        application.state.bot = bot

        dp = Dispatcher()
        dp.include_router(bot_router)

        # Scheduler
        scheduler = setup_scheduler(bot)
        scheduler.start()
        log.info("Scheduler ishga tushdi.")

        # Polling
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

        # 3. Bot sessiyasini yopish
        await bot.session.close()

        log.info("Bot sessiyasi yopildi.")


app = FastAPI(
    title="AI Secretary",
    lifespan=lifespan
)

app.include_router(api_router)
app.include_router(auth_router)


@app.get("/")
async def root():
    return {
        "status": "online",
        "message": "AI Secretary Bot is running"
    }

@app.get("/health")
async def health():
    return {"ok": True}


app.mount(
    "/app",
    StaticFiles(directory="webapp", html=True),
    name="webapp"
)
