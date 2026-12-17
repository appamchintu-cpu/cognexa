import asyncio
import json
import os
import sqlite3
from typing import Any

from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict

from .db import DEFAULT, FIELDS, ensure_default, get_business, path, save_business
from .demo_seed import seed_demo
from .generator import generate_post
from .ai_config import get_config, save_config, status as ai_status
from .analyzer import analyze_posts
from .competitors import add_competitor, discover_competitors, discover_competitors_async, list_competitors, remove_competitor, research_competitor
from .creators import discover_creators, dismiss_creator, save_creator
from .campaigns import generate_campaign
from .checker import check_post
from .assistant import answer_async, clear_assistant_cache
from .memory import HindsightError, memory
from .connectors.social import CSVValidationError
from .posts import add_post, clear_posts, import_posts, list_posts
from .search_service import SearchProviderError, search_service
from .search_tools import search_industry_trends, search_news
from .products import create_product, delete_product, get_product, list_products, set_active_product, update_product
from .recommendations import learn, link_post, update_status
from .trends import add_observation, get_trends

app = FastAPI(title="MarketMind", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["*"], allow_headers=["*"])


class GeneratePostRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    topic: str = "weekend offer"
    post_type: str = "reel"


class PostRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    post_type: str
    topic: str
    likes: int = 0
    comments: int = 0
    date: str


