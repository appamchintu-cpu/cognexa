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

## Verification

- Backend targeted product/context tests: `./.venv/bin/python -m pytest tests/test_product_isolation.py tests/test_phase6.py -q` → 6 passed.
- Backend regression suite: `./.venv/bin/python -m pytest -q` → 25 passed after the competitor insert fix.
- Frontend: `npm --prefix frontend run build` → passed.
- Known warning: FastAPI `on_event` deprecation remains.

## Next priority

Add products with backend-enforced ownership and product-scoped context before redesigning feature pages. Then build the shared sidebar/product selector and Trends page against real backend response shapes.
