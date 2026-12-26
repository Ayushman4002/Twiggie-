import os
import re
from copy import deepcopy

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.exceptions import ToolError


MODEL_TOOLS = frozenset({
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "track_order",
    "cancel_order",
})


GENERIC_DIET_FILTERS = {
    "veg",
    "vegetarian",
    "vegan",
    "jain",
    "eggetarian",
    "eggitarian",
    "non veg",
    "nonveg",
    "non vegetarian",
    "nonvegetarian",
}


def is_generic_diet_filter(value):

    if not isinstance(value, str):
        return False

    value = re.sub(
        r"[-_]", " ", value.strip().lower()
    )

    value = re.sub(r"\s+", " ", value)

    value = re.sub(
        r"^(?:best|top rated|top|good|healthy)\s+",
        "",
        value
    )

    value = re.sub(
        r"\s+(?:food|dishes?|meals?|options?|restaurants?)$",
        "",
        value
    )

    return value in GENERIC_DIET_FILTERS


def normalize_tool_arguments(name, arguments):

    arguments = dict(arguments)

    if name == "search_restaurants":

        for field in ("dish_name", "cuisine"):

            if is_generic_diet_filter(arguments.get(field)):
                arguments.pop(field, None)

    elif name == "get_menu":

        if is_generic_diet_filter(arguments.get("search")):
            arguments.pop("search", None)

    return arguments


def create_mcp_client(token: str):

    transport = StreamableHttpTransport(
        url=os.getenv(
            "MCP_SERVER_URL",
            f"http://127.0.0.1:{os.getenv('PORT', '8000')}/mcp"
        ),
        headers={
            "Authorization": f"Bearer {token}"
        },
    )

    return Client(transport)


async def get_model_tools(client):

    tools = await client.list_tools()

    available = {tool.name for tool in tools}

    missing = (
        MODEL_TOOLS | {"place_order"}
    ) - available

    if missing:
        raise RuntimeError(
            "Required MCP tools are not registered: "
            + ", ".join(sorted(missing))
        )

    model_tools = []

    for tool in tools:

        if tool.name not in MODEL_TOOLS:
            continue

        description = tool.description or ""
        parameters = deepcopy(tool.inputSchema)

        properties = parameters.get("properties", {})

        if tool.name == "search_restaurants":

            description += (
                " Searches across the user's selected city."
                " A complete delivery address is not required."
                " For general recommendations, omit dish_name."
                " Dietary preferences are not dish names."
            )

            if "dish_name" in properties:
                properties["dish_name"]["description"] = (
                    "Actual dish name, such as Gulab Jamun."
                    " Do not use veg, vegetarian or Jain."
                    " Omit for general recommendations."
                )

            if "cuisine" in properties:
                properties["cuisine"]["description"] = (
                    "Actual cuisine, such as North Indian,"
                    " South Indian or Chinese."
                    " Do not use dietary preferences."
                )

        elif tool.name == "get_menu":

            description += (
                " Retrieve actual dishes before recommending"
                " or adding food. No delivery address is required."
                " Dietary restrictions are checked separately."
            )

            if "search" in properties:
                properties["search"]["description"] = (
                    "Optional actual dish name."
                    " Omit to browse the menu."
                    " Do not enter generic dietary terms."
                )

        elif tool.name == "preview_order":

            description += (
                " Initiates checkout. A complete delivery"
                " address is required at this stage only."
            )

        model_tools.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": description,
                "parameters": parameters,
            }
        })

    return model_tools


async def call_mcp_tool(client, name, arguments):

    arguments = normalize_tool_arguments(
        name,
        arguments
    )

    result = await client.call_tool(
        name,
        arguments
    )

    if result.is_error:
        raise ToolError("MCP tool execution failed")

    if not isinstance(result.structured_content, dict):
        raise RuntimeError(
            "Missing structured MCP response"
        )

    if result.structured_content.get("error"):
        raise ToolError(
            str(result.structured_content["error"])[:240]
        )

    return result.structured_content