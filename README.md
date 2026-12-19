# Cognexa

Cognexa is a local-first marketing intelligence workspace for small businesses. It combines business and product context, social-performance analytics, market research, AI recommendations, customer simulations, and scoped Hindsight Cloud memory in one React + FastAPI application.

**Formerly known as MarketMind** — rebranded December 2026 with Midnight Sapphire theme.

---

**🌐 Web Version:** Try Cognexa instantly online, no setup needed:  
**https://sparkling-forgiveness-production-4c49d8d7.up.railway.app/**

---

## Features

- Business profile and isolated product workspaces.
- Product-scoped posts, analytics, recommendations, campaigns, competitors, trends, assistant context, CSV imports, and memory.
- Overview dashboard with engagement trends and best-performing formats.
- **Trends intelligence** using SerpApi for Google Trends observations (time series, related topics/queries, regional interest), Tavily for web/news research, and YouTube Data API v3 for trending video discovery with intelligent caching and stale-cache fallback.
- Customer Mind Simulator with persisted hypothetical customer perspectives and scoped simulation history.
- AI Assistant with deterministic SQL analytics fast paths, provider-backed research tools, response caching, and evidence-aware context.
- Hindsight Cloud retain, recall, and reflect operations with per-user, business, and product memory banks.
- Settings for product management, AI configuration, provider status monitoring, and business data.
- CSV social-post import with validation and optional metrics such as shares, reach, and impressions.
- **Midnight Sapphire UI theme**: Deep navy primary (`#14284B`), muted blue secondary (`#4A6FA5`), brass/gold accent (`#D4A24C`), light blue background (`#E1F5FE`).

## Quick start

**Two installation methods:**

### Option 1: Docker (Recommended - Zero setup)

Requirements: Docker Desktop installed.

```bash
git clone https://github.com/appamchintu-cpu/cognexa.git
cd cognexa
cp .env.example .env
# Edit .env and add your API keys (optional for demo)
docker-compose up
```

Open http://localhost:5173 in your browser.

**Stop:** Press `Ctrl+C`, then run `docker-compose down`

### Option 2: Local Installation

Requirements: Python 3.11+ and Node.js 18+.

```bash
git clone https://github.com/appamchintu-cpu/cognexa.git
cd cognexa
./install.sh    # Checks dependencies and installs packages
# Edit .env and add your API keys (optional for demo)
./start.sh      # Starts both backend and frontend
```

**Stop:** Press `Ctrl+C`

---

**After starting:**

- Frontend: http://localhost:5173
- Backend: http://localhost:8000
- API health: http://localhost:8000/health
- API docs: http://localhost:8000/docs

The first run creates the demo workspace:

- **lalitha designers**: Women's Boutique & Tailoring in vijayapuri colony kothapet.
- Target customers: Women, brides, and families looking for custom festive and daily-wear blouses.
- Products: **Birthday Cakes** and **Embroidery Designs**.
- Sample social posts and analytics data.
- Public-source competitor, trend, and creator records.
- Product-scoped recommendations and learning history.

## Environment

Copy the example file before configuring providers:

```bash
cp .env.example .env
```

Important variables:

- `COGNEXA_DB`: SQLite database path (default: `backend/cognexa.db`; Railway uses `/app/data/cognexa.db` on the persistent volume).
- `AI_PROVIDER`, `AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY`: primary server-side LLM configuration.
- `AI_PROVIDER_2`, `AI_BASE_URL_2`, `AI_MODEL_2`, `AI_API_KEY_2` through `_5`: optional ordered LLM fallback configurations. Failed or rate-limited providers rotate to the next available configuration.
- `HINDSIGHT_API_URL`: Hindsight Cloud URL, normally `https://api.hindsight.ai`.
- `HINDSIGHT_API_KEY`: not a server variable. Hindsight is strictly browser BYOK; users save this key in Settings and it stays in their browser.
- `HINDSIGHT_MODE`: browser memory uses `cloud` when a browser key is configured.
- `HINDSIGHT_BANK_PREFIX`: prefix for scoped memory banks; defaults to `cognexa`.
- `SERPAPI_API_KEY`, `SERPAPI_API_KEY_2` (or `SERPAPI_API_KEYS`): Google Trends search interest, related topics, related queries, and regional interest fallback pool.
- `SEARCHAPI_API_KEY`, `SEARCHAPI_API_KEY_2` (or `SEARCHAPI_API_KEYS`): SearchApi fallback pool for trends.
- `TAVILY_API_KEY`, `TAVILY_API_KEY_2`, `TAVILY_API_KEY_3` (or `TAVILY_API_KEYS`): web research, competitor research, market research, and news fallback pool.
- `YOUTUBE_API_KEY`, `YOUTUBE_API_KEY_2` (or `YOUTUBE_API_KEYS`): public YouTube channel and video information fallback pool.
- `MOCK_LLM`: deterministic demo mode when no AI provider is configured.

