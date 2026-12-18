from __future__ import annotations

from typing import Any

from .db import get_business
from .memory import memory
from .recommendations import create_recommendation


def generate_post(business_id: int, product_id: int | None, topic: str, post_type: str) -> dict[str, Any]:
    profile = get_business(business_id)
    product = None
    if product_id is not None:
        from .scope import ensure_product
        product = ensure_product(business_id, product_id)
        if not product:
            raise ValueError("Product not found")
    if not profile:
        raise ValueError("Business not found")
    memory_bank = f"business-{business_id}-product-{product_id}" if product_id else f"business-{business_id}"
    memory.recall(memory_bank, f"past marketing lessons for {topic}")
    location = profile["location"]
    area = location.split(",")[0].strip()
    business_name = profile["name"]
    product_name = profile["products"].split(",")[0].strip()
    category = profile.get("category", "business")
    caption = (
        f"{business_name} weekend treat alert! 🍰 Bring your favourite people from {area} for "
        f"fresh {product_name} and an affordable little celebration. "
        f"Drop by our {category} in {location} and make this weekend extra sweet!"
    )
    hashtags = [f"#{area.replace(' ', '')}", f"#{category.replace(' ', '')}", "#WeekendTreats", f"#{business_name.replace(' ', '')}"]
    result = {
        "caption": caption,
        "post_type": post_type,
        "hashtags": hashtags,
        "best_posting_time": "Saturday, 5:30 PM",
        "why_it_works": f"A cheerful {post_type} for {profile['audience']} uses the {topic} angle, names {location}, and keeps {profile['brand_tone']} brand tone.",
    }
    memory.safe_retain(memory_bank, f"Generated {post_type} about {topic}: {result['caption']}")
    result["recommendation_id"] = create_recommendation(business_id, "post", result["caption"], product_id)
    return result
