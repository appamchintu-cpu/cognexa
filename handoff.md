# MarketMind Handoff

Date: 2026-12-16
Project: `/home/chintu/projects/marketmind`

## Current implementation

MarketMind is a React/Vite frontend with a FastAPI backend and SQLite persistence.
The application currently uses demo business context `business_id=1`.

### Product context and isolation

Implemented product-scoped context across the application:

- Added `products` table and product CRUD/list/detail/activation routes.
- Product ownership is checked server-side with `ensure_product`.
- Added nullable `product_id` migration support for legacy tables.
- Added product scope to posts, generation, analytics, recommendations, campaigns, competitors, CSV imports, trends, assistant, and memory.
- Product-specific memory banks use:
  - `business-{business_id}-product-{product_id}`
- Business-wide memory uses:
  - `business-{business_id}`
- Frontend persists the selected product in `localStorage` under:
  - `marketmind-product-id`
- Product changes clear stale generated post state and reload scoped data.

Important files:

- `backend/scope.py`
- `backend/products.py`
- `backend/main.py`
- `backend/posts.py`
- `backend/analyzer.py`
- `backend/recommendations.py`
- `backend/campaigns.py`
- `backend/generator.py`
- `backend/assistant.py`
- `backend/competitors.py`
- `backend/trends.py`
- `backend/memory.py`
- `frontend/src/main.jsx`
- `frontend/src/styles.css`

## AI Assistant

The Assistant page is a ChatGPT-style interface in `frontend/src/main.jsx`.

Implemented behavior:

- Normal questions go to `POST /assistant`.
- Competitor-related prompts open the research workspace instead of normal chat.
- Competitor research uses the existing product-scoped `POST /competitors/discover` endpoint.
- The right-side research workspace supports open, close, reopen, loading, error, empty, and stored-result states.
- Competitor cards show available details and source links.
- No WebSockets, SSE, new task database, or fabricated competitor results were added.

## Real AI provider configuration

Added `backend/ai_config.py`.

The backend supports any OpenAI-compatible provider through:

- `GET /ai/config`
- `PUT /ai/config`

Settings UI:

- Open MarketMind → Settings.
- Configure provider name, base URL, model, and API key.
- API keys are stored server-side in SQLite.
- API responses mask the key as `••••••••`.
- Submitting the masked value keeps the existing key.

Default values:

- Provider: `OpenAI-compatible`
- Base URL: `https://api.openai.com/v1`
- Model: `gpt-4o-mini`

Examples:

- OpenAI: `https://api.openai.com/v1`
- Ollama: `http://localhost:11434/v1`
- 9Router: `http://localhost:20128/v1`

The configured provider is called at:

- `{base_url}/chat/completions`

The key is sent only from the backend using the `Authorization: Bearer ...` header.
The frontend never receives the raw API key.

## Provider response parsing

`backend/ai_config.py` accepts:

- Standard OpenAI JSON responses.
- Concatenated JSON objects.
- JSON Lines responses.
- SSE-style `data:` lines.
- Streamed `choices[].delta.content` chunks.
- Normal `choices[].message.content` responses.

This fixed the error:

`AI provider request failed: Extra data: line 1 column 2176`

## Assistant prompt rules

`backend/assistant.py` sends the model:

- Business profile.
- Selected product context.
- Computed post analysis.
- Relevant memory.
- Recent chat history.

The system prompt requires:

- Direct natural conversation.
- Natural greetings for messages such as `hi`.
- No meta responses such as `User said hi`, `No request specified`, or `Request details`.
- English-only responses.
- No unsupported claims of live research.
- Concise follow-up questions only when the request is genuinely ambiguous.

The current explicit rule is:

`Reply only in clear, natural English. Do not switch to Vietnamese or another language, even if the user does.`

If the model still returns a non-English or meta response, check that the backend process was restarted after code changes and that the configured provider is using the latest request.

## Verification

Latest backend test result:

`./.venv/bin/python -m pytest -q`

Result:

`32 passed, 2 warnings`

Warnings are existing FastAPI `on_event` deprecation warnings.

Frontend build command:

`npm run build`

Run it from:

`/home/chintu/projects/marketmind/frontend`

The build passed previously. Vite reports only a chunk-size warning.

Python syntax check:

`python -m py_compile backend/ai_config.py`

## How to run

From `/home/chintu/projects/marketmind`:

Backend:

`./.venv/bin/uvicorn backend.main:app --reload --port 8000`

Frontend:

`npm run dev`

Run the frontend command from `/home/chintu/projects/marketmind/frontend`.

## Tests added or updated

- `tests/test_product_isolation.py`
  - AI config masking.
  - AI config disable behavior.
  - Concatenated JSON/SSE response parsing.
- `tests/test_phase11.py`
  - Assistant behavior.
  - Direct-conversation prompt rules.
- `tests/test_phase1.py`
  - Health endpoint accepts `llm: demo` or `llm: configured`.

## Known limitations

- Authentication/user identity is not implemented; the app still uses demo `business_id=1`.
- Reports endpoint and report persistence are not implemented.
- Campaigns have product context but no independent persistent campaign table.
- Live competitor monitoring and authorized social integrations are not connected.
- Trends still have limited stored observation data and no complete live source integration.
- FastAPI startup uses deprecated `@app.on_event("startup")`.
- The frontend remains concentrated in `frontend/src/main.jsx`.
- API keys are stored in the local SQLite database; production deployment should use encrypted secret storage or environment-backed secrets.

## Next recommended work

1. Add authentication and replace hard-coded `business_id=1`.
2. Add a provider connection test endpoint/button so users can validate base URL, model, and key before chatting.
3. Add request timeout/error categorization for invalid keys, unavailable models, and rate limits.
4. Add an explicit AI provider status indicator in the Assistant page.
5. Add reports and persistent campaign/task models.
6. Replace deprecated FastAPI startup hooks with lifespan handling.

## Files changed for the latest AI work

- `backend/ai_config.py` — new provider configuration, storage, API calls, and response parser.
- `backend/assistant.py` — real model invocation and English-only direct-conversation prompt.
- `backend/main.py` — `/ai/config` endpoints and health status integration.
- `frontend/src/main.jsx` — AI connection settings form.
- `frontend/src/styles.css` — Assistant and research workspace styles.
- `tests/test_product_isolation.py` — AI configuration/parser tests.
- `tests/test_phase1.py` — health status test update.
- `tests/test_phase11.py` — assistant prompt regression test.
- `tracker.md` — progress updates.
