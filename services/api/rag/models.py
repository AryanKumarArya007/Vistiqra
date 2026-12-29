import os
from dotenv import load_dotenv

load_dotenv()
key = os.getenv("AI_API_KEY") or os.getenv("GROQ_API_KEY")
if not key:
    raise ValueError("Set AI_API_KEY in .env")
vision_model = os.getenv("AI_VISION_MODEL", "meta-llama/llama-4-scout-17b-16e-instruct")
text_model = os.getenv("AI_TEXT_MODEL", "llama-3.3-70b-versatile")
if os.getenv("AI_PROVIDER", "groq") == "groq":
    from groq import Groq
    from langchain_groq import ChatGroq

    groq_vision_client = Groq(api_key=key, max_retries=0, timeout=90)
    llm = ChatGroq(model=text_model, temperature=0, api_key=key)
else:
    from openai import OpenAI
    from langchain_openai import ChatOpenAI

    base = os.getenv("AI_BASE_URL") or None
    groq_vision_client = OpenAI(api_key=key, base_url=base, max_retries=0, timeout=90)
    llm = ChatOpenAI(model=text_model, temperature=0, api_key=key, base_url=base)