Never expose provider keys in the frontend or commit `.env`. Server-side provider pools use either numbered variables (`*_API_KEY`, `*_API_KEY_2` through `*_API_KEY_5`) or a comma-separated `*_API_KEYS` variable. The browser Hindsight key is the only Hindsight credential supported by Cognexa.

### Hindsight Cloud setup

Hindsight is strictly browser BYOK (bring your own key). It is not configured with a server-side `HINDSIGHT_API_KEY`.

1. Create a Hindsight Cloud account and API key at [Hindsight Cloud](https://ui.hindsight.ai).
2. Open Cognexa Settings → API Connections.
3. Enter the Hindsight API key and save it. The key is stored in `localStorage` in this browser and sent only for this browser's memory requests.
4. Check `GET /health`; the server may report Hindsight as unconfigured when no browser request is providing a key.

Legacy SQLite memories can be migrated idempotently:

```bash
.venv/bin/python -m backend.migrate_memories
```

## Provider responsibilities

Cognexa uses one provider for each research responsibility:

- **SerpApi**: Google Trends time series, related topics, related queries, geographic interest, and search interest graphs.
- **Tavily**: web pages, news, competitor research, market research, and content extraction.
- **YouTube Data API v3**: public channel/video information, trending videos, and public video statistics with 12-hour cache TTL and stale-cache fallback on 429 rate limits.
- **Hindsight Cloud**: consolidated business learning and scoped semantic memory.
- **SearchApi**: optional Google Trends fallback only when explicitly configured; it is not the default Trends provider.

Missing credentials, quotas, and provider failures are reported via error banners and partial results. The application does not replace missing provider data with fabricated observations.

### Trends Intelligence enhancements

- **Search Interest Graph**: 30/90-day time series with weekly/monthly granularity.
- **20 Trending Topics**: Related topics with breakdown bars showing relative interest.
- **20 Trending Keywords**: Related search queries from SerpApi.
- **10 Trending YouTube Videos**: Most-viewed videos sorted by view count with 12-hour caching.
- **Stale-cache fallback**: Returns last cached data on provider 429/timeout instead of empty results.
- **Provider error banner**: Red banner displays specific API errors (e.g., `youtube: HTTP 429`) only when no cached data is available.

## Data isolation

Backend ownership checks enforce user, business, and product scope. Hindsight banks follow the same scope:

```text
user_id -> business_id -> product_id -> bank_id
```

Product listing is read-only. Products are created only through an explicit user submission. Product names must be non-blank and unique within a business; SQLite constraints and transactional checks protect against invalid or concurrent duplicate writes.

## API Access

Cognexa provides a documented REST API for all major features. Users and developers can access and integrate these APIs directly:

- **Swagger/OpenAPI docs:** [http://localhost:8000/docs](http://localhost:8000/docs) (after running locally)
- **Online API base URL:** [https://sparkling-forgiveness-production-4c49d8d7.up.railway.app](https://sparkling-forgiveness-production-4c49d8d7.up.railway.app)
- **API health:** `/health`
- **Business/Product endpoints, Trends, Simulator, Assistant, Memory, and more available (see docs link above)**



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
- `POST /trends/intelligence` — Trends intelligence with SerpApi, Tavily, and YouTube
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

1. Open Overview and select a product (Birthday Cakes or Embroidery Designs).
2. Open Analytics and import CSV data or analyze the seeded posts.
3. Open **Trends** to inspect provider-backed market signals: search interest graph, 20 trending topics, 20 trending keywords, and 10 trending YouTube videos.
4. Open Customer Mind Simulator and run a hypothetical simulation.
5. Open Strategy to generate product-aware content.
6. Open Assistant and ask a business or product-scoped question.
7. Open Memory to review Hindsight activity and remembered insights.
8. Use Settings to manage products, providers, API key configuration, and the demo workspace.

## Development

Run the backend tests and frontend production build:

```bash
cd /home/chintu/projects/cognexa
PYTHONPATH=. .venv/bin/pytest -q
npm --prefix frontend run build
```

The test suite covers health, products, isolation, analytics, trends, provider behavior, simulator history, assistant routing, caching, Hindsight integration, and observability.

## Architecture and status

- `architecture.md` documents the runtime architecture, data model, isolation boundaries, provider routing, and memory design.
- `tracker.md` records verified implementation status, completed phases, known limitations, and next priorities.
- `FRONTEND_DOCUMENTATION.md` covers React component structure, state management, and UI patterns.

## UI Theme

**Midnight Sapphire** color palette applied December 2026:

- **Primary**: `#14284B` (deep navy)
- **Primary hover**: `#0E1D38` (darker navy)
- **Secondary**: `#4A6FA5` (muted blue)
- **Accent**: `#D4A24C` (brass/gold for highlights and focus rings)
- **Background**: `#E1F5FE` (light blue)
- **Surface**: `#FFFFFF` (white cards/sidebar)
- **Text**: `#111A2B` (dark navy text)
- **Muted**: `#5D6B82` (secondary text)
- **Border**: `#DAE0EA` (soft gray borders)

All charts, buttons, navigation, icons, and focus rings updated to match the new palette.

## Current limitations

- User authentication is represented by the existing scoped request mechanism; a complete production identity provider is not included.
- YouTube public data does not provide private owner analytics. Private watch time and owner-only metrics require YouTube OAuth and the YouTube Analytics API.
- CSV import is the working social connector. Instagram and YouTube owner analytics require their respective authorization flows.
- Campaign reporting and some long-term learning automation remain under development.
- FastAPI startup hooks currently emit a deprecation warning and can be migrated to lifespan handlers without changing the API.

## Project history

- **December 2026**: Rebranded from MarketMind to Cognexa with Midnight Sapphire UI theme.
- **Phase 10 & 11**: Trends Intelligence overhaul with Search Interest Graph, 20 trending topics, 20 trending keywords, 10 trending YouTube videos, stale-cache fallback, and provider error banner.
- **Phase 1-9**: Core features including business/product workspaces, analytics, AI assistant, memory integration, customer simulator, and Settings page.

## GitHub

Repository: https://github.com/appamchintu-cpu/cognexa

## Built with Hindsight

Cognexa uses [Hindsight](https://github.com/vectorize-io/hindsight) for agent memory, enabling the AI Assistant to retain business context, learn from past campaigns, and build on previous interactions instead of treating every question as new.

**What Hindsight provides:**
- **Retain**: Store business insights, campaign results, and product decisions in scoped memory banks
- **Recall**: Retrieve relevant context when generating recommendations or answering questions
- **Reflect**: Build on accumulated learning over time for increasingly relevant suggestions

Each business and product maintains isolated memory banks (`cognexa_business_{id}_product_{id}`), ensuring recommendations are grounded in your specific context rather than generic advice.

**Learn more about agent memory:**
- [Hindsight Documentation](https://hindsight.vectorize.io/)
- [What is Agent Memory?](https://vectorize.io/what-is-agent-memory)
- [Hindsight GitHub Repository](https://github.com/vectorize-io/hindsight)

## Team

Six students from CSE diploma, Hyderabad:

- **Mylarapu Geethika**: Dashboard & UI/UX
- **Kalvacharla Varshini**: Feature interfaces (Trends, Brand Analytics, Competitor, Simulator)
- **Shiva Balaji**: Backend (FastAPI, Database, API endpoints, Authentication)
- **Meghraj Anish**: GitHub host and backend assistance
- **Dandu Akshay Kumar**: Testing & connector integration
- **Mekala Harshith**: Research & social media management
