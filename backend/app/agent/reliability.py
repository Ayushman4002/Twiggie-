import asyncio
import logging
import random
import re
import time

logger = logging.getLogger(__name__)


def is_rate_limit(exc):
    return str(getattr(exc, "status_code", None) or getattr(exc, "code", None)) == "429" or "resource_exhausted" in str(exc).lower()


def retry_after_seconds(exc):
    headers = getattr(
        getattr(exc, "response", None),
        "headers",
        {}
    ) or {}

    for key, divisor in (
        ("retry-after-ms", 1000),
        ("retry-after", 1)
    ):
        try:
            value = float(headers.get(key, "")) / divisor

            if 0 <= value < float("inf"):
                return value

        except (ValueError, TypeError):
            pass

    match = re.search(
        r"try again in\s+(\d+(?:\.\d+)?)\s*(ms|s|m)\b",
        str(exc),
        re.I
    )

    if match:
        return float(match[1]) * {
            "ms": 0.001,
            "s": 1,
            "m": 60
        }[match[2].lower()]

    return 0.0


async def invoke_with_retry(
    model,
    messages,
    max_attempts=6,
    max_wait=65
):
    started = time.monotonic()

    for attempt in range(max_attempts):

        try:
            return await model.ainvoke(messages)

        except Exception as exc:

            if not is_rate_limit(exc):
                raise

            if any(term in str(exc).lower() for term in ("requests per day", "tokens per day", "(rpd)", "perday", "daily")):
                raise

            if attempt + 1 >= max_attempts:
                raise

            limit = re.search(
                r"Limit\s+([\d,]+),\s*Used\s+[\d,]+,\s*Requested\s+([\d,]+)",
                str(exc),
                re.I
            )

            if limit and int(
                limit[2].replace(",", "")
            ) > int(limit[1].replace(",", "")):
                raise

            delay = max(
                min(2 ** attempt, 16),
                retry_after_seconds(exc)
            ) + random.uniform(0.1, 0.4)

            if time.monotonic() - started + delay > max_wait:
                raise

            logger.warning(
                "LLM rate limited. Retrying in %.1f seconds.",
                delay
            )

            await asyncio.sleep(delay)


def recent_dialogue(
    messages,
    previous_turns=4,
    max_history_chars=6000
):
    groups = []

    for message in messages:

        if message.type == "human" or not groups:
            groups.append([])

        groups[-1].append(message)

    if not groups:
        return []

    current = groups[-1]
    selected = []
    used = 0

    for group in reversed(groups[:-1]):

        dialogue = [
            m for m in group
            if m.type == "human" or (
                m.type == "ai"
                and not getattr(m, "tool_calls", None)
                and bool(m.content)
            )
        ]

        if (
            not dialogue
            or dialogue[0].type != "human"
            or dialogue[-1].type != "ai"
        ):
            continue

        size = sum(
            len(str(m.content)) for m in dialogue
        )

        if (
            len(selected) >= previous_turns
            or used + size > max_history_chars
        ):
            break

        selected.append(dialogue)
        used += size

    return [
        m
        for group in reversed(selected)
        for m in group
    ] + current

def llm_error_message(exc):
    status = getattr(exc, "status_code", None)

    if status is None:
        status = getattr(exc, "code", None)

    status = str(status)
    error = str(exc).lower()

    suffix = " Please review your cart before retrying."

    if status == "429" or "resource_exhausted" in error:

        if any(term in error for term in (
            "requests per day",
            "tokens per day",
            "daily",
            "perday",
            "(rpd)"
        )):
            return (
                "AI service error: Daily usage limit reached. "
                "Please try again after the quota resets."
                + suffix
            )

        return (
            "AI service error: Temporary rate limit reached. "
            "Please wait a moment."
            + suffix
        )

    if status == "413":
        return (
            "AI service error: Request is too large. "
            "Please request fewer items at a time."
            + suffix
        )

    if status in {"401", "403"}:
        return (
            "AI service error: Model authentication failed. "
            "Please contact support."
        )

    if (
        status in {"408", "504"}
        or isinstance(exc, TimeoutError)
        or "timeout" in type(exc).__name__.lower()
        or "deadlineexceeded" in type(exc).__name__.lower()
    ):
        return (
            "AI service error: The model took too long to respond."
            + suffix
        )

    if status in {"500", "502", "503"}:
        return (
            "AI service error: The provider is temporarily unavailable."
            + suffix
        )

    return None