# MarketMind

MarketMind is a local-first product marketing intelligence workspace. It remembers a business, turns logged social results into computed insights, and uses those lessons in future post and campaign recommendations.

## Run in two commands

```bash
cd /home/chintu/projects/marketmind
make dev
```

Open http://localhost:5173. The backend runs at http://localhost:8000.

For a manual setup:

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
npm --prefix frontend install && make dev
```

The first run creates Sweet Corner:

- Bakery in Kukatpally, Hyderabad
- College students and families
- Cakes, pastries, and cookies
- Affordable pricing
- Friendly, cheerful, casual tone
- Eight sample posts, three public-source competitor records, five trends, four creator records, and published recommendation history

## Environment

Copy `.env.example` to `.env` if needed:

- `MOCK_LLM=true`: demo mode; default when no Anthropic key exists.
- `ANTHROPIC_API_KEY`: enables the real Anthropic integration when implemented for a feature.
- `HINDSIGHT_API_URL`: Hindsight Cloud API URL; default `https://api.hindsight.ai`.
- `HINDSIGHT_API_KEY`: Hindsight Cloud API key. Keep it server-side in `.env`; never put it in React.
- `HINDSIGHT_MODE`: Must be `cloud`.
- `HINDSIGHT_BANK_PREFIX`: Prefix for per-business and per-product Cloud memory banks; default `marketmind`.
- `MARKETMIND_DB`: SQLite path.
- `TAVILY_API_KEY`: Tavily API key for web search, news, and page extraction (`basic` depth, server-side only).

### Hindsight Cloud

1. Create an organization and memory bank/API key at https://ui.hindsight.ai.
2. Copy `.env.example` to `.env`.
3. Set `HINDSIGHT_API_URL=https://api.hindsight.ai`, `HINDSIGHT_MODE=cloud`, and `HINDSIGHT_API_KEY` in `.env`.
4. Restart the backend.

MarketMind maintains a server-side bank registry (`memory_banks` in SQLite) mapping `user_id -> business_id -> product_id -> bank_id` and routes all `retain`, `recall`, and `reflect` operations through Hindsight Cloud using `hindsight-client`. Arbitrary browser-supplied bank IDs are rejected, and there is no silent local Hindsight fallback.

To migrate legacy SQLite `memories` rows into Hindsight Cloud (idempotent):

```bash
.venv/bin/python -m backend.migrate_memories
```

## Current product scope

MarketMind supports a business profile, product-scoped post and campaign generation, CSV social-post import, local performance analysis, recommendations, competitor records, product trend observations, an assistant, and Hindsight Cloud contextual memory with SQLite fallback. Product ownership is enforced by the backend. Live research collection, authorized social integrations, persistent campaign tracking, authenticated users, and reports are not implemented; the UI does not claim those integrations are live.

See `architecture.md` for the implementation map and `tracker.md` for verified status and next priorities.

## Three-minute demo

1. Open the default Sweet Corner dashboard.
2. Open Intelligence and refresh competitors, trends, and creators. Every research record has a public source link and date.
3. Open Analytics and run Analyze performance. The seeded pattern shows reels, cake content, and offers outperforming product-only images.
4. Open Strategy and generate a post or campaign. Copy the result with the Copy button.
5. Paste `Visit our bakery. New cakes available.` into the mistake detector. It returns issues and a Hyderabad-specific improvement.
6. Open Assistant and ask `What should we post this weekend?`. The response cites computed history in the What I used panel.
7. Use the API or a future recommendation control to publish and link a result post, then call `/learn`. The next campaign includes the learned result lesson.
8. Use Settings to edit the business or Reset demo to restore the sample workspace.

## API highlights

- `GET /health`
- `GET /business/1`, `PUT /business/1`, `POST /business`
- `POST /generate-post`
- `POST /posts`, `GET /posts`, `POST /posts/import-csv`
- `POST /analyze`
- `POST /competitors/discover`, `POST /competitors/{id}/research`
- `POST /trends`
- `POST /creators/discover`, creator save and dismiss endpoints
- `POST /generate-campaign`
- `POST /check-post`
- `POST /assistant`
- `POST /recommendations/{id}/status`, `/link`, and `/learn`
- `POST /reset-demo`

## Integrations and limitations

Demo data is complete and works without network calls or accounts. Real Anthropic responses and live web search adapters are the next integration layer; the current deterministic generators remain the safe fallback.

CSV is the working social connector. YouTube OAuth and Instagram Graph API are documented stubs because they require account authorization, business accounts, app review, and platform-compliant access. Creator discovery uses public sample records and never stores private contact information.

SQLite local memory is durable but does not provide Hindsight's full semantic ranking. The FastAPI startup hook emits a deprecation warning under newer FastAPI versions; behavior is verified and can be migrated to lifespan without changing the API.

## Test

```bash
cd /home/chintu/projects/marketmind
.venv/bin/python -m pytest -q
npm --prefix frontend run build
```
