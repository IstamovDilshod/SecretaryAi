import asyncio

from openai import AsyncOpenAI

from app.config import settings


async def main():
    client = AsyncOpenAI(
        api_key=settings.gemini_api_key,
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
    )
    r = await client.chat.completions.create(
        model=settings.gemini_model,
        messages=[{"role": "user", "content": "Salom! Bir so'z bilan javob ber."}],
        max_tokens=50,
    )
    print("OK:", r.choices[0].message.content)


asyncio.run(main())