import re


ALIASES = {
    "peanut": {"peanut", "peanuts", "groundnut", "groundnuts"},
    "tree_nut": {"tree nut", "tree nuts", "tree_nut", "tree_nuts", "treenut", "treenuts", "nuts"},
    "dairy": {"dairy", "milk", "milk products"},
    "egg": {"egg", "eggs"},
    "soy": {"soy", "soya", "soybean", "soybeans"},
    "shellfish": {"shellfish", "prawn", "prawns", "shrimp", "shrimps"},
    "gluten": {"gluten", "wheat"},
}


def canonical(value):
    key = re.sub(r"[^a-z0-9]", "", str(value).lower())
    for name, aliases in ALIASES.items():
        if key in {re.sub(r"[^a-z0-9]", "", a) for a in aliases}:
            return name
    return key


def normalize_allergens(values):
    result = set()
    for value in values or []:
        result.add(canonical(value))
        if str(value).strip().lower() == "nuts":
            result.add("peanut")
    return result


def extract_budget(message):
    # Only a clearly stated spending limit; do not interpret delivery time as money.
    pattern = (
        r"\b(?:under|below|up to|within|budget(?: is| of)?|"
        r"at most|not more than|less than)\s*"
        r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*)"
    )
    for match in re.finditer(pattern, message.lower()):
        suffix = message[match.end():].strip().lower()
        if re.match(r"(?:-\s*)?\b(minutes?|mins?|hours?|seconds?|km|people|persons?|items?)\b", suffix):
            continue
        value = int(match.group(1).replace(",", ""))
        if value > 0:
            return value
    return None


def extract_restrictions(message):
    # Conservative common English diet/allergen phrases. Keep restrictions for the thread.
    text = message.lower()
    diet = None
    if re.search(r"\b(not jain|not vegetarian|non[- ]?vegetarian|non[- ]?veg)\b", text):
        pass
    elif re.search(r"\bjain\b", text):
        diet = "jain"
    elif re.search(r"\b(vegetarian|veg|vegan)\b", text):
        diet = "veg"

    allergens = set()
    for name, aliases in ALIASES.items():
        for alias in aliases:
            escaped = re.escape(alias)
            if re.search(
                rf"\b(?:no|without|allergic to|allergy to|avoid)\s+(?:any\s+)?{escaped}\b|"
                rf"\b{escaped}[- ]free\b",
                text,
            ):
                allergens.add(name)
                if alias == "nuts":
                    allergens.add("peanut")
    if re.search(r"\bvegan\b", text):
        allergens.update({"dairy", "egg"})
    return diet, sorted(allergens)


def allowed_dish(dish, profile, requested_diet=None, extra_allergens=()):
    veg_type = dish.get("veg_type")
    if veg_type not in {"veg", "egg", "nonveg"}:
        return False
    for diet in (profile.get("diet"), requested_diet):
        if diet == "veg" and veg_type != "veg":
            return False
        if diet == "jain" and (veg_type != "veg" or not dish.get("jain_friendly")):
            return False
        if diet == "eggetarian" and veg_type not in {"veg", "egg"}:
            return False
    allergens = dish.get("allergens")
    if not isinstance(allergens, list) or any(a is None for a in allergens):
        return False
    blocked = normalize_allergens(profile.get("allergens")) | normalize_allergens(extra_allergens)
    return not (blocked & normalize_allergens(allergens))


def extract_eta(message):
    match = re.search(r"(?:under|within|in|at most|less than|arrives? in|eta(?: of)?)\s*(\d+)\s*(?:minutes?|mins?|min)\b", message.lower())
    return int(match.group(1)) if match and int(match.group(1)) > 0 else None

def extract_price_limits(message):
    text = message.lower()

    comparison = (
        r"(?:under|below|up to|within|at most|"
        r"not more than|less than)"
    )

    pattern = (
        r"\b(?:(?P<label>(?:total\s+)?budget|"
        r"(?:cart|order)\s+(?:total|budget)|"
        r"total(?:\s+(?:cost|price|amount))?|"
        r"each|per\s+(?:item|dish|serving))"
        r"\s*(?:is|of|to|=|:)?\s*(?:"
        + comparison +
        r"\s*)?|(?P<comparison>"
        + comparison +
        r")\s*)"
        r"(?:₹|rs\.?|inr)?\s*(?P<amount>\d[\d,]*)"
    )

    item_price = None
    cart_budget = None

    for match in re.finditer(pattern, text):

        suffix = text[match.end():].lstrip()

        if re.match(
            r"(?:-\s*)?(?:minutes?|mins?|hours?|"
            r"seconds?|km|people|persons?|items?)\b",
            suffix
        ):
            continue

        amount = int(match["amount"].replace(",", ""))

        if amount <= 0:
            continue

        label = match["label"] or ""

        suffix = re.sub(
            r"^(?:rupees?|rs\.?)\s*", "", suffix
        )

        per_item = bool(
            re.match(
                r"(?:each|apiece|per\s+(?:item|dish|serving))\b",
                suffix
            )
            or label == "each"
            or label.startswith("per ")
        )

        explicit_total = (
            bool(label and not per_item)
            or bool(re.match(
                r"(?:in total|total|overall|"
                r"for (?:the )?(?:whole|entire) "
                r"(?:cart|order))\b",
                suffix
            ))
        )

        before = text[:match.start()]

        order_request = bool(
            re.search(r"\b(?:order|checkout)\b", before)
        ) and not re.search(
            r"\b(?:show|find|recommend|suggest|browse|"
            r"looking for)\b",
            before
        )

        if not per_item and (explicit_total or order_request):
            cart_budget = amount
        else:
            item_price = amount

    return item_price, cart_budget