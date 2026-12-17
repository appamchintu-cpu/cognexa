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
