# MarketMind Tracker

Current phase: Phase 1 — Product Context Integration

## Completed

- COMPLETED — Existing React/Vite frontend inspected.
- COMPLETED — Existing FastAPI backend and feature modules inspected.
- COMPLETED — Existing SQLite schema and row counts verified.
- COMPLETED — Migrated AI memory layer to Hindsight Cloud (`https://api.hindsight.ai`, `hindsight-client` SDK), added server-side `memory_banks` registry, ownership validation, `/memory/health`, `/memory/banks`, `/memory/recall`, `/memory/reflect` endpoints, assistant `reflect` integration, removed local Hindsight fallback, and ran idempotent migration (`backend/migrate_memories.py`: 9 legacy business/product memories migrated).
- COMPLETED — Demo seed and CSV connector identified.
- COMPLETED — Baseline backend tests verified: 19 passed.
- COMPLETED — Baseline frontend build verified.
- COMPLETED — `architecture.md` updated with actual current architecture and gaps.

## Existing feature status

| Feature | Status | Required action |
|---|---|---|
| Business profile | COMPLETED | Preserve; connect to products |
| Multiple products | NOT STARTED | Add product schema, CRUD, isolation |
| Product switching | NOT STARTED | Add active product context and backend enforcement |
| Competitor intelligence | IN PROGRESS | Preserve useful records; add approval, research evidence, snapshots |
| Trend intelligence | IN PROGRESS | Replace sample-only view with sourced observations and snapshots |
| Social analytics | IN PROGRESS | Preserve CSV; add truthful metric coverage and history |
| Content strategy | IN PROGRESS | Add product, evidence, trend, and outcome context |
| AI assistant | COMPLETED | Product-scoped ChatGPT-style chat and competitor research workspace |
| Recommendations | IN PROGRESS | Add evidence, priority, lifecycle, and product scope |
| Campaign planning | IN PROGRESS | Add persistent campaigns, tasks, outcomes |
| Historical learning | IN PROGRESS | Keep SQLite source of truth; connect product lessons to Hindsight |
| Reports | NOT STARTED | Add report data endpoints and reusable views |
| Integrations | IN PROGRESS | Keep CSV working; show OAuth/API placeholders as disconnected |

## In progress

- COMPLETED — Phase 1 product-management backend foundation and product-scoped frontend context are implemented and verified.
- COMPLETED — Assistant workspace now provides ordinary product-scoped chat plus an explicit competitor-research side panel using `/competitors/discover`.
- COMPLETED — Competitor workspace shows stored discovered records, details, public source links, loading/error/empty states, and close/reopen behavior.
- COMPLETED — Added server-side OpenAI-compatible AI configuration with provider, base URL, model, masked API-key responses, and Settings UI.
- COMPLETED — Assistant calls the configured model with product-scoped business, analysis, and memory context; deterministic fallback remains available when unconfigured.
- COMPLETED — Replaced SearchApi.io with Tavily (`tavily-python`, `TAVILY_API_KEY`), added `SearchProvider` interface and `TavilySearchService` (`search_web`, `search_news`, `extract_page`) in `backend/search_service.py` with `basic` default depth, max 5 results, TTL caching, secret redaction, and error/credit-exhaustion handling (`GET /search/health`, `POST /search/test`, `POST /search/extract`).
- COMPLETED — Exposed Tavily agent tools (`search_competitors`, `search_market_research`, `search_industry_trends`, `search_news`) in `backend/search_tools.py` and `backend/assistant.py` with active business/product context, structured results (`title`, `url`, `content`, `score`, `published_date`), and Research Workspace source rendering in `frontend/src/main.jsx`.

## Phase 1 progress

- COMPLETED — Added `products` table and product create/list/detail/activation routes with business ownership checks.
- COMPLETED — Added nullable `product_id` migration behavior for posts, recommendations, and competitors; legacy rows remain unassigned.
- COMPLETED — Added product-scoped posts, generation, analytics, recommendations, campaigns, competitors, CSV import, assistant, and memory-bank context.
- COMPLETED — Added `trend_observations` with historical product observations, sources, geography, collection time, and verification status.
- COMPLETED — React selector persists the active product in localStorage, activates it server-side, falls back after deletion, clears stale state, and reloads scoped data.
- COMPLETED — Added product isolation tests for posts, analytics, recommendations, campaigns, competitors, trends, memory, cross-business access, invalid product reads, CSV imports, and reset/migration behavior.
- PARTIAL — Campaigns are generated with product context but have no independent persistent campaign table.
- NOT STARTED — Reports endpoint and report persistence.
- NOT STARTED — Authenticated user identity; current app uses the existing business ID 1 demo context.

