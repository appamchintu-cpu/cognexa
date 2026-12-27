import asyncio
import json
import os
import sqlite3
from typing import Any

from fastapi import Body, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict

from .db import DEFAULT, FIELDS, ensure_default, get_business, path, save_business
from .demo_seed import seed_demo
from .generator import generate_post
from .ai_config import get_config, save_config, status as ai_status
from . import api_keys
from .analyzer import analyze_posts
from .competitors import add_competitor, discover_competitors, discover_competitors_async, list_competitors, remove_competitor, research_competitor
from .creators import discover_creators, dismiss_creator, save_creator
from .campaigns import generate_campaign
from .checker import check_post
from .assistant import answer_async, clear_assistant_cache
from .simulator import (
    SimulationProviderError,
    SimulationValidationError,
    get_simulation,
    list_simulations,
    run_simulation,
)
from .trend_intelligence import (
    discover_topics,
    get_provider_statuses,
    list_historical_observations,
    restore_legacy_observations,
    run_trend_intelligence,
)
from .memory import HindsightError, memory
from .observability import get_memory_activity, get_performance_summary
from .connectors.social import CSVValidationError
from .posts import add_post, clear_posts, import_posts, list_posts
from .search_service import SearchProviderError, search_service
from .search_tools import search_industry_trends, search_news
from .products import create_product, delete_product, get_product, list_products, set_active_product, update_product
from .recommendations import learn, link_post, update_status
from .trends import add_observation, get_trends

