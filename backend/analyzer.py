from __future__ import annotations
from collections import defaultdict
import json
from statistics import mean
from typing import Any
from .ai_config import chat as ai_chat
from .db import get_business
from .memory import memory
from .posts import list_posts
from .products import get_product


def _averages(posts: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    groups: dict[str, list[int]] = defaultdict(list)
    for post in posts:
        groups[post[field]].append(post["engagement"])
    return sorted([{"name": name, "average_engagement": round(mean(values), 2), "post_count": len(values)} for name, values in groups.items()], key=lambda item: item["average_engagement"], reverse=True)


def _generate_ai_report(
    business_id: int,
    product_id: int | None,
    computed: dict[str, Any],
) -> tuple[str, str]:
    if not computed.get("post_count"):
        return "", ""
    business = get_business(business_id) or {}
    product = get_product(business_id, product_id) if product_id else None
    system_prompt = (
        "You are MarketMind's social analytics strategist. "
        "All numbers are already computed in MarketMind — NEVER invent or alter numbers. "
        "Explain the performance pattern clearly in plain text (no markdown headers or asterisks): "
        "1) What is working best and why, 2) What is underperforming, 3) 3 specific next-post actions for this business/product."
    )
    payload = {
        "business": {
            "name": business.get("name"),
            "category": business.get("category"),
            "location": business.get("location"),
            "goal": business.get("goal"),
        },
        "product": {
            "name": product.get("name"),
            "category": product.get("category"),
            "target_audience": product.get("target_audience"),
            "target_geography": product.get("target_geography"),
        }
        if product
        else None,
        "computed_metrics": {
            "post_count": computed["post_count"],
            "average_engagement": computed["average_engagement"],
            "by_post_type": computed["by_post_type"],
            "top_topics": computed["by_topic"][:5],
            "best_post": computed["best_post"],
            "worst_post": computed["worst_post"],
        },
    }
    try:
        report = ai_chat(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Write a concise performance report from this computed data:\n{json.dumps(payload, default=str)}"},
            ]
        )
        return (report or "").strip(), ""
    except Exception as exc:
        return "", str(exc)


def analyze_posts(business_id: int, product_id: int | None = None, include_ai: bool = True) -> dict[str, Any]:
    posts = list_posts(business_id, product_id)
    by_type, by_topic = _averages(posts, "post_type"), _averages(posts, "topic")
    average = round(mean([post["engagement"] for post in posts]), 2) if posts else 0
    best, worst = (max(posts, key=lambda post: post["engagement"]) if posts else None), (min(posts, key=lambda post: post["engagement"]) if posts else None)
    summary = "No posts have been logged yet. Add posts or import a CSV to start learning." if not posts else f"{by_type[0]['name']} posts averaged {by_type[0]['average_engagement']} engagements, while the {by_topic[0]['name']} topic averaged {by_topic[0]['average_engagement']}. The overall average was {average}. Use the stronger pattern in the next campaign."
    result: dict[str, Any] = {
        "product_id": product_id,
        "post_count": len(posts),
        "average_engagement": average,
        "by_post_type": by_type,
        "by_topic": by_topic,
        "best_post": best,
        "worst_post": worst,
        "best_post_type": by_type[0] if by_type else None,
        "best_topic": by_topic[0] if by_topic else None,
        "summary": summary,
    }
    ai_report, ai_error = _generate_ai_report(business_id, product_id, result) if include_ai else ("", "")
    result["ai_report"] = ai_report
    result["ai_generated"] = bool(ai_report)
    if ai_error:
        result["ai_error"] = ai_error
    if ai_report:
        memory.retain_for_scope(
            business_id,
            product_id,
            f"Performance insight: {ai_report}",
            context="analytics_report",
        )
    return result
