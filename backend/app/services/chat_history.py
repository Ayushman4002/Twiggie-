from datetime import datetime, timezone

from app.database import supabase


def list_chats(user_id):
    result = supabase.table("chat_threads").select(
        "id,title,updated_at"
    ).eq(
        "user_id", str(user_id)
    ).order(
        "updated_at", desc=True
    ).limit(100).execute()

    return result.data


def load_chat(user_id, conversation_id):
    result = supabase.table("chat_threads").select("*").eq(
        "user_id", str(user_id)
    ).eq(
        "id", str(conversation_id)
    ).execute()

    return result.data[0] if result.data else None


def save_chat(user_id, conversation_id, previous, message, reply, state):
    messages = list((previous or {}).get("messages", []))

    messages.extend([
        {"role": "user", "content": message},
        {"role": "assistant", "content": reply}
    ])

    title = (previous or {}).get("title") or message[:60]

    supabase.table("chat_threads").upsert({
        "user_id": str(user_id),
        "id": str(conversation_id),
        "title": title,
        "messages": messages,
        "context": {
            "explicit_cart_budget": state.get("explicit_cart_budget"),
            "max_eta": state.get("max_eta"),
            "requested_diet": state.get("requested_diet"),
            "extra_allergens": state.get("extra_allergens", [])
        },
        "updated_at": datetime.now(timezone.utc).isoformat()
    }, on_conflict="user_id,id").execute()