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

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("secretary")


def on_polling_done(task: asyncio.Task):
    if not task.cancelled() and task.exception():
        log.error("POLLING TO‘XTADI: %r", task.exception())


@asynccontextmanager
async def lifespan(application: FastAPI):
    await init_db()
    session = AiohttpSession(proxy=settings.telegram_proxy) if settings.telegram_proxy else None
    bot = Bot(settings.bot_token, session=session)
    me = await bot.get_me()
    log.info("Bot ulandi: @%s", me.username)
    await bot.delete_webhook()
    application.state.bot = bot
    dp = Dispatcher()
    dp.include_router(bot_router)
    polling = asyncio.create_task(dp.start_polling(bot))
    polling.add_done_callback(on_polling_done)
    scheduler = setup_scheduler(bot)
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)
    polling.cancel()
    await bot.session.close()


app = FastAPI(title="AI Secretary", lifespan=lifespan)
app.include_router(api_router)
app.include_router(auth_router)


@app.get("/health")
async def health():
    return {"ok": True}


app.mount("/app", StaticFiles(directory="webapp", html=True), name="webapp")


