# MarketMind Architecture

## Current state

MarketMind is a local-first React/Vite + FastAPI + SQLite application. The React client calls FastAPI directly over HTTP. The backend owns business logic, structured records, deterministic demo data, and the memory gateway.

## Runtime flow

    React/Vite :5173
        │ fetch JSON
        ▼
    FastAPI/Uvicorn :8000
        │
        ├── business/profile routes
        ├── posts + CSV connector
        ├── competitor, trend, creator services
        ├── analyzer, generator, campaigns, checker
        ├── assistant and recommendations
        └── memory gateway (Hindsight Cloud via hindsight-client)
              └── server-side bank registry in SQLite (memory_banks)

    SQLite: backend/marketmind.db (structured operational data + bank registry)

## Frontend

- `frontend/src/main.jsx` contains the application shell, navigation, page views, API helper, and most page components.
- `frontend/src/styles.css` contains the shared visual system.
- Vite builds production assets into `frontend/dist/`.
- The current client uses business ID (`1`) and a persisted active product selection. Product changes activate the product server-side, clear stale post/analysis state, and reload product-scoped data.

Existing views:

- Overview
- Intelligence (competitors, trends, creators tabs)
- Analytics
- Strategy
- Assistant
- Memory
- Settings

## Backend modules

- `backend/main.py`: FastAPI app, request models, CORS, and HTTP routes.
- `backend/search_service.py`: `SearchProvider` interface and `TavilySearchService` (`tavily-python` SDK, `TAVILY_API_KEY` env loading, `basic` default search depth, max 5 results, TTL caching, timeout/rate-limit/credit-exhaustion/auth error handling, sanitized logging, and `GET /search/health`, `POST /search/test`, `POST /search/extract` endpoints).
- `backend/search_tools.py`: Tavily callable agent tools (`search_competitors`, `search_market_research`, `search_industry_trends`, `search_news`) with active business/product context enrichment and structured results (`title`, `url`, `content`, `score`, `published_date`).
- `backend/db.py`: business profile storage and SQLite connection helpers.
- `backend/posts.py`: post storage and listing.
- `backend/connectors/social.py`: CSV parsing and normalization; YouTube and Instagram are documented placeholders.
- `backend/analyzer.py`: deterministic engagement analysis and performance memory retention.
- `backend/competitors.py`, `trends.py`, `creators.py`: current intelligence services; demo/sample data is used.
- `backend/generator.py`, `campaigns.py`, `checker.py`: deterministic strategy helpers.
- `backend/assistant.py`: profile + computed analysis + memory recall response.
- `backend/recommendations.py`: recommendation status, post linking, and learning lesson creation.
- `backend/demo_seed.py`: first-run Sweet Corner demo records.
- `backend/memory.py`: Hindsight Cloud gateway (`hindsight-client`), server-side `memory_banks` registry, ownership validation, and error classification (no local fallback).
- `backend/migrate_memories.py`: idempotent migration script from legacy SQLite `memories` rows to Hindsight Cloud banks.

## Current database

Current tables and compatibility behavior:

- `businesses`: business profiles.
- `products`: products owned by a business; activation validates ownership.
- `posts`, `recommendations`, `competitors`: nullable `product_id` columns preserve legacy business-wide rows; new product-scoped writes validate ownership.
- `trend_observations`: product, topic, value, observation date, source, URL, geography, collection timestamp, and verification status. Records are created through `POST /trends/observations` and read through the product-scoped trends operation.
- `memories`: SQLite fallback rows keyed by business or business-product bank.

Legacy rows without `product_id` are preserved and returned only for business-wide requests. They are not silently assigned to a product. Product-specific requests cannot retrieve them.

## Memory and learning

Structured SQLite records remain the source of truth for metrics, businesses, products, posts, competitors, and outcomes. Hindsight Cloud (`https://api.hindsight.ai`) is the sole AI memory layer for `retain`, `recall`, and `reflect` via `hindsight-client`.

The server-side `memory_banks` table maps `user_id -> business_id -> product_id -> bank_id` (for example `marketmind-u-default-b-1` and `marketmind-u-default-b-1-p-3`). Ownership is validated before every operation; arbitrary browser-supplied bank IDs are rejected, and there is no silent fallback to local Hindsight or local SQLite memory.

The learning path is:

    product post metrics → analyze → product recommendation → link product post → /learn → product memory lesson (Hindsight Cloud)

## Product isolation status

Product isolation is implemented for products, posts, post generation, analytics, recommendations, campaigns, competitors, trends, assistant context, CSV imports, and local/Hindsight memory bank selection. Ownership is checked in backend helpers; frontend selection alone is insufficient.

