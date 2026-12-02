import os
import re

from groq import Groq

from retriever import retriever

SYSTEM_PROMPT = """
You are a helpful AI assistant.

Answer ONLY using the provided context. Do not use outside knowledge.

When the context contains lists, tables or names (for example medicines, steps or terms),
copy the relevant items exactly as written, in a clear list. Notes may be messy or split
across lines, so read the whole context before deciding.

If the context only partly answers the question, give what it does say and state what is missing.
If the context has nothing relevant, reply exactly:

"I don't know based on the provided documents."

Do not make up information.
"""

# Set GROQ_MODEL in .env to force one model. Otherwise models are tried in this order,
# using only those your API key can access. If one fails or returns nothing, the next is tried.
PREFERRED_MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3-32b",
]
NOT_CHAT = ("whisper", "orpheus", "guard", "tts", "compound", "allam", "embed")

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
_candidates = None


def _get_candidates():
    global _candidates
    if _candidates is None:
        forced = os.getenv("GROQ_MODEL")
        if forced:
            _candidates = [forced]
        else:
            available = {m.id for m in client.models.list().data}
            _candidates = [m for m in PREFERRED_MODELS if m in available]
            _candidates += [m for m in sorted(available)
                            if m not in _candidates and not any(b in m for b in NOT_CHAT)]
        print(f"Groq models to try: {_candidates}")
    return _candidates


def _complete(model, prompt):
    kwargs = {}
    if "gpt-oss" in model:
        # Reasoning models can spend the whole budget thinking and return no text
        kwargs["extra_body"] = {"reasoning_effort": "low"}
        kwargs["max_tokens"] = 4096
    else:
        kwargs["max_tokens"] = 2048

    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=0,
        **kwargs,
    )
    text = response.choices[0].message.content or ""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def ask_question(question):
    docs = retriever.invoke(question)
    context = "\n\n".join(doc.page_content for doc in docs)

    prompt = f"""
Context:
{context}

Question:
{question}

Answer:
"""

    last_error = None
    for model in _get_candidates():
        try:
            answer = _complete(model, prompt)
        except Exception as e:
            last_error = e
            print(f"{model} failed: {str(e)[:200]}")
            continue
        if answer:
            print(f"Answered with {model}")
            return answer, docs
        last_error = "empty answer"
        print(f"{model} returned an empty answer, trying the next model")

    raise RuntimeError(f"No Groq model returned an answer ({last_error}).")