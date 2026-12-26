from math import radians, sin, cos, sqrt, atan2, ceil
from fastapi import HTTPException
from app.database import supabase
from app.services.auth_service import get_profile
from app.agent.constraints import allowed_dish


CITY_CENTERS = {"Bengaluru": (12.9716,77.5946), "Mumbai": (19.0760,72.8777),
                "Delhi": (28.6139,77.2090), "Hyderabad": (17.3850,78.4867),
                "Chennai": (13.0827,80.2707), "Pune": (18.5204,73.8567)}

def origin(profile):
    if profile.get("lat") is not None and profile.get("lng") is not None:
        return profile["lat"], profile["lng"]
    return CITY_CENTERS.get(profile.get("city"), (None,None))

def calculate_distance(lat1, lng1, lat2, lng2):
    if None in (lat1, lng1, lat2, lng2):
        return None

    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)

    a = (
        sin(dlat / 2) ** 2
        + cos(radians(lat1))
        * cos(radians(lat2))
        * sin(dlng / 2) ** 2
    )

    a = min(1, max(0, a))
    return round(6371 * 2 * atan2(sqrt(a), sqrt(1 - a)), 2)


def calculate_eta(distance, prep_minutes):
    if distance is None or prep_minutes is None:
        return None

    return prep_minutes + ceil(distance / 25 * 60) + 5


def normalize(value):
    return str(value).strip().lower()


def is_dish_allowed(dish, profile):
    return allowed_dish(dish, profile)


def effective_budget(profile, requested):
    values = [v for v in (profile.get("budget"), requested) if v is not None]
    return min(values) if values else None


def search_restaurants(user_id, filters):
    profile = get_profile(user_id)

    query = (
        supabase.table("restaurants")
        .select("*")
        .ilike("city", profile["city"])
    )

    if filters.cuisine:
        query = query.ilike("cuisine", f"%{filters.cuisine}%")

    if filters.min_rating is not None:
        query = query.gte("rating", filters.min_rating)

    if filters.open_only:
        query = query.eq("is_open", True)

    restaurants = query.execute().data

    if not restaurants:
        return {"count": 0, "restaurants": []}

    restaurant_ids = [r["id"] for r in restaurants]

    budget = effective_budget(profile, filters.max_price)

    dishes = []
    offset = 0

    while True:
        dish_query = supabase.table("dishes").select("*").in_("restaurant_id", restaurant_ids)
        if budget is not None:
            dish_query = dish_query.lte("price", budget)
        batch = (
            dish_query.order("id")
            .range(offset, offset + 499)
            .execute()
            .data
        )

        dishes.extend(batch)

        if len(batch) < 500:
            break

        offset += 500

    suitable_dishes = {}

    for dish in dishes:
        if filters.dish_name and filters.dish_name.lower() not in dish["name"].lower():
            continue
        if filters.min_spice_level is not None and dish["spice_level"] < filters.min_spice_level:
            continue
        if is_dish_allowed(dish, profile):
            suitable_dishes.setdefault(
                dish["restaurant_id"], []
            ).append(dish)

    results = []

    for restaurant in restaurants:
        matching = suitable_dishes.get(restaurant["id"], [])

        if not matching:
            continue

        distance = calculate_distance(
            *origin(profile),
            restaurant.get("lat"),
            restaurant.get("lng")
        )

        if filters.max_eta_minutes is not None:
            matching = [d for d in matching if (eta := calculate_eta(distance, d.get("prep_minutes"))) is not None and eta <= filters.max_eta_minutes]
            if not matching:
                continue

        prep_times = [
            d["prep_minutes"] for d in matching
            if d.get("prep_minutes") is not None
        ]

        restaurant.pop("description", None)

        restaurant["eta_is_approximate"] = profile.get("lat") is None or profile.get("lng") is None
        restaurant["distance_km"] = distance
        restaurant["matching_dishes"] = len(matching)
        restaurant["minimum_price"] = min(
            d["price"] for d in matching
        )
        restaurant["estimated_eta_minutes"] = calculate_eta(
            distance,
            min(prep_times) if prep_times else None
        )

        results.append(restaurant)

    results.sort(
        key=lambda r: r.get("rating") or 0,
        reverse=True
    )

    return {
        "count": len(results),
        "restaurants": results
    }


def get_menu(user_id, restaurant_id, filters):
    profile = get_profile(user_id)

    restaurants = (
        supabase.table("restaurants")
        .select("*")
        .eq("id", restaurant_id)
        .ilike("city", profile["city"])
        .execute()
        .data
    )

    if not restaurants:
        raise HTTPException(404, "Restaurant not found")

    restaurant = restaurants[0]

    if not restaurant["is_open"]:
        raise HTTPException(409, "Restaurant is closed")

    budget = effective_budget(profile, filters.max_price)

    query = (
        supabase.table("dishes")
        .select("*")
        .eq("restaurant_id", restaurant_id)
    )
    if budget is not None:
        query = query.lte("price", budget)

    if filters.spice_level is not None:
        query = query.eq("spice_level", filters.spice_level)

    if filters.search:
        query = query.ilike("name", f"%{filters.search}%")

    dishes = query.execute().data

    distance = calculate_distance(
        *origin(profile),
        restaurant.get("lat"),
        restaurant.get("lng")
    )

    results = []

    for dish in dishes:
        if not is_dish_allowed(dish, profile):
            continue

        dish["estimated_eta_minutes"] = calculate_eta(
            distance,
            dish.get("prep_minutes")
        )

        results.append(dish)

    return {
        "restaurant_id": restaurant_id,
        "restaurant_name": restaurant["name"],
        "is_open": restaurant["is_open"],
        "distance_km": distance,
        "eta_is_approximate": profile.get("lat") is None or profile.get("lng") is None,
        "count": len(results),
        "dishes": results
    }