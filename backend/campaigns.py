from __future__ import annotations

from typing import Any

from .analyzer import analyze_posts
from .db import get_business
from .memory import memory
from .recommendations import create_recommendation, lessons_for


def generate_campaign(business_id: int, product_id: int | None = None) -> dict[str, Any]:
    profile = get_business(business_id)
    product = None
    if product_id is not None:
        from .scope import ensure_product
        product = ensure_product(business_id, product_id)
        if not product:
            raise ValueError("Product not found")
    if not profile:
        raise ValueError("Business not found")
    analysis = analyze_posts(business_id, product_id)
    best_type = analysis["best_post_type"]["name"] if analysis["best_post_type"] else "reel"
    best_topic = analysis["best_topic"]["name"] if analysis["best_topic"] else "weekend treats"
    tone = profile["brand_tone"]
    premium = "premium" in tone.lower() or "professional" in tone.lower()
    voice = "Use polished, specific language and restrained calls to action." if premium else "Use warm, cheerful language with an easy local invitation."
    ideas = [
        ("Monday", "Fresh week product spotlight", "image", profile["audience"]),
        ("Tuesday", f"{best_topic.title()} behind-the-scenes", best_type, profile["audience"]),
        ("Wednesday", "Student-friendly midweek treat", "reel", "college students"),
        ("Thursday", "Customer celebration idea", "carousel", "families and local customers"),
        ("Friday", "Weekend pre-order reminder", "reel", "college students and families"),
        ("Saturday", "Bakery visit and offer", best_type, "nearby families"),
        ("Sunday", "Next-week pre-order prompt", "story", "returning customers"),
    ]
    days = [{"day": day, "idea": idea, "post_type": post_type, "audience": audience, "why": f"{voice} This supports visits and orders in {profile['location']}."} for day, idea, post_type, audience in ideas]
    learned = lessons_for(business_id, product_id)
    lesson_reference = f" Also applying {len(learned)} learned result lesson(s)." if learned else ""
    reference = f"Because {best_type} posts and the {best_topic} topic performed best, Tuesday and Saturday prioritize that pattern.{lesson_reference}"
    result = {"tone": tone, "learning_reference": reference, "days": days, "local_notes": [f"Use local hashtags for {profile['location']}", "Consider a nearby business partnership", "Follow each ad platform's audience-targeting rules"]}
    memory_bank = f"business-{business_id}-product-{product_id}" if product_id else f"business-{business_id}"
    memory.safe_retain(memory_bank, f"Generated campaign: {reference}")
    result["recommendation_id"] = create_recommendation(business_id, "campaign", reference, product_id)
    return result
