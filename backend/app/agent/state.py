from typing import Any

from langgraph.graph import MessagesState


class AgentState(MessagesState):
    pending: dict[str, Any] | None
    budget: int | None
    explicit_cart_budget: int | None
    max_item_price: int | None
    requested_diet: str | None
    extra_allergens: list[str]
    known_dishes: dict[str, dict]
    reply: str
    decision: str
    rounds: int
    tool_count: int
    input_tokens: int
    output_tokens: int
    finalize_only: bool
    needs_address: bool
    needs_city: bool
    seen_calls: list[str]
    max_eta: int | None