class Business(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str
    category: str
    location: str
    audience: str
    products: str
    price_range: str
    goal: str
    brand_tone: str


class ProductRequest(BaseModel):
    name: str
    description: str = ""
    category: str = ""
    target_audience: str = ""
    positioning: str = ""
    marketing_goal: str = ""
    target_geography: str = ""


@app.on_event("startup")
def startup() -> None:
    ensure_default()
    seed_demo()


@app.on_event("shutdown")
def shutdown() -> None:
    memory.close()


@app.get("/health")
def health() -> dict[str, Any]:
    mem_health = memory.health_check(live=False)
    return {
        "status": "ok",
        "memory": memory.mode,
        "memory_cloud": mem_health,
        "llm": ai_status(),
        "search_provider": "tavily",
        "search": "configured" if search_service.is_configured() else "unconfigured",
    }


class MemoryQueryRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    query: str
    budget: str = "low"


@app.get("/memory/health")
def memory_health() -> dict[str, Any]:
    return memory.health_check()


@app.get("/memory/banks")
def list_memory_banks(business_id: int = 1) -> dict[str, Any]:
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    return {"banks": memory.list_banks(business_id=business_id)}


@app.post("/memory/recall")
def memory_recall(request: MemoryQueryRequest) -> dict[str, Any]:
    try:
        return memory.recall_for_scope(request.business_id, request.product_id, request.query)
    except HindsightError as exc:
        raise HTTPException(exc.status_code, {"code": exc.code, "message": str(exc)}) from exc


@app.post("/memory/reflect")
def memory_reflect(request: MemoryQueryRequest) -> dict[str, Any]:
    try:
        return memory.reflect_for_scope(request.business_id, request.product_id, request.query, budget=request.budget)
    except HindsightError as exc:
        raise HTTPException(exc.status_code, {"code": exc.code, "message": str(exc)}) from exc


class SearchTestRequest(BaseModel):
    q: str = "bakery market trends"
    max_results: int = 5


class SearchExtractRequest(BaseModel):
    urls: list[str]


class LiveTrendsRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    range_days: int = 30
    query: str = ""


@app.get("/search/health")
def search_health() -> dict[str, Any]:
    return {
        "provider": "tavily",
        "configured": search_service.is_configured(),
    }


@app.post("/search/test")
async def search_test(request: SearchTestRequest | None = None) -> dict[str, Any]:
    import asyncio

    query = (request.q if request else "bakery market trends").strip() or "bakery market trends"
    limit = request.max_results if request else 5
    try:
        return await asyncio.to_thread(search_service.search_web, query, max_results=limit)
    except SearchProviderError as exc:
        raise HTTPException(exc.status_code, {"code": exc.code, "message": str(exc)}) from exc


@app.post("/search/extract")
async def search_extract(request: SearchExtractRequest) -> dict[str, Any]:
    import asyncio

    try:
        return await asyncio.to_thread(search_service.extract_page, request.urls)
    except SearchProviderError as exc:
        raise HTTPException(exc.status_code, {"code": exc.code, "message": str(exc)}) from exc


@app.get("/ai/config")
def read_ai_config() -> dict[str, Any]:
    return get_config()


@app.put("/ai/config")
def update_ai_config(config: dict[str, str]) -> dict[str, Any]:
    return save_config(config)


@app.post("/generate-post")
def create_post(request: GeneratePostRequest) -> dict[str, Any]:
    try:
        return generate_post(request.business_id, request.product_id, request.topic, request.post_type)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


class RecommendationStatusRequest(BaseModel):
    status: str
    product_id: int | None = None


class RecommendationProductRequest(BaseModel):
    product_id: int | None = None


class RecommendationLinkRequest(BaseModel):
    linked_post_id: int
    product_id: int | None = None


class AnalyzeRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    include_ai: bool = True


class TrendObservationRequest(BaseModel):
    business_id: int = 1
    product_id: int
    topic: str
    value: float | None = None
    observation_date: str
    source: str
    source_url: str | None = None
    geography: str | None = None
    verification: str = "unverified"


class CheckPostRequest(BaseModel):
    business_id: int = 1
    caption: str


class AssistantRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    message: str
    history: list[dict[str, str]] = []


class CompetitorRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    name: str
    location: str = "Not available"
    price_range: str = "Not available"
    posting_frequency: str = "Not available"
    content_types: str = "Not available"
    topics: str = "Not available"
    engagement_trend: str = "Not available"
    source_url: str = "sample://manual"
    source_note: str = "Public source; sample data"


class DiscoverCompetitorsRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    refresh: bool = False


@app.post("/competitors/discover")
async def discover(request: DiscoverCompetitorsRequest) -> dict[str, Any]:
    if not get_business(request.business_id):
        raise HTTPException(404, "Business not found")
    try:
        return {"competitors": await discover_competitors_async(request.business_id, request.product_id, refresh=request.refresh)}
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/competitors")
def competitors(business_id: int = 1, product_id: int | None = None) -> list[dict[str, Any]]:
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    if product_id is not None:
        from .scope import ensure_product
        if not ensure_product(business_id, product_id):
            raise HTTPException(404, "Product not found")
    return list_competitors(business_id, product_id)


@app.post("/trends")
def trends(request: AnalyzeRequest) -> dict[str, Any]:
    if not get_business(request.business_id):
        raise HTTPException(404, "Business not found")
    try:
        return {"trends": get_trends(request.business_id, request.product_id)}
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/trends/live")
async def live_trends(request: LiveTrendsRequest) -> dict[str, Any]:
    import asyncio

    profile = get_business(request.business_id)
    if not profile:
        raise HTTPException(404, "Business not found")
    product = None
    if request.product_id is not None:
        from .scope import ensure_product

        product = ensure_product(request.business_id, request.product_id)
        if not product:
            raise HTTPException(404, "Product not found")

    if not search_service.is_configured():
        return {
            "configured": False,
            "provider": "tavily",
            "keywords": [],
            "timeline": [],
            "averages": [],
            "rising_queries": [],
            "trending_now": [],
            "search_mentions": [],
            "news_items": [],
            "error": "TAVILY_API_KEY is not configured.",
        }

    terms: list[str] = []
    if request.query.strip():
        terms.append(request.query.strip()[:60])
    if product:
        if product.get("name"):
            terms.append(str(product["name"]).strip())
        if product.get("category") and str(product["category"]).strip().lower() not in {t.lower() for t in terms}:
            terms.append(str(product["category"]).strip())
    if profile.get("category") and str(profile["category"]).strip().lower() not in {t.lower() for t in terms}:
        terms.append(str(profile["category"]).strip())
    if not terms:
        terms = ["market"]
    context = {"profile": profile, "product": product}
    search_query_text = " ".join(terms[:2])

    trends_res, news_res = await asyncio.gather(
        search_industry_trends(search_query_text, context=context),
        search_news(search_query_text, days=min(max(request.range_days, 1), 30), context=context),
        return_exceptions=True,
    )

    tr = trends_res if isinstance(trends_res, dict) else {}
    nw = news_res if isinstance(news_res, dict) else {}
    err = ""
    if isinstance(trends_res, Exception):
        err = str(trends_res)
    elif isinstance(news_res, Exception) and not tr:
        err = str(news_res)

    mentions = tr.get("results") or []
    news_items = nw.get("results") or []
    return {
        "configured": True,
        "provider": "tavily",
        "keywords": terms[:3],
        "geo": str((product or {}).get("target_geography") or profile.get("location") or ""),
        "date_range": f"{request.range_days}d",
        "timeline": [],
        "averages": [],
        "rising_queries": [],
        "trending_now": [],
        "search_mentions": mentions,
        "news_items": news_items,
        "source_url": tr.get("source_url") or nw.get("source_url") or "",
        "metric_note": "Web and news research via Tavily; Google Trends 0-100 index metrics are not fabricated from web search.",
        "error": err,
    }


@app.post("/trends/observations", status_code=201)
def create_trend_observation(request: TrendObservationRequest) -> dict[str, Any]:
    if not get_business(request.business_id):
        raise HTTPException(404, "Business not found")
    try:
        return add_observation(request.business_id, request.model_dump())
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/generate-campaign")
def create_campaign(request: AnalyzeRequest) -> dict[str, Any]:
    try:
        return generate_campaign(request.business_id, request.product_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/check-post")
def check_post_route(request: CheckPostRequest) -> dict[str, Any]:
    try:
        return check_post(request.business_id, request.caption)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/assistant")
async def assistant_route(request: AssistantRequest) -> dict[str, Any]:
    try:
        return await answer_async(request.business_id, request.product_id, request.message, request.history)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/assistant/stream")
async def assistant_stream_route(request: AssistantRequest) -> StreamingResponse:
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    async def on_progress(event: dict[str, Any]) -> None:
        await queue.put(f"data: {json.dumps(event)}\n\n")

    async def runner() -> None:
        try:
            result = await answer_async(
                request.business_id,
                request.product_id,
                request.message,
                request.history,
                on_progress=on_progress,
            )
            await queue.put(f"data: {json.dumps({'type': 'done', 'data': result})}\n\n")
        except ValueError as exc:
            await queue.put(f"data: {json.dumps({'type': 'error', 'detail': str(exc)})}\n\n")
        except Exception as exc:
            await queue.put(f"data: {json.dumps({'type': 'error', 'detail': str(exc)})}\n\n")
        finally:
            await queue.put(None)

    asyncio.create_task(runner())

    async def event_gen():
        while True:
            chunk = await queue.get()
            if chunk is None:
                break
            yield chunk

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.post("/creators/discover")
def discover_creator_list(request: AnalyzeRequest) -> dict[str, Any]:
    if not get_business(request.business_id):
        raise HTTPException(404, "Business not found")
    return {"creators": discover_creators(request.business_id)}


@app.post("/creators/{creator_id}/dismiss")
def dismiss_creator_route(creator_id: int, request: AnalyzeRequest) -> dict[str, bool]:
    if not dismiss_creator(creator_id, request.business_id):
        raise HTTPException(404, "Creator not found")
    return {"dismissed": True}


@app.post("/creators/{creator_id}/save")
def save_creator_route(creator_id: int, request: AnalyzeRequest) -> dict[str, bool]:
    if not save_creator(creator_id, request.business_id):
        raise HTTPException(404, "Creator not found")
    return {"saved": True}


@app.post("/competitors", status_code=201)
def create_competitor(request: CompetitorRequest) -> dict[str, Any]:
    if not get_business(request.business_id):
        raise HTTPException(404, "Business not found")
    try:
        return add_competitor(request.business_id, request.model_dump())
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.delete("/competitors/{competitor_id}", status_code=204)
def delete_competitor(competitor_id: int) -> None:
    if not remove_competitor(competitor_id):
        raise HTTPException(404, "Competitor not found")


@app.post("/competitors/{competitor_id}/research")
def research(competitor_id: int) -> dict[str, Any]:
    result = research_competitor(competitor_id)
    if not result:
        raise HTTPException(404, "Competitor not found")
    return result


@app.post("/recommendations/{recommendation_id}/status")
def recommendation_status(recommendation_id: int, request: RecommendationStatusRequest) -> dict[str, Any]:
    result = update_status(recommendation_id, request.status, request.product_id)
    if not result:
        raise HTTPException(404, "Recommendation not found or invalid status")
    return result


@app.post("/recommendations/{recommendation_id}/link")
def recommendation_link(recommendation_id: int, request: RecommendationLinkRequest) -> dict[str, Any]:
    result = link_post(recommendation_id, request.linked_post_id, request.product_id)
    if not result:
        raise HTTPException(404, "Recommendation not found")
    return result


@app.post("/learn")
def learn_route(request: AnalyzeRequest) -> dict[str, Any]:
    if not get_business(request.business_id):
        raise HTTPException(404, "Business not found")
    return learn(request.business_id, request.product_id)


@app.post("/analyze")
def analyze(request: AnalyzeRequest) -> dict[str, Any]:
    if not get_business(request.business_id):
        raise HTTPException(404, "Business not found")
    return analyze_posts(request.business_id, request.product_id, include_ai=request.include_ai)


@app.post("/posts", status_code=201)
def create_tracked_post(request: PostRequest) -> dict[str, Any]:
    if not get_business(request.business_id):
        raise HTTPException(404, "Business not found")
    created = add_post(request.business_id, request.model_dump())
    clear_assistant_cache()
    return created


@app.get("/posts")
def read_posts(business_id: int = 1, product_id: int | None = None) -> list[dict[str, Any]]:
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    if product_id is not None:
        from .scope import ensure_product
        if not ensure_product(business_id, product_id):
            raise HTTPException(404, "Product not found")
    return list_posts(business_id, product_id)


@app.delete("/posts")
def remove_posts(business_id: int = 1, product_id: int | None = None) -> dict[str, int]:
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    if product_id is not None:
        from .scope import ensure_product
        if not ensure_product(business_id, product_id):
            raise HTTPException(404, "Product not found")
    deleted = clear_posts(business_id, product_id)
    clear_assistant_cache()
    return {"deleted": deleted}


@app.post("/posts/import-csv")
def import_csv(business_id: int = 1, product_id: int | None = None, content: str = Body(..., media_type="text/csv")) -> dict[str, int]:
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    try:
        imported = import_posts(business_id, content, product_id)
        clear_assistant_cache()
        return {"imported": imported}
    except CSVValidationError as exc:
        raise HTTPException(400, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/connectors/social")
def social_connectors() -> dict[str, str]:
    return {"default": "CSV import", "youtube": "OAuth adapter placeholder", "instagram": "Instagram Graph API requires a business account and app review"}


@app.post("/business/{business_id}/products", status_code=201)
def create_business_product(business_id: int, product: ProductRequest) -> dict[str, Any]:
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    return create_product(business_id, product.model_dump())


@app.get("/business/{business_id}/products")
def read_business_products(business_id: int) -> list[dict[str, Any]]:
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    return list_products(business_id)


@app.get("/business/{business_id}/products/{product_id}")
def read_business_product(business_id: int, product_id: int) -> dict[str, Any]:
    product = get_product(business_id, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    return product


@app.post("/business/{business_id}/products/{product_id}/activate")
def activate_business_product(business_id: int, product_id: int) -> dict[str, Any]:
    product = set_active_product(business_id, product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    return product


@app.put("/business/{business_id}/products/{product_id}")
def edit_business_product(business_id: int, product_id: int, product: ProductRequest) -> dict[str, Any]:
    updated = update_product(business_id, product_id, product.model_dump())
    if not updated:
        raise HTTPException(404, "Product not found")
    return updated


@app.delete("/business/{business_id}/products/{product_id}")
def remove_business_product(business_id: int, product_id: int) -> dict[str, bool]:
    if not delete_product(business_id, product_id):
        raise HTTPException(404, "Product not found")
    return {"deleted": True}


@app.get("/business/{business_id}")
def read_business(business_id: int) -> dict[str, Any]:
    business = get_business(business_id)
    if not business:
        raise HTTPException(404, "Business not found")
    return business


@app.post("/business", status_code=201)
def create_business(business: Business) -> dict[str, Any]:
    ensure_default()
    with sqlite3.connect(path()) as db:
        cursor = db.execute("INSERT INTO businesses(name, category, location, audience, products, price_range, goal, brand_tone) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", tuple(getattr(business, field) for field in FIELDS))
        business_id = cursor.lastrowid
    return save_business(business_id, business.model_dump())


@app.post("/reset-demo")
def reset_demo() -> dict[str, str]:
    with sqlite3.connect(path()) as db:
        for table in ("posts", "competitors", "creators", "recommendations", "memories", "trend_observations", "products"):
            db.execute(f"DROP TABLE IF EXISTS {table}")
        db.execute("DELETE FROM businesses WHERE id != 1")
        db.execute("UPDATE businesses SET name = ?, category = ?, location = ?, audience = ?, products = ?, price_range = ?, goal = ?, brand_tone = ? WHERE id = 1", tuple(DEFAULT[field] for field in FIELDS))
    seed_demo()
    if not list_products(1):
        create_product(1, {"name": "Birthday Cakes", "description": "Custom cakes for local celebrations", "category": "Cakes", "target_audience": "Families and college students", "positioning": "Affordable, cheerful custom cakes", "marketing_goal": "Increase celebration cake orders", "target_geography": "Kukatpally, Hyderabad"})
        create_product(1, {"name": "Cookies", "description": "Everyday cookies and gifting boxes", "category": "Cookies", "target_audience": "Families, students, and gift buyers", "positioning": "Affordable local treats for sharing", "marketing_goal": "Increase repeat visits", "target_geography": "Kukatpally, Hyderabad"})
    return {"status": "reset"}


@app.put("/business/{business_id}")
def update_business(business_id: int, business: Business) -> dict[str, Any]:
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    return save_business(business_id, business.model_dump())
