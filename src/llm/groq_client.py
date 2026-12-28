import json
import logging
import time
from pathlib import Path
from typing import Any

from src.core.config import get_settings
from src.nlp.masking import mask_text

logger = logging.getLogger("aeroassist.llm")
PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "policy_answer_v2.txt"


class LLMUnavailableError(RuntimeError):
    pass


def _json_data(value: Any) -> str:
    return (
        json.dumps(value, ensure_ascii=False)
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
    )


def _prompt_text(
    airlines: list[dict],
    ticket: dict,
    history: list[dict],
    chunks: list[dict],
    question: str,
) -> str:
    template = PROMPT_PATH.read_text(encoding="utf-8")
    numbered = [
        {
            "id": str(chunk["id"]),
            "airline_code": chunk["payload"].get("airline_code", "ALL"),
            "source": chunk["payload"].get("source_title")
            or chunk["payload"].get("file_name", ""),
            "page": chunk["payload"].get("page_number"),
            "text": mask_text(str(chunk["payload"].get("text", ""))),
        }
        for chunk in chunks
    ]
    safe_ticket = {
        key: value
        for key, value in ticket.items()
        if key != "booking_reference" and value is not None
    }
    recent = [
        {"role": message["role"], "content": mask_text(str(message["content"]))}
        for message in history[-6:]
        if message.get("role") in {"user", "assistant"}
    ]
    return (
        template        .replace("{airlines}", _json_data(airlines))
        .replace("{ticket_fields}", _json_data(safe_ticket))
        .replace("{numbered_chunks}", _json_data(numbered))
        .replace("{recent_messages}", _json_data(recent))
        .replace("{question}", _json_data(mask_text(question)))
    )


def _request(client: Any, model: str, prompt: str) -> dict:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "Return valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        temperature=0,
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content
    result = json.loads(content)
    if not isinstance(result, dict):
        raise TypeError("Groq returned a response with an invalid shape")
    return result


def answer_policy(
    question: str,
    ticket: dict,
    history: list[dict],
    chunks: list[dict],
    airlines: list[dict] | None = None,
) -> dict:
    settings = get_settings()
    if not settings.groq_api_key:
        raise RuntimeError("Groq API key is not configured")
    if not chunks or not airlines:
        raise ValueError("Policy generation requires retrieved chunks and airlines")

    from groq import APIError, Groq, RateLimitError

    client = Groq(api_key=settings.groq_api_key)
    prompt = _prompt_text(airlines, ticket, history, chunks, question)
    try:
        return _request(client, settings.groq_model_primary, prompt)
    except RateLimitError as error:
        response = getattr(error, "response", None)
        retry_after = None
        if response is not None:
            retry_after = response.headers.get("retry-after")
        try:
            delay = min(max(float(retry_after or 0), 0), 60)
        except (TypeError, ValueError):
            delay = 0
        if delay:
            time.sleep(delay)
            try:
                return _request(client, settings.groq_model_primary, prompt)
            except RateLimitError:
                logger.warning("Primary Groq model rate-limited after retry")
            except (APIError, json.JSONDecodeError, KeyError, IndexError, TypeError, ValueError) as retry_error:
                logger.warning(
                    "Primary Groq retry failed: %s",
                    type(retry_error).__name__,
                )
        try:
            return _request(client, settings.groq_model_backup, prompt)
        except (APIError, json.JSONDecodeError, KeyError, IndexError, TypeError, ValueError) as backup_error:
            logger.warning(
                "Both configured Groq models failed: %s",
                type(backup_error).__name__,
            )
            raise LLMUnavailableError("All configured Groq models are unavailable") from backup_error
    except (APIError, json.JSONDecodeError, KeyError, IndexError, TypeError, ValueError) as error:
        logger.warning("Primary Groq model failed: %s", type(error).__name__)
        try:
            return _request(client, settings.groq_model_backup, prompt)
        except (APIError, json.JSONDecodeError, KeyError, IndexError, TypeError, ValueError) as backup_error:
            logger.warning(
                "Both configured Groq models failed: %s",
                type(backup_error).__name__,
            )
            raise LLMUnavailableError("All configured Groq models are unavailable") from backup_error
