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
    location_parts = [part.strip().lower() for part in profile["location"].split(",") if part.strip()]
    if not any(loc in lower for loc in location_parts):
        issues.append("Missing location")
        fixes.append(f"Add {profile['location']} so nearby customers know where to visit.")
    if not any(term in lower for term in ("order", "dm", "call", "book", "drop by")):
        issues.append("Missing call to action")
        fixes.append("Add a clear action such as visiting, ordering, or sending a message.")
    if "contact" not in lower and "order" not in lower and "dm" not in lower:
        issues.append("Missing contact or ordering information")
        fixes.append(f"Mention how customers can order or contact {profile['name']}.")
    if len(caption.split()) < 6:
        issues.append("Offer is unclear")
        fixes.append("Name the product, value, and occasion more specifically.")
    improved = f"Fresh {profile.get('products', 'products').split(',')[0].strip()} ready at {profile['name']} in {profile['location']}! Visit us for an affordable treat for {profile.get('audience', 'customers')}, or DM us to order."
    result = {"issues": issues, "improved_caption": improved, "fixes": fixes}
    memory.safe_retain(f"business-{business_id}", f"Caption check: {issues}")
    return result
