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


def _build_time_series(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(posts, key=lambda p: (p.get("date") or "", p.get("id") or 0))
    series: list[dict[str, Any]] = []
    for p in ordered:
        likes = int(p.get("likes") or 0)
        comments = int(p.get("comments") or 0)
        views = int(p.get("views") or 0)
        shares = p.get("shares")
        reach = p.get("reach")
        impressions = p.get("impressions")
        denom = reach if (isinstance(reach, (int, float)) and reach > 0) else (impressions if (isinstance(impressions, (int, float)) and impressions > 0) else None)
        total_interactions = likes + comments + (int(shares) if isinstance(shares, (int, float)) else 0)
        eng_rate = round((total_interactions / denom) * 100, 2) if denom else None
        series.append({
            "id": p.get("id"),
            "date": p.get("date"),
            "label": (p.get("date") or "")[-5:] or p.get("post_type"),
            "post_type": p.get("post_type"),
            "topic": p.get("topic"),
            "likes": likes,
            "comments": comments,
            "views": views,
            "shares": shares,
            "reach": reach,
            "impressions": impressions,
            "engagement": int(p.get("engagement") or (likes + comments)),
            "engagement_rate": eng_rate,
            "platform": p.get("platform", "manual"),
        })
    return series


def _build_monthly_progress(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group posts by month and compute month-over-month changes."""
    from collections import defaultdict
    
    monthly: dict[str, dict] = defaultdict(lambda: {"post_count": 0, "total_views": 0, "total_likes": 0, "total_comments": 0, "total_engagement": 0})
    
    for p in posts:
        date_str = p.get("date", "")
        if not date_str or len(date_str) < 7:
            continue
        month_key = date_str[:7]  # YYYY-MM
        monthly[month_key]["post_count"] += 1
        monthly[month_key]["total_views"] += int(p.get("views") or 0)
        monthly[month_key]["total_likes"] += int(p.get("likes") or 0)
        monthly[month_key]["total_comments"] += int(p.get("comments") or 0)
        monthly[month_key]["total_engagement"] += int(p.get("engagement") or 0)
    
    # Sort by month and compute changes
    sorted_months = sorted(monthly.items())
    result = []
    prev_month = None
    
    for month_key, data in sorted_months:
        avg_engagement = round(data["total_engagement"] / data["post_count"], 2) if data["post_count"] > 0 else 0
        avg_views = round(data["total_views"] / data["post_count"], 2) if data["post_count"] > 0 else 0
        
        entry = {
            "month": month_key,
            "post_count": data["post_count"],
            "total_views": data["total_views"],
            "average_views": avg_views,
            "total_likes": data["total_likes"],
            "total_comments": data["total_comments"],
            "total_engagement": data["total_engagement"],
            "average_engagement": avg_engagement,
        }
        
        if prev_month:
            views_change = round((data["total_views"] - prev_month["total_views"]) / prev_month["total_views"] * 100, 1) if prev_month["total_views"] > 0 else 0
            engagement_change = round((data["total_engagement"] - prev_month["total_engagement"]) / prev_month["total_engagement"] * 100, 1) if prev_month["total_engagement"] > 0 else 0
            entry["views_change_pct"] = views_change
            entry["engagement_change_pct"] = engagement_change
        
        result.append(entry)
        prev_month = data
    
    return result


def _build_structured_insights(
    posts: list[dict[str, Any]],
    by_type: list[dict[str, Any]],
    by_topic: list[dict[str, Any]],
    average: float,
    series: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not posts:
        return []
    insights: list[dict[str, Any]] = []
    top_type = by_type[0]
    type_chart = [{"name": item["name"], "value": item["average_engagement"]} for item in by_type[:5]]
    lift_pct = round(((top_type["average_engagement"] - average) / average) * 100, 1) if average > 0 else 0.0
    insights.append({
        "id": "format-leader",
        "title": f"{top_type['name'].capitalize()} is your highest-performing format",
        "explanation": (
            f"Across {len(posts)} logged post(s), {top_type['name']} posts averaged {top_type['average_engagement']} engagements "
            f"compared to the overall average of {average} ({'+' if lift_pct >= 0 else ''}{lift_pct}%)."
        ),
        "evidence": {
            "metric": "Average engagement",
            "top_value": top_type["average_engagement"],
            "overall_average": average,
            "sample_size": top_type["post_count"],
        },
        "chart_type": "bar",
        "chart_data": type_chart,
        "recommended_action": f"Prioritize {top_type['name']} posts for your next 2 product promotions and track response.",
    })

    if len(by_topic) >= 1:
        top_topic = by_topic[0]
        topic_chart = [{"name": item["name"][:18], "value": item["average_engagement"]} for item in by_topic[:5]]
        insights.append({
            "id": "topic-leader",
            "title": f"Top-performing topic: {top_topic['name']}",
            "explanation": (
                f"Posts about '{top_topic['name']}' averaged {top_topic['average_engagement']} engagements "
                f"across {top_topic['post_count']} post(s)."
            ),
            "evidence": {
                "metric": "Topic average engagement",
                "top_value": top_topic["average_engagement"],
                "sample_size": top_topic["post_count"],
            },
            "chart_type": "bar",
            "chart_data": topic_chart,
            "recommended_action": f"Create a follow-up variation around '{top_topic['name']}' with a clear local CTA.",
        })

    if len(series) >= 2:
        total_likes = sum(p["likes"] for p in series)
        total_comments = sum(p["comments"] for p in series)
        comment_ratio = round((total_comments / total_likes) * 100, 1) if total_likes > 0 else 0.0
        trend_chart = [{"name": p["label"], "value": p["engagement"]} for p in series[-8:]]
        insights.append({
            "id": "interaction-mix",
            "title": "Engagement trend & comment depth",
            "explanation": (
                f"Logged posts generated {total_likes} likes and {total_comments} comments "
                f"({comment_ratio}% comment-to-like ratio across {len(series)} posts)."
            ),
            "evidence": {
                "total_likes": total_likes,
                "total_comments": total_comments,
                "comment_to_like_pct": comment_ratio,
            },
            "chart_type": "line",
            "chart_data": trend_chart,
            "recommended_action": "Add a direct question in captions to lift comment-to-like conversation rate.",
        })
    return insights


def analyze_posts(business_id: int, product_id: int | None = None, include_ai: bool = True) -> dict[str, Any]:
    posts = list_posts(business_id, product_id)
    by_type, by_topic = _averages(posts, "post_type"), _averages(posts, "topic")
    average = round(mean([post["engagement"] for post in posts]), 2) if posts else 0
    best, worst = (max(posts, key=lambda post: post["engagement"]) if posts else None), (min(posts, key=lambda post: post["engagement"]) if posts else None)
    summary = "No posts have been logged yet. Add posts or import a CSV to start learning." if not posts else f"{by_type[0]['name']} posts averaged {by_type[0]['average_engagement']} engagements, while the {by_topic[0]['name']} topic averaged {by_topic[0]['average_engagement']}. The overall average was {average}. Use the stronger pattern in the next campaign."
    series = _build_time_series(posts)
    monthly_progress = _build_monthly_progress(posts)
    
    total_views = sum(int(p.get("views") or 0) for p in posts)
    average_views = round(total_views / len(posts), 2) if posts else 0
    
    metrics_availability = {
        "likes": bool(posts),
        "comments": bool(posts),
        "views": any(p.get("views") is not None and p.get("views") > 0 for p in posts),
        "shares": any(p.get("shares") is not None for p in posts),
        "reach": any(isinstance(p.get("reach"), (int, float)) and p.get("reach") > 0 for p in posts),
        "impressions": any(isinstance(p.get("impressions"), (int, float)) and p.get("impressions") > 0 for p in posts),
        "engagement_rate": any(s.get("engagement_rate") is not None for s in series),
    }
    insights = _build_structured_insights(posts, by_type, by_topic, average, series)
    result: dict[str, Any] = {
        "product_id": product_id,
        "post_count": len(posts),
        "total_views": total_views,
        "average_views": average_views,
        "average_engagement": average,
        "by_post_type": by_type,
        "by_topic": by_topic,
        "best_post": best,
        "worst_post": worst,
        "best_post_type": by_type[0] if by_type else None,
        "best_topic": by_topic[0] if by_topic else None,
        "summary": summary,
        "time_series": series,
        "monthly_progress": monthly_progress,
        "metrics_availability": metrics_availability,
        "insights": insights,
    }
    ai_report, ai_error = _generate_ai_report(business_id, product_id, result) if include_ai else ("", "")
    result["ai_report"] = ai_report
    result["ai_generated"] = bool(ai_report)
    if ai_error:
        result["ai_error"] = ai_error
    if ai_report:
        memory.safe_retain_for_scope(
            business_id,
            product_id,
            f"Performance insight: {ai_report}",
            context="analytics_report",
        )
    return result
