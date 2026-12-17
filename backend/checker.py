from __future__ import annotations

from typing import Any

from .db import get_business
from .memory import memory


def check_post(business_id: int, caption: str) -> dict[str, Any]:
    profile = get_business(business_id)
    if not profile:
        raise ValueError("Business not found")
    lower = caption.lower()
    issues: list[str] = []
    fixes: list[str] = []
    if "hyderabad" not in lower and "kukatpally" not in lower:
        issues.append("Missing location")
        fixes.append("Add Kukatpally, Hyderabad so nearby customers know where to visit.")
    if not any(term in lower for term in ("order", "dm", "call", "book", "drop by")):
        issues.append("Missing call to action")
        fixes.append("Add a clear action such as visiting, ordering, or sending a message.")
    if "contact" not in lower and "order" not in lower and "dm" not in lower:
        issues.append("Missing contact or ordering information")
        fixes.append("Mention how customers can order or contact the bakery.")
    if len(caption.split()) < 6:
        issues.append("Offer is unclear")
        fixes.append("Name the product, value, and occasion more specifically.")
    improved = f"Fresh cakes are ready at Sweet Corner in {profile['location']}! Visit us for an affordable treat for students and families, or DM us to order your next celebration cake."
    result = {"issues": issues, "improved_caption": improved, "fixes": fixes}
    memory.retain(f"business-{business_id}", f"Caption check: {issues}")
    return result
