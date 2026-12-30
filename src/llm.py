import os
from functools import lru_cache

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

# Providers retire models, so the name can be changed in .env without editing code.
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")


@lru_cache(maxsize=1)
def client():
    return Groq(api_key=os.getenv("GROQ_API_KEY"), timeout=30)


def llm_call(prompt) -> str:
    response = client().chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,   # the most likely answer every time, not a creative one
    )
    return response.choices[0].message.content.strip()
