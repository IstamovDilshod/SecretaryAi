import asyncio

from google import genai
from google.genai import types
from openai import AsyncOpenAI, RateLimitError

from app.config import settings

# Matnli agent: Gemini'ning OpenAI-mos endpointi
client = AsyncOpenAI(
    api_key=settings.gemini_api_key,
    base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
)
gclient = genai.Client(api_key=settings.gemini_api_key)


async def chat(messages: list, tools: list | None = None):
    for attempt in range(4):
        try:
            kw = {"model": settings.gemini_model, "messages": messages}
            if tools:
                kw["tools"] = tools
            return await client.chat.completions.create(**kw)
        except RateLimitError:
            await asyncio.sleep(5 * (attempt + 1))  # bepul tarif limiti
    raise RuntimeError("Gemini limiti tugadi, bir ozdan keyin urinib ko‘ring")


async def transcribe_bytes(data: bytes, mime: str = "audio/wav") -> str:
    r = await gclient.aio.models.generate_content(
        model=settings.gemini_model,
        contents=[
            types.Part.from_bytes(data=data, mime_type=mime),
            "Bu ovozli xabarni so'zma-so'z matnga aylantir (o'zbek, rus yoki ingliz tilida). "
            "Faqat matnni yoz, boshqa hech narsa qo'shma.",
        ],
    )
    return (r.text or "").strip()


async def transcribe(path: str) -> str:
    with open(path, "rb") as f:
        return await transcribe_bytes(f.read(), "audio/ogg")