Campaign records and reports do not have independent persistent tables yet. Campaign generation is product-scoped through analysis, recommendations, and memory. Reports remain unimplemented.

## Research and integrations

Current research records are deterministic demo/sample records with public source fields. There is no live web-search collection pipeline or approved-competitor monitoring workflow. CSV import is the only working social connector. OAuth/API integrations are placeholders and must report disconnected until authorization succeeds.

## Planned evolution

1. Add product management and product-scoped database constraints/routes.
2. Create a shared frontend shell with business/product selection and consistent navigation.
3. Replace the current Intelligence trends tab with evidence-backed trend observations and snapshots.
4. Add competitor approval, profiles, and historical observations.
5. Extend social metrics without inventing unavailable fields.
6. Centralize context assembly for assistant, strategy, recommendations, and campaigns.
7. Add campaign outcomes, learning records, reports, and product-isolation tests.

No microservices, Docker requirement, Next.js migration, or infrastructure migration is planned.

## AI Observability & Memory Activity (Phase 1)

### Database Tables (`backend/observability.py`)
- `ai_execution_logs`: Stores per-request assistant execution traces (`request_id`, `user_id`, `business_id`, `product_id`, `intent`, `started_at`, `completed_at`, `total_ms`, `intent_ms`, `sql_ms`, `hindsight_recall_ms`, `hindsight_reflect_ms`, `search_ms`, `llm_ms`, `response_gen_ms`, `llm_provider`, `llm_model`, `llm_call_count`, `tool_calls_json`, `sql_categories_json`, `hindsight_recall_status`, `hindsight_reflect_status`, `tavily_status`, `cache_hit`, `status`, `error_category`). Indexed by `(user_id, business_id, product_id, started_at)`.
- `memory_activity_logs`: Stores Hindsight Cloud operation metadata (`id`, `request_id`, `user_id`, `business_id`, `product_id`, `bank_id`, `operation`, `status`, `duration_ms`, `memories_retrieved_count`, `created_at`, `error_category`). Indexed by `(user_id, business_id, product_id, created_at)`.

### API Endpoints (`backend/main.py`)
- `GET /assistant/performance`: Aggregated AI metrics (`total_requests`, `successful_requests`, `failed_requests`, `avg_duration_ms`, `median_duration_ms`, `p95_duration_ms`, `avg_llm_calls`, `hindsight_operations`, `tavily_operations`, `cache_hit_rate`, `recent_requests`) with `business_id`, `product_id`, `start_date`, `end_date` filters.
- `GET /memory/activity`: Paginated Hindsight operation log (`items`, `total`, `limit`, `offset`, `has_more`) with `business_id`, `product_id`, `operation`, `status` filters and human-readable labels (`Memory saved`, `Memory retrieved`, `Reflection performed`, `Failed operation`).
- `POST /assistant` & `POST /assistant/stream`: Both generate a `request_id` propagated via `contextvars` so nested Hindsight operations correlate with the parent assistant request. SSE emits `request_id` on `progress` and `done` events.

### Security & Failure Isolation
- Logging never persists API keys, `Authorization` headers, full conversation histories, or full memory contents.
- Both `/assistant/performance` and `/memory/activity` enforce business/product ownership (`_resolve_user_scope`), `X-User-Id` isolation, and optional `MARKETMIND_API_TOKEN` Bearer auth.
- Logging failures are caught and logged as warnings; they never fail assistant responses or memory operations.

## AI Routing, Fast-Paths & Thread Safety (Phase 2 & Phase 2.1)

### Routing, Fast-Paths & Caching (`backend/assistant.py`, `backend/observability.py`)
- `classify_intent` uses multi-signal scored routing (`social_analytics`, `competitors`, `trends`, `memory`, `general`).
- `_extract_date_range` and `_filter_posts_by_date` support date-windowed SQL analytics (`last month`, `this month`, `last 7 days`, month-over-month comparisons).
- `_deterministic_analytics_answer` answers numerical analytics directly from SQL with 0 LLM calls and 0 Hindsight calls.
- Scoped response and SQL caches are keyed by `(user_id, business_id, product_id, date_label, ...)` and invalidated on post mutations and `/reset-demo`. `cache_lookup_ms` is recorded in `ai_execution_logs`.

### Tool-Calling Parser (`backend/ai_config.py`)
- `_parse_chat_completion` handles standard JSON, SSE `data:` streams with delta tool-call merging, and concatenated multi-JSON payloads (`raw_decode`) without crashing on `JSONDecodeError: Extra data`.