## Blocked

- BLOCKED — Live competitor monitoring, live web research, and authorized social integrations require external provider credentials/API access and must not be presented as connected before authorization.
- BLOCKED — Reference screenshot is not available as a local attachment in the repository; implementation can follow the written visual specification until the image is supplied or accessible.

## Pending phases

- NOT STARTED — Phase 1: UI foundation, product management, Trends redesign.
- NOT STARTED — Phase 2: sourced market and competitor intelligence.
- NOT STARTED — Phase 3: social analytics expansion.
- NOT STARTED — Phase 4: central AI orchestration and evidence.
- NOT STARTED — Phase 5: strategy, campaigns, outcome learning.
- NOT STARTED — Phase 6: reports, responsive QA, isolation tests, stabilization.

## Known bugs and technical debt

- `backend/main.py` uses deprecated FastAPI `on_event` startup hooks.
- Frontend is concentrated in a single `main.jsx` file.
- Frontend contains an empty campaign placeholder and at least one no-op navigation action.
- Current trends and creators are deterministic sample records, not live research.
- Current database tables are business-scoped only.
- Hindsight Cloud calls require careful client lifecycle handling; SQLite fallback remains necessary.
- Test suite emits FastAPI deprecation warnings.

## Phase 1 — AI Observability & Performance Profiling (Completed)

- Added `backend/observability.py` with `ai_execution_logs` and `memory_activity_logs` SQLite tables and `contextvars` request tracing.
- Instrumented `backend/assistant.py` (`POST /assistant` and `POST /assistant/stream`) and `backend/memory.py` (`retain_for_scope`, `recall_for_scope`, `reflect_for_scope`).
- Added protected `GET /assistant/performance` and `GET /memory/activity` endpoints in `backend/main.py` with business/product/user isolation and optional `MARKETMIND_API_TOKEN` Bearer auth.
- Added `AI Activity` section in Settings and `Memory Activity` view in Memory (`frontend/src/main.jsx`, `frontend/src/demoFallback.js`).

### Performance Baseline (Measured on temp copy of `backend/marketmind.db` with live 9Router + Hindsight Cloud)
1. `"How many posts do I have?"` → intent `social_analytics`, `4.55 ms`, `0` LLM calls, SQL `business_profile/product_scope/social_analytics`, Hindsight skipped, Tavily skipped, cache miss, `success`.
2. `"What was my average engagement last month?"` → intent `memory` (misrouted from `social_analytics` due to `"last month"` keyword), `29,644.12 ms`, `1` LLM call, Hindsight `recall` + `reflect` both `success`, Tavily skipped, cache miss, `success`.
3. `"What content performed best?"` → intent `social_analytics` (missed fast-path), `29,379.28 ms`, `1` LLM call, SQL `social_analytics`, Hindsight skipped, Tavily skipped, cache hit, `success`.
4. `"What have we learned from previous campaigns?"` → intent `general` (missed `memory` keywords), `1,870.37 ms`, `1` LLM call, Hindsight skipped, Tavily skipped, cache miss, `success`.
5. `"Analyse my competitor's latest content strategy."` → failed (`ValueError` in `ai_config.py:146` `JSONDecodeError: Extra data` on tool-calling response from upstream provider).

### Verification
- `.venv/bin/pytest -q`: **57 passed** (including 6 new tests in `tests/test_phase1_observability.py`).
- `npm --prefix frontend run build`: **passed** (Vite production build succeeded in 755ms).
- Known issues:
  - FastAPI `on_event` deprecation warning remains.
  - `ai_config.py` `chat_with_tools` failed with `JSONDecodeError: Extra data` on upstream provider response for competitor tool-calling query.
  - Intent routing & fast-path coverage gaps identified in baseline (to be addressed in Phase 2).

## Phase 2 — AI Routing, Latency & Tool-Calling Optimization (Completed)

- Upgraded `classify_intent` in `backend/assistant.py` to multi-signal scored routing.
- Restored deterministic SQL analytics fast-paths (`_deterministic_analytics_answer`, `_extract_date_range`, `_filter_posts_by_date`) with 0 LLM/Hindsight calls for pure numerical queries.
- Added user/business/product/date-range/query-scoped response caching, cache invalidation on post mutations and `/reset-demo`, and `cache_lookup_ms` logging in `backend/observability.py`.
- Replaced naive JSON parsing in `backend/ai_config.py` with `_parse_chat_completion` (single JSON, SSE frames, concatenated JSON via `raw_decode`).
- Added regression suite `tests/test_phase2_optimization.py` (7 tests).

## Phase 2.1 — Technical Verification (Completed)

- **Hindsight thread safety**: Verified `asyncio.to_thread` + single-threaded `Memory._executor` (`max_workers=1`) keeps all `Hindsight` SDK calls on one dedicated thread. Added `threading.Lock` (`_state_lock`) around `_provisioned_banks` and `_health_cache`, and `INSERT OR IGNORE` in `resolve_bank` to prevent concurrent `UNIQUE constraint failed` races.
- **Auth & data isolation**: Fixed `POST /assistant` and `POST /assistant/stream` to enforce `_resolve_user_scope` (previously bypassed). Added `MARKETMIND_API_TOKENS` token-bound identity (ignoring `X-User-Id`), fail-closed `401` in `MARKETMIND_ENV=production` when unconfigured, and `403` product-ownership checks across all assistant/observability routes.
- **Verification**:
  - `.venv/bin/pytest -q`: **67 passed, 0 failed** (including `tests/test_phase2_1_verification.py`).
  - `npm --prefix frontend run build`: **passed**.

## Phase 3.0 — Customer Mind Simulator (MVP) (Completed)

- Added `backend/simulator.py` with input validation, structured AI output validation (5–8 distinct hypothetical customer perspectives + consolidated analysis), SQLite `customer_simulations` persistence, and single-call consolidated Hindsight retention (`retain_for_scope`, non-fatal on failure).
- Added protected `POST /simulator/run`, `GET /simulator/history`, and `GET /simulator/{simulation_id}` endpoints in `backend/main.py` enforcing `_resolve_user_scope` and business/product ownership.
- Added **Customer Mind Simulator** view in `frontend/src/main.jsx` and empty-history fallback in `frontend/src/demoFallback.js`.
- Added `tests/test_phase3_0_simulator.py` (4 tests covering creation, validation, auth/ownership/history isolation, AI provider errors, and Hindsight failure handling).

## In-Depth Trend Intelligence for Trends Overview (Completed)

- Added `backend/trend_intelligence.py` with `SerpApiGoogleTrendsProvider` as the primary Google Trends provider. It supports `TIMESERIES`, `RELATED_QUERIES`, `RELATED_TOPICS`, and `GEO_MAP_0` through `https://serpapi.com/search` using server-only `SERPAPI_API_KEY`.
- Added context-aware geo/date handling, up to five topic comparison, SerpApi normalization, India-level geographic labelling, weekly storage, calendar-month aggregation, scoped provider caching, and 401/403/429/5xx/timeout handling.
- Kept SearchApi as an optional provider, but removed it as the default Trends time-series source. Tavily and YouTube remain unchanged.
- Updated `/trends/providers`, `/trends/discover`, `/trends/intelligence`, and `/trends/history` integration while preserving existing authentication and isolation.
- Updated `frontend/src/demoFallback.js` with the SerpApi provider entry.
- Replaced the Trends Overview UI with exactly three sections: Search Interest Graph, Trending Topics + Trending Keywords, and Trending YouTube Videos. Added weekly/monthly views, four date filters, strict 0–100 chart scaling, actual provider empty states, topic/query interactions, and responsive video cards.
- Expanded `tests/test_trend_intelligence.py` for provider ordering/status and SerpApi partial-failure behavior; dedicated mocked SerpApi normalization tests are included in the test suite changes.





