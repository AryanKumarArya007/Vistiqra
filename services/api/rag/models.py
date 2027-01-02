import os
import time
from langchain_core.runnables import RunnableLambda
from .key_pool import KeyPool
from .scheduler import transient
from dotenv import load_dotenv

load_dotenv()
key = os.getenv("AI_API_KEY") or os.getenv("GROQ_API_KEY")
if not key:
    raise ValueError("Set AI_API_KEY in .env")
vision_model = os.getenv("AI_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
text_model = os.getenv("AI_TEXT_MODEL", "llama-3.3-70b-versatile")

keys = list(
    dict.fromkeys(
        value.strip()
        for value in [key, *(os.getenv(f"AI_API_KEY_{i}", "") for i in range(2, 7))]
        if value.strip()
    )
)

if os.getenv("AI_PROVIDER", "groq") == "groq":
    from groq import Groq
    from langchain_groq import ChatGroq

    def clients(token):
        return Groq(api_key=token, max_retries=0, timeout=90), ChatGroq(
            model=text_model, temperature=0, api_key=token, max_retries=0
        )

else:
    from openai import OpenAI
    from langchain_openai import ChatOpenAI

    base = os.getenv("AI_BASE_URL") or None

    def clients(token):
        return OpenAI(
            api_key=token, base_url=base, max_retries=0, timeout=90
        ), ChatOpenAI(
            model=text_model, temperature=0, api_key=token, base_url=base, max_retries=0
        )


# Text and image models can have different quotas.
vision_clients, text_clients = zip(*(clients(token) for token in keys))
vision_pool = KeyPool(vision_clients)
text_pool = KeyPool(text_clients)


def vision_request(**kwargs):
    return vision_pool.call(
        lambda client: client.chat.completions.with_raw_response.create(**kwargs)
    )


def text_request(messages):
    # SDK retries are off so a 429 can fail over immediately. Keep retries
    # for temporary network and server errors on the same provider.
    for attempt in range(3):
        try:
            return text_pool.call(lambda model: model.invoke(messages), max_wait=20)
        except Exception as exc:
            if (
                attempt == 2
                or getattr(exc, "status_code", None) == 429
                or not transient(exc)
            ):
                raise
            time.sleep(0.5 * 2**attempt)


llm = RunnableLambda(text_request)