app = FastAPI(title="MarketMind", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def request_credentials(request: Request, call_next):
    header_map = {
        "X-AI-Base-Url": "AI_BASE_URL",
        "X-AI-Model": "AI_MODEL",
        "X-AI-Api-Key": "AI_API_KEY",
        "X-Hindsight-Url": "HINDSIGHT_API_URL",
        "X-Hindsight-Key": "HINDSIGHT_API_KEY",
        # Tavily/SerpApi/YouTube/SearchApi keys are server-managed: browsers
        # never send them (any DevTools user would see and burn the quota).
    }
    token = api_keys.set_request_keys({key: request.headers.get(header, "").strip() for header, key in header_map.items()})
    try:
        return await call_next(request)
    finally:
        api_keys.reset_request_keys(token)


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
    shares: int | None = None
    reach: int | None = None
    impressions: int | None = None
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


@app.get("/settings/api-keys")
def read_api_keys() -> dict[str, Any]:
    """Get masked status of all API credentials."""
    masked = api_keys.get_masked_credentials()
    statuses = get_provider_statuses()
    return {
        "credentials": masked,
        "providers": statuses,
    }


@app.put("/settings/api-keys")
def update_api_keys(payload: dict[str, str]) -> dict[str, Any]:
    """Server-managed provider keys live in env vars; per-user keys are per-request.

    Nothing here is persisted: a direct API call must not be able to overwrite
    the deployment's TAVILY/SERPAPI/YOUTUBE keys or plant a shared Hindsight key.
    """
    raise HTTPException(
        403,
        "API keys are managed by the server operator. Per-user keys (Hindsight, AI provider) are sent per request from Settings.",
    )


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


class TrendDiscoverRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    seed_topic: str = ""


class TrendIntelligenceRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    seed_topic: str = ""
    granularity: str = "weekly"
    range_days: int = 30
    include_research: bool = True
    include_youtube: bool = True
    include_web_research: bool = True
    include_topic_discovery: bool = True
    include_ai_insights: bool = True


class TrendTimeseriesRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    topic: str
    range_days: int = 30
    granularity: str = "weekly"


class TrendLegacyRestoreRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    seed_topic: str


@app.get("/trends/providers")
def trends_providers_route() -> dict[str, Any]:
    return {"providers": get_provider_statuses()}


@app.post("/trends/restore-legacy")
def restore_legacy_trend_history_route(
    request: TrendLegacyRestoreRequest,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, int]:
    user_id = _resolve_user_scope(request.business_id, request.product_id, x_user_id, authorization)
    copied = restore_legacy_observations(user_id, request.business_id, request.product_id, request.seed_topic)
    return {"observations_copied": copied}


@app.post("/trends/timeseries")
async def fetch_topic_timeseries(
    request: TrendTimeseriesRequest,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Lightweight 1-credit endpoint: fetch or return cached timeseries for a single topic."""
    from .trend_intelligence import get_single_topic_timeseries, serpapi_provider
    from .db import get_business

    user_id = _resolve_user_scope(request.business_id, request.product_id, x_user_id, authorization)
    
    profile = get_business(request.business_id)
    if not profile:
        raise HTTPException(404, "Business not found")
    
    context = {
        "target_market": profile.get("location", ""),
        "business_locality": profile.get("location", ""),
    }
    geo_ctx = serpapi_provider.resolve_geo_context(context)
    
    try:
        result = await get_single_topic_timeseries(
            user_id=user_id,
            business_id=request.business_id,
            product_id=request.product_id,
            topic=request.topic,
            range_days=request.range_days,
            granularity=request.granularity,
            geo=geo_ctx["geo"],
            geo_scope=geo_ctx["geography_scope"],
        )
        return result
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@app.post("/trends/discover")
async def trends_discover_route(
    request: TrendDiscoverRequest,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id = _resolve_user_scope(request.business_id, request.product_id, x_user_id, authorization)
    try:
        return await asyncio.to_thread(
            discover_topics,
            user_id,
            request.business_id,
            request.product_id,
            request.seed_topic,
        )
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/trends/intelligence")
async def trends_intelligence_route(
    request: TrendIntelligenceRequest,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id = _resolve_user_scope(request.business_id, request.product_id, x_user_id, authorization)
    try:
        return await run_trend_intelligence(
            user_id=user_id,
            business_id=request.business_id,
            product_id=request.product_id,
            seed_topic=request.seed_topic,
            granularity=request.granularity,
            range_days=request.range_days,
            include_research=request.include_research,
            include_topic_discovery=request.include_topic_discovery,
            include_youtube=request.include_youtube,
            include_web_research=request.include_web_research,
            include_ai_insights=request.include_ai_insights,
        )
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/trends/history")
def trends_history_route(
    business_id: int = 1,
    product_id: int | None = None,
    seed_topic: str | None = None,
    granularity: str = "weekly",
    limit: int = 100,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id = _resolve_user_scope(business_id, product_id, x_user_id, authorization)
    return {
        "items": list_historical_observations(
            user_id=user_id,
            business_id=business_id,
            product_id=product_id,
            seed_topic=seed_topic,
            granularity=granularity,
            limit=limit,
        )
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


def _parse_api_tokens() -> dict[str, str]:
    raw = os.getenv("MARKETMIND_API_TOKENS", "").strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return {str(k).strip(): str(v).strip() for k, v in parsed.items() if str(k).strip() and str(v).strip()}
        except Exception:
            return {}
    mapping: dict[str, str] = {}
    for item in raw.split(","):
        if ":" in item:
            tok, uid = item.split(":", 1)
            tok, uid = tok.strip(), uid.strip()
            if tok and uid:
                mapping[tok] = uid
    return mapping


def _resolve_user_scope(
    business_id: int,
    product_id: int | None,
    x_user_id: str | None = None,
    authorization: str | None = None,
) -> str:
    token_map = _parse_api_tokens()
    expected_token = os.getenv("MARKETMIND_API_TOKEN", "").strip()
    is_prod = os.getenv("MARKETMIND_ENV", "").strip().lower() == "production" or os.getenv("MARKETMIND_REQUIRE_AUTH", "").strip() == "1"

    supplied = ""
    if authorization and authorization.lower().startswith("bearer "):
        supplied = authorization[7:].strip()

    resolved_user: str | None = None
    if token_map:
        if not supplied or supplied not in token_map:
            raise HTTPException(401, "Unauthorized: valid Bearer token required")
        resolved_user = token_map[supplied]
    elif expected_token:
        if not supplied or supplied != expected_token:
            raise HTTPException(401, "Unauthorized: valid Bearer token required")
        resolved_user = os.getenv("MARKETMIND_AUTH_USER_ID", "authenticated").strip() or "authenticated"
    elif is_prod:
        raise HTTPException(401, "Unauthorized: authentication required in production")
    else:
        if os.getenv("MARKETMIND_ALLOW_DEV_USER_HEADER", "1").strip() == "0":
            resolved_user = "default"
        else:
            resolved_user = (x_user_id or "default").strip() or "default"

    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    if product_id is not None:
        from .scope import ensure_product

        if not ensure_product(business_id, product_id):
            raise HTTPException(403, "Product not found for business")
    return resolved_user


@app.post("/assistant")
async def assistant_route(
    request: AssistantRequest,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id = _resolve_user_scope(request.business_id, request.product_id, x_user_id, authorization)
    try:
        return await answer_async(
            request.business_id,
            request.product_id,
            request.message,
            request.history,
            user_id=user_id,
        )
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/assistant/stream")
async def assistant_stream_route(
    request: AssistantRequest,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> StreamingResponse:
    user_id = _resolve_user_scope(request.business_id, request.product_id, x_user_id, authorization)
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
                user_id=user_id,
            )
            await queue.put(
                f"data: {json.dumps({'type': 'done', 'request_id': result.get('request_id'), 'data': result})}\n\n"
            )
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


class SimulatorRunRequest(BaseModel):
    business_id: int = 1
    product_id: int | None = None
    product_name: str
    product_description: str
    product_category: str
    price: str
    key_features: list[str] | str
    target_audience: str
    target_market: str


@app.post("/simulator/run", status_code=201)
async def simulator_run_route(
    request: SimulatorRunRequest,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id = _resolve_user_scope(request.business_id, request.product_id, x_user_id, authorization)
    try:
        return await asyncio.to_thread(
            run_simulation,
            request.business_id,
            request.product_id,
            request.model_dump(),
            user_id=user_id,
        )
    except SimulationValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    except SimulationProviderError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get("/simulator/history")
def simulator_history_route(
    business_id: int = 1,
    product_id: int | None = None,
    limit: int = 20,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id = _resolve_user_scope(business_id, product_id, x_user_id, authorization)
    return {"items": list_simulations(user_id=user_id, business_id=business_id, product_id=product_id, limit=limit)}


@app.get("/simulator/{simulation_id}")
def simulator_detail_route(
    simulation_id: int,
    business_id: int = 1,
    product_id: int | None = None,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id = _resolve_user_scope(business_id, product_id, x_user_id, authorization)
    record = get_simulation(simulation_id, user_id=user_id, business_id=business_id, product_id=product_id)
    if not record:
        raise HTTPException(404, "Simulation not found")
    return record


@app.get("/assistant/performance")
def assistant_performance(
    business_id: int = 1,
    product_id: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    recent_limit: int = 15,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id = _resolve_user_scope(business_id, product_id, x_user_id, authorization)
    return get_performance_summary(
        user_id=user_id,
        business_id=business_id,
        product_id=product_id,
        start_date=start_date,
        end_date=end_date,
        recent_limit=recent_limit,
    )


@app.get("/memory/activity")
def memory_activity(
    business_id: int = 1,
    product_id: int | None = None,
    operation: str | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
    x_user_id: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    user_id = _resolve_user_scope(business_id, product_id, x_user_id, authorization)
    return get_memory_activity(
        user_id=user_id,
        business_id=business_id,
        product_id=product_id,
        operation=operation,
        status=status,
        limit=limit,
        offset=offset,
    )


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
    if request.product_id is not None:
        from .scope import ensure_product
        if not ensure_product(request.business_id, request.product_id):
            raise HTTPException(404, "Product not found")
    return analyze_posts(request.business_id, request.product_id, include_ai=request.include_ai)


@app.post("/posts", status_code=201)
def create_tracked_post(request: PostRequest) -> dict[str, Any]:
    if not get_business(request.business_id):
        raise HTTPException(404, "Business not found")
    try:
        created = add_post(request.business_id, request.model_dump())
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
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


@app.post("/connectors/youtube/connect")
async def youtube_connect(request: dict[str, Any]) -> dict[str, Any]:
    """Connect a YouTube channel and trigger initial sync."""
    from .connectors.youtube import fetch_channel_data, save_connection, fetch_recent_videos, upsert_videos_as_posts
    from .analyzer import analyze_posts
    from .scope import get_business, ensure_product
    
    business_id = request.get("business_id", 1)
    product_id = request.get("product_id")
    channel_url_or_handle = request.get("channel_url_or_handle", "")
    
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    
    if product_id:
        ensure_product(business_id, product_id)
    
    if not channel_url_or_handle:
        raise HTTPException(400, "channel_url_or_handle required")
    
    try:
        channel_data = await fetch_channel_data(channel_url_or_handle)
        save_connection(business_id, product_id, channel_data)
        videos = await fetch_recent_videos(channel_data["uploads_playlist_id"], max_results=50)
        upserted = upsert_videos_as_posts(business_id, product_id, videos)
        
        # Analyze and retain summary
        analysis = analyze_posts(business_id, product_id, include_ai=False)
        monthly = analysis.get("monthly_progress", [])
        summary_parts = [f"YouTube connected: {channel_data['channel_handle']}, {upserted} videos synced"]
        if monthly:
            latest = monthly[-1]
            summary_parts.append(f"Latest month {latest['month']}: {latest['total_views']} views, {latest['average_engagement']:.1f} avg engagement")
        
        memory.safe_retain_for_scope(business_id, product_id, ". ".join(summary_parts), context="youtube_sync")
        clear_assistant_cache()
        
        return {"success": True, "channel": channel_data, "videos_synced": upserted}
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@app.post("/connectors/youtube/sync")
async def youtube_sync(request: dict[str, Any]) -> dict[str, Any]:
    """Refresh YouTube metrics and trigger memory learning."""
    from .connectors.youtube import get_connection, fetch_recent_videos, upsert_videos_as_posts, save_connection, fetch_channel_data
    from .analyzer import analyze_posts
    from .scope import get_business, ensure_product
    
    business_id = request.get("business_id", 1)
    product_id = request.get("product_id")
    
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    
    if product_id:
        ensure_product(business_id, product_id)
    
    connection = get_connection(business_id, product_id)
    if not connection:
        raise HTTPException(404, "No YouTube channel connected")
    
    try:
        channel_data = await fetch_channel_data(connection["channel_id"])
        save_connection(business_id, product_id, channel_data)
        videos = await fetch_recent_videos(connection["uploads_playlist_id"], max_results=50)
        upserted = upsert_videos_as_posts(business_id, product_id, videos)
        
        # Analyze and retain summary with monthly progress
        analysis = analyze_posts(business_id, product_id, include_ai=False)
        monthly = analysis.get("monthly_progress", [])
        summary_parts = [f"YouTube synced: {upserted} videos updated"]
        if len(monthly) >= 2:
            latest = monthly[-1]
            prev = monthly[-2]
            views_change = latest.get("views_change_pct", 0)
            engagement_change = latest.get("engagement_change_pct", 0)
            summary_parts.append(f"Month {latest['month']}: {latest['total_views']} views ({views_change:+.1f}%), {latest['average_engagement']:.1f} engagement ({engagement_change:+.1f}%)")
        
        memory.safe_retain_for_scope(business_id, product_id, ". ".join(summary_parts), context="youtube_sync")
        clear_assistant_cache()
        
        return {"success": True, "videos_synced": upserted, "channel_stats": {"subscribers": channel_data["subscriber_count"], "total_views": channel_data["total_views"]}}
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


@app.get("/connectors/youtube/status")
def youtube_status(business_id: int = 1, product_id: int | None = None) -> dict[str, Any]:
    """Get YouTube connection status."""
    from .connectors.youtube import get_connection
    connection = get_connection(business_id, product_id)
    if not connection:
        return {"connected": False}
    return {"connected": True, "channel_handle": connection["channel_handle"], "subscriber_count": connection["subscriber_count"], "total_views": connection["total_views"], "last_synced_at": connection["last_synced_at"]}


@app.post("/business/{business_id}/products", status_code=201)
def create_business_product(business_id: int, product: ProductRequest) -> dict[str, Any]:
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    try:
        return create_product(business_id, product.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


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
    try:
        updated = update_product(business_id, product_id, product.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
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
        for table in ("posts", "competitors", "creators", "recommendations", "memories", "trend_observations", "products", "customer_simulations", "trend_intel_observations", "trend_intel_cache", "trend_intel_youtube_snapshots"):
            db.execute(f"DROP TABLE IF EXISTS {table}")
        db.execute("DELETE FROM businesses WHERE id != 1")
        db.execute("UPDATE businesses SET name = ?, category = ?, location = ?, audience = ?, products = ?, price_range = ?, goal = ?, brand_tone = ? WHERE id = 1", tuple(DEFAULT[field] for field in FIELDS))
    seed_demo()
    if not list_products(1):
        create_product(1, {"name": "Birthday Cakes", "description": "Custom cakes for local celebrations", "category": "Cakes", "target_audience": "Families and college students", "positioning": "Affordable, cheerful custom cakes", "marketing_goal": "Increase celebration cake orders", "target_geography": "Kukatpally, Hyderabad"})
        create_product(1, {"name": "Cookies", "description": "Everyday cookies and gifting boxes", "category": "Cookies", "target_audience": "Families, students, and gift buyers", "positioning": "Affordable local treats for sharing", "marketing_goal": "Increase repeat visits", "target_geography": "Kukatpally, Hyderabad"})
    clear_assistant_cache()
    return {"status": "reset"}


@app.put("/business/{business_id}")
def update_business(business_id: int, business: Business) -> dict[str, Any]:
    if not get_business(business_id):
        raise HTTPException(404, "Business not found")
    return save_business(business_id, business.model_dump())


# Serve frontend static files (production only)
import pathlib
frontend_dist = pathlib.Path(__file__).parent.parent / "frontend" / "dist"
if frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