### Hindsight Thread Safety & Auth Hardening (Phase 2.1)
- `backend/memory.py`: Async callers offload blocking `memory.*` calls via `asyncio.to_thread`, while `Memory._call_sdk` serializes all `hindsight_client.Hindsight` SDK calls onto the single-threaded `_executor` (`max_workers=1`) so the SDK's internal loop/session never crosses threads. Shared state (`_provisioned_banks`, `_health_cache`) is guarded by `_state_lock`, and `resolve_bank` uses `INSERT OR IGNORE` for concurrent bank provisioning.
- `backend/main.py`: `_resolve_user_scope` is enforced on `POST /assistant`, `POST /assistant/stream`, `GET /assistant/performance`, and `GET /memory/activity`. Supports `MARKETMIND_API_TOKENS` (token-bound `user_id`, ignoring `X-User-Id`), `MARKETMIND_API_TOKEN` (shared Bearer token), and fail-closed `401` in `MARKETMIND_ENV=production` when no token is configured.

## Customer Mind Simulator (Phase 3.0 MVP)

### Backend (`backend/simulator.py`, `backend/main.py`)
- `customer_simulations` SQLite table stores scoped simulations (`user_id`, `business_id`, `product_id`, product input fields, `perspectives_json`, `consolidated_json`, `llm_provider`, `llm_model`, `hindsight_status`, `created_at`) without storing API keys.
- `POST /simulator/run`, `GET /simulator/history`, and `GET /simulator/{simulation_id}` enforce `_resolve_user_scope` authentication and business/product ownership.
- Uses the existing OpenAI-compatible AI gateway (`backend/ai_config.py::chat`) in a single structured JSON call to generate 5–8 distinct hypothetical customer perspectives and a consolidated analysis, validated before persistence.
- Retains only a consolidated business learning summary once per simulation in Hindsight Cloud (`memory.retain_for_scope`, non-fatal on failure); never calls Hindsight per perspective.

### Frontend (`frontend/src/main.jsx`)
- Added **Customer Mind Simulator** (`CustomerSimulator` component) in the primary navigation with product input form pre-filled from active business/product context, simulation progress status, hypothetical disclaimer banner, consolidated analysis, customer perspective cards, and scoped simulation history.

## In-Depth Trend Intelligence (Trends Overview Extension)

### Backend (`backend/trend_intelligence.py`, `backend/main.py`)
- Provider-based architecture (`SerpApiGoogleTrendsProvider`, `GoogleTrendsProvider`, `YouTubeProvider`, `TavilyTrendProvider`, `SearchApiProvider`) with `GET /trends/providers`, `POST /trends/discover`, `POST /trends/intelligence`, and `GET /trends/history`.
- SerpApi is the primary Google Trends provider using `https://serpapi.com/search` with `engine=google_trends` and `TIMESERIES`, `RELATED_QUERIES`, `RELATED_TOPICS`, and `GEO_MAP_0` operations. API credentials are server-only via `SERPAPI_API_KEY`.
- SerpApi requests use up to five comparison topics, date ranges up to `today 5-y`, English settings, and context-derived geo codes. India/local Hyderabad context is labelled `India-level (IN)` unless the provider returns finer geographic data.
- Official Google Trends API alpha remains explicitly unavailable without alpha access; SearchApi remains optional and is no longer the default time-series provider.
- Enforces `_resolve_user_scope` business/product/user isolation on discovery, intelligence, and history routes.
- Stores original weekly observations without overwriting in `trend_intel_observations`; monthly charts aggregate those stored weekly records by calendar month. Provider-specific scoped cache remains in `trend_intel_cache`, with YouTube snapshots in `trend_intel_youtube_snapshots`.
- Runs enabled providers concurrently via `asyncio.gather` / `asyncio.to_thread`, handles partial provider failures, generates one consolidated evidence-cited AI analysis, and selectively retains consolidated learnings in Hindsight (`retain_for_scope`, non-fatal).

### Frontend (`frontend/src/main.jsx`)
- Restructured `Trends` into exactly three sections: full-width Search Interest Graph, equal-width Trending Topics and Trending Keywords panels, and responsive Trending YouTube Videos.
- Uses actual SerpApi/YouTube response data, weekly/monthly controls, four date filters, strict 0–100 index scaling, actual geography labels, provider-unavailable states, and no fabricated chart or video data.
- Added `TrendProvidersCard` in Settings to display live provider availability without exposing secrets.




