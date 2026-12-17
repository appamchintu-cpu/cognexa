# MarketMind

MarketMind is a local-first product marketing intelligence workspace. It combines business and product context, social-performance analytics, market research, AI recommendations, customer simulations, and scoped Hindsight Cloud memory in one React + FastAPI application.

## Features

- Business profile and isolated product workspaces.
- Product-scoped posts, analytics, recommendations, campaigns, competitors, trends, assistant context, CSV imports, and memory.
- Overview dashboard with engagement trends and best-performing formats.
- Trends intelligence using SerpApi for Google Trends observations, Tavily for web/news research, and YouTube Data API v3 for public video discovery.
- Customer Mind Simulator with persisted hypothetical customer perspectives and scoped simulation history.
- AI Assistant with deterministic SQL analytics fast paths, provider-backed research tools, response caching, and evidence-aware context.
- Hindsight Cloud retain, recall, and reflect operations with per-user, business, and product memory banks.
- Settings for product management, AI configuration, provider status, and business data.
- CSV social-post import with validation and optional metrics such as shares, reach, and impressions.

## Quick start

Requirements: Python 3.11+ and Node.js 18+.

```bash
cd /home/chintu/projects/marketmind
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm --prefix frontend install
make dev
```

Open:

- Frontend: http://localhost:5173
- Backend: http://localhost:8000
- API health: http://localhost:8000/health

`make dev` starts the FastAPI backend and Vite frontend together.

The first run creates the Sweet Corner demo workspace:

- Bakery in Kukatpally, Hyderabad.
- College students and families as the target audience.
- Cakes, pastries, and cookies.
- Eight sample social posts.
- Public-source competitor, trend, and creator records.
- Product-scoped recommendations and learning history.

## Environment

Copy the example file before configuring providers:

```bash
cp .env.example .env
```

Important variables:

- `MARKETMIND_DB`: SQLite database path.
- `HINDSIGHT_API_URL`: Hindsight Cloud URL, normally `https://api.hindsight.ai`.
- `HINDSIGHT_API_KEY`: server-side Hindsight Cloud key.
- `HINDSIGHT_MODE`: set to `cloud` when using Hindsight Cloud.
- `HINDSIGHT_BANK_PREFIX`: prefix for scoped memory banks; defaults to `marketmind`.
- `SERPAPI_API_KEY`: Google Trends search interest, related topics, and related queries.
- `TAVILY_API_KEY`: web research, competitor research, market research, and news.
- `YOUTUBE_API_KEY`: public YouTube channel and video information.
- `MOCK_LLM`: deterministic demo mode when no AI provider is configured.

Never expose provider keys in the frontend or commit `.env`.

### Hindsight Cloud setup

1. Create a Hindsight Cloud account and API key at https://ui.hindsight.ai.
2. Set `HINDSIGHT_API_URL`, `HINDSIGHT_API_KEY`, and `HINDSIGHT_MODE=cloud` in `.env`.
3. Restart the backend.
4. Check `GET /health` and confirm `memory_cloud.connected` is true.

Legacy SQLite memories can be migrated idempotently:

```bash
.venv/bin/python -m backend.migrate_memories
```

## Provider responsibilities

MarketMind uses one provider for each research responsibility:

- SerpApi: Google Trends time series, related topics, related queries, and geographic interest.
- Tavily: web pages, news, competitor research, market research, and extraction.
- YouTube Data API v3: public channel/video information and public video statistics.
- Hindsight Cloud: consolidated business learning and scoped semantic memory.
- SearchApi: optional Google Trends fallback only when explicitly configured; it is not the default Trends provider.

Missing credentials, quotas, and provider failures are reported as unavailable or partial results. The application does not replace missing provider data with fabricated observations.

## Data isolation

Backend ownership checks enforce user, business, and product scope. Hindsight banks follow the same scope:

```text
user_id -> business_id -> product_id -> bank_id
```

Product listing is read-only. Products are created only through an explicit user submission. Product names must be non-blank and unique within a business; SQLite constraints and transactional checks protect against invalid or concurrent duplicate writes.

## API highlights

- `GET /health`
- `GET /business/{business_id}`
- `GET /business/{business_id}/products`
- `POST /business/{business_id}/products`
- `PUT /business/{business_id}/products/{product_id}`
- `POST /business/{business_id}/products/{product_id}/activate`
- `POST /generate-post`
- `GET /posts`
- `POST /posts/import-csv`
- `POST /analyze`
- `POST /trends/intelligence`
- `GET /trends/history`
- `POST /competitors/discover`
- `POST /simulator/run`
- `GET /simulator/history`
- `GET /assistant/performance`
- `GET /memory/activity`
- `POST /assistant`
- `POST /recommendations/{id}/learn`
- `POST /reset-demo`

## Demo flow

1. Open Overview and select a product.
2. Open Analytics and import CSV data or analyze the seeded posts.
3. Open Trends to inspect provider-backed market signals.
4. Open Customer Mind Simulator and run a hypothetical simulation.
5. Open Strategy to generate product-aware content.
6. Open Assistant and ask a business or product-scoped question.
7. Open Memory to review Hindsight activity and remembered insights.
8. Use Settings to manage products, providers, and the demo workspace.

## Development

Run the backend tests and frontend production build:

```bash
cd /home/chintu/projects/marketmind
PYTHONPATH=. .venv/bin/pytest -q
npm --prefix frontend run build
```

The test suite covers health, products, isolation, analytics, trends, provider behavior, simulator history, assistant routing, caching, Hindsight integration, and observability.

## Architecture and status

- `architecture.md` documents the runtime architecture, data model, isolation boundaries, provider routing, and memory design.
- `tracker.md` records verified implementation status, completed phases, known limitations, and next priorities.

## Current limitations

- User authentication is represented by the existing scoped request mechanism; a complete production identity provider is not included.
- YouTube public data does not provide private owner analytics. Private watch time and owner-only metrics require YouTube OAuth and the YouTube Analytics API.
- CSV import is the working social connector. Instagram and YouTube owner analytics require their respective authorization flows.
- Campaign reporting and some long-term learning automation remain under development.
- FastAPI startup hooks currently emit a deprecation warning and can be migrated to lifespan handlers without changing the API.
