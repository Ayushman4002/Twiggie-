from uuid import uuid4
from secrets import token_urlsafe
from fastapi import HTTPException
from app.database import supabase, get_auth_client


def create_account(email, password, profile):
    try:
        result = supabase.auth.admin.create_user({
            "email": email,
            "password": password,
            "email_confirm": True,
            "app_metadata": {"twiggy_eval": True}
        })
        user_id = result.user.id
    except Exception:
        raise HTTPException(400, "Account creation failed")

    try:
        supabase.table("profiles").insert({
            "id": user_id,
            **profile
        }).execute()
    except Exception:
        supabase.auth.admin.delete_user(user_id)
        raise HTTPException(500, "Profile creation failed")

    return user_id



def login(email, password):
    try:
        client = get_auth_client()

        result = client.auth.sign_in_with_password({
            "email": email,
            "password": password
        })

        return {
            "token": result.session.access_token,
            "token_type": "bearer",
            "user_id": result.user.id
        }

    except Exception as e:
        pass
        raise HTTPException(401, "Invalid credentials")

def is_verified_user(user):
    metadata = user.app_metadata or {}
    return bool(user.email_confirmed_at and (metadata.get("twiggy_eval") is True or (user.email and metadata.get("twiggy_verified_email") == user.email.strip().lower())))

def verify_token(token):
    try:
        result = get_auth_client().auth.get_user(token)

        if not result.user or not is_verified_user(result.user):
            raise ValueError("Invalid user")

        return result.user.id

    except Exception:
        raise HTTPException(401, "Invalid or expired token")

def get_profile(user_id):
    result = supabase.table("profiles") \
        .select("*") \
        .eq("id", user_id) \
        .execute()

    if not result.data:
        raise HTTPException(404, "Profile not found")

    return result.data[0]

def create_eval_user(data):
    email = f"eval-{uuid4().hex}@example.com"
    password = token_urlsafe(24)

    profile = data.model_dump()

    city_centers = {
    "bengaluru": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567)
}

    coordinates = city_centers.get(data.city.strip().lower())

    if coordinates is None:
        raise HTTPException(400, "Unsupported city")

    profile["city"] = next(c for c in ["Bengaluru","Mumbai","Delhi","Hyderabad","Chennai","Pune"] if c.lower() == data.city.strip().lower())
    profile["lat"], profile["lng"] = coordinates
    profile["address"] = f"Simulated delivery address, {data.city}"

    profile["full_name"] = "Evaluation User"

    create_account(email, password, profile)

    result = login(email, password)

    return {"token": result["token"]}