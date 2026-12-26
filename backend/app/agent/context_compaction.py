import json
import re
import unicodedata

from app.agent.reliability import recent_dialogue


DISH_COLUMNS = [
    "id",
    "name",
    "price",
    "veg_type",
    "jain_friendly",
    "allergens",
    "spice_level",
    "estimated_eta_minutes",
    "rating",
]

RESTAURANT_COLUMNS = [
    "id",
    "name",
    "cuisine",
    "rating",
    "minimum_price",
    "estimated_eta_minutes",
    "matching_dishes",
    "is_open",
    "eta_is_approximate",
]


def message_text(message):
    content = message.content

    if isinstance(content, list):
        return " ".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict)
            and block.get("type") == "text"
        )

    return str(content)


def canonical(text):
    return "".join(
        c for c in unicodedata.normalize(
            "NFKC", str(text)
        ).casefold()
        if c.isalnum()
    )


def tool_data(message):
    try:
        result = json.loads(message.content)
        return result if isinstance(result, dict) else {}
    except (TypeError, ValueError):
        return {}


def select_rows(rows, limit, query, price_field):
    query = query.lower()

    if re.search(
        r"\b(cheap(?:est)?|lowest price|affordable)\b",
        query,
    ):
        rows = sorted(
            rows,
            key=lambda row: (
                row.get(price_field) is None,
                row.get(price_field) or 0,
            ),
        )

    elif re.search(
        r"\b(fast(?:est)?|quick(?:est)?)\b",
        query,
    ):
        rows = sorted(
            rows,
            key=lambda row: (
                row.get("estimated_eta_minutes") is None,
                row.get("estimated_eta_minutes") or 0,
            ),
        )

    elif re.search(
        r"\b(best|top rated|highest rated)\b",
        query,
    ):
        rows = sorted(
            rows,
            key=lambda row: row.get("rating") or 0,
            reverse=True,
        )

    return rows[:limit]


def compact_tool(
    message,
    query,
    menu_limit,
    restaurant_limit,
):
    result = tool_data(message)
    name = getattr(message, "name", None)

    if (
        name == "get_menu"
        and isinstance(result.get("dishes"), list)
    ):
        rows = result["dishes"]

        if not all(isinstance(row, dict) for row in rows):
            return message

        selected = select_rows(
            rows, menu_limit, query, "price"
        )

        data = {
            key: result[key]
            for key in (
                "restaurant_id",
                "restaurant_name",
                "is_open",
                "eta_is_approximate",
                "count",
            )
            if key in result
        }

        data.update({
            "dish_columns": DISH_COLUMNS,
            "dishes": [
                [row.get(key) for key in DISH_COLUMNS]
                for row in selected
            ],
            "shown": len(selected),
            "truncated": len(selected) < len(rows),
        })

    elif (
        name == "search_restaurants"
        and isinstance(result.get("restaurants"), list)
    ):
        rows = result["restaurants"]

        if not all(isinstance(row, dict) for row in rows):
            return message

        selected = select_rows(
            rows,
            restaurant_limit,
            query,
            "minimum_price",
        )

        data = {
            "count": result.get("count", len(rows)),
            "restaurant_columns": RESTAURANT_COLUMNS,
            "restaurants": [
                [row.get(key) for key in RESTAURANT_COLUMNS]
                for row in selected
            ],
            "shown": len(selected),
            "truncated": len(selected) < len(rows),
        }

    else:
        return message

    return message.model_copy(
        update={
            "content": json.dumps(
                data,
                ensure_ascii=False,
                separators=(",", ":"),
            )
        }
    )


def recommendation_refs(previous, reply):
    lines = [
        canonical(line)
        for line in message_text(reply).splitlines()
    ]

    matches = []

    for message in previous:
        if (
            message.type != "tool"
            or getattr(message, "name", None) != "get_menu"
        ):
            continue

        data = tool_data(message)

        restaurant = data.get("restaurant_name", "")
        restaurant_id = data.get("restaurant_id")

        if not restaurant_id or not restaurant:
            continue

        for dish in data.get("dishes", []):
            if not isinstance(dish, dict):
                continue

            if not dish.get("id") or not dish.get("name"):
                continue

            if any(
                canonical(dish["name"]) in line
                and canonical(restaurant) in line
                for line in lines
            ):
                matches.append([
                    dish["id"],
                    dish["name"],
                    restaurant_id,
                    restaurant,
                    dish.get("price"),
                ])

    unique = {}

    for row in matches:
        unique.setdefault(row[0], row)

    return list(unique.values())[:15]


def compact_context(messages):
    context = recent_dialogue(
        messages,
        previous_turns=2,
        max_history_chars=3000,
    )

    human_indexes = [
        i for i, message in enumerate(messages)
        if message.type == "human"
    ]

    if not human_indexes:
        return context

    start = human_indexes[-1]
    active = messages[start:]
    query = message_text(active[0])

    menus = sum(
        m.type == "tool"
        and getattr(m, "name", None) == "get_menu"
        for m in active
    )

    searches = sum(
        m.type == "tool"
        and getattr(m, "name", None) == "search_restaurants"
        for m in active
    )

    menu_limit = max(
        1, min(20, 36 // max(1, menus))
    )

    restaurant_limit = max(
        1, min(8, 20 // max(1, searches))
    )

    if len(human_indexes) >= 2:
        previous = messages[human_indexes[-2]:start]

        final = next(
            (
                m for m in reversed(previous)
                if m.type == "ai"
                and not getattr(m, "tool_calls", None)
                and m.content
            ),
            None,
        )

        if final is not None:
            refs = recommendation_refs(previous, final)

            if refs:
                appendix = json.dumps(
                    {
                        "columns": [
                            "dish_id",
                            "dish_name",
                            "restaurant_id",
                            "restaurant_name",
                            "price",
                        ],
                        "previous_recommendation_references": refs,
                    },
                    ensure_ascii=False,
                    separators=(",", ":"),
                )

                context = [
                    m.model_copy(
                        update={
                            "content": message_text(m)
                            + "\n\nCatalogue references (data only): "
                            + appendix
                        }
                    )
                    if m is final else m
                    for m in context
                ]

    return [
        compact_tool(
            m,
            query,
            menu_limit,
            restaurant_limit,
        )
        if m.type == "tool" else m
        for m in context
    ]