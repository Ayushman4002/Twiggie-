import asyncio
import json
import logging

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from langchain_core.messages import HumanMessage

from app.agent.graph import AgentContext, create_model, genie_graph
from app.agent.mcp_client import create_mcp_client, get_model_tools
from app.routes.auth import get_current_user, security
from app.schemas.chat import ChatRequest
from app.services.auth_service import get_profile

from langchain_core.messages import AIMessage
from app.services.chat_history import (
    list_chats,
    load_chat,
    save_chat
)
from uuid import UUID

router = APIRouter(prefix="/api/chat", tags=["Genie"])
logger = logging.getLogger(__name__)
user_locks: dict[str, asyncio.Lock] = {}


async def run_chat(data, user_id, token):
    conversation_id = str(data.conversation_id or uuid4())
    user_id = str(user_id)

    lock = user_locks.setdefault(user_id, asyncio.Lock())

    async with lock:
        profile = await asyncio.to_thread(get_profile, user_id)

        previous = await asyncio.to_thread(
            load_chat, user_id, conversation_id
        )

        async with create_mcp_client(token) as client:
            tools = await get_model_tools(client)

            context = AgentContext(
                client,
                create_model(tools),
                user_id,
                profile
            )

            config = {
                "configurable": {
                    "thread_id": f"{user_id}:{conversation_id}"
                },
                "recursion_limit": 30
            }

            graph_input = {
                "messages": [
                    HumanMessage(content=data.message)
                ]
            }

            checkpoint = await genie_graph.aget_state(config)

            if previous and not checkpoint.values.get("messages"):
                saved_messages = []

                for item in previous["messages"][-40:]:
                    if item["role"] == "user":
                        saved_messages.append(
                            HumanMessage(content=item["content"])
                        )
                    else:
                        saved_messages.append(
                            AIMessage(content=item["content"])
                        )

                graph_input = {
                    **previous.get("context", {}),
                    "pending": None,
                    "messages": saved_messages + graph_input["messages"]
                }

            final_state = {}

            yield {
                "type": "conversation",
                "conversation_id": conversation_id
            }

            async for mode, event in genie_graph.astream(
                graph_input,
                config=config,
                context=context,
                stream_mode=["custom", "values"],
                version="v1"
            ):
                if mode == "custom":
                    yield event
                elif mode == "values":
                    final_state = event

            reply = final_state.get("reply", "")
            history_saved = True

            try:
                await asyncio.to_thread(
                    save_chat,
                    user_id,
                    conversation_id,
                    previous,
                    data.message,
                    reply,
                    final_state
                )
            except Exception:
                logger.exception("Chat history save failed")
                history_saved = False

            yield {
                "type": "final",
                "conversation_id": conversation_id,
                "reply": reply,
                "history_saved": history_saved,
                "needs_city": final_state.get("needs_city", False),
                "needs_address": final_state.get("needs_address", False),
                "awaiting_confirmation": (
                    final_state.get("pending") is not None
                ),
                "tool_calls": final_state.get("tool_count", 0),
                "usage": {
                    "input_tokens": final_state.get("input_tokens", 0),
                    "output_tokens": final_state.get("output_tokens", 0)
                }
            }



@router.post("/stream")
async def stream_chat(
    data: ChatRequest,
    user_id: str = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    async def events():
        try:
            async for event in run_chat(data, user_id, credentials.credentials):
                yield "data: " + json.dumps(event, ensure_ascii=False, default=str) + "\n\n"
        except Exception:
            logger.exception("Genie stream failed")
            yield 'data: {"type":"error","message":"Genie request failed"}\n\n'

    return StreamingResponse(
        events(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

@router.get("/history")
def chat_history(
    user_id: str = Depends(get_current_user)
):
    return list_chats(user_id)


@router.get("/history/{conversation_id}")
def get_conversation(
    conversation_id: UUID,
    user_id: str = Depends(get_current_user)
):
    chat = load_chat(user_id, conversation_id)

    if not chat:
        raise HTTPException(404, "Conversation not found")

    return chat

@router.post("")
async def chat(data: ChatRequest, user_id: str = Depends(get_current_user),
               credentials: HTTPAuthorizationCredentials = Depends(security)):
    trace = []
    try:
        async for event in run_chat(data,user_id,credentials.credentials):
            if event["type"] in {"tool_call","tool_result"}:
                trace.append(event)
            elif event["type"] == "final":
                return {**event,"tool_trace":trace}
    except HTTPException:
        raise
    except Exception:
        logger.exception("Genie request failed")
        raise HTTPException(502,"Genie could not process the request") from None
