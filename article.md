# Product Memory Banks: Why I Stopped Using Single Agent Memory

I built a marketing intelligence agent that helps businesses track social posts, analyze engagement, and generate strategy. Early on, I added [Hindsight](https://github.com/vectorize-io/hindsight) for agent memory—it worked, but I hit a problem I didn't see coming.

A bakery using the system sells birthday cakes and cookies. Those are different products with different audiences, different campaigns, and different performance patterns. When the agent recalled "what worked last time," it mixed lessons from both products into one answer. The system remembered that "colorful photos performed well," but that insight came from birthday cake posts. Cookie posts needed close-ups of texture. One memory bank for the whole business wasn't enough.

I needed product-scoped memory banks. Each product gets its own isolated context in Hindsight Cloud, and the backend enforces ownership so the frontend can't accidentally query the wrong bank. This post walks through how I built it, the thread safety trap I hit with the Hindsight SDK in FastAPI, and the fast-path pattern that skips memory recall entirely for deterministic questions.

## The Problem With Business-Wide Memory

The original design had one Hindsight bank per business:

```
user_id -> business_id -> bank_id
```

When the assistant received a question like "What content format worked best?", it would:
1. Recall memories from the business bank
2. Query SQLite for post metrics
3. Merge both into an LLM-generated answer

But a business selling multiple products now had two problems:

**Problem 1: Mixed Context**  
Memories from product A leaked into answers about product B. The agent would suggest a strategy that worked for cakes when asked about cookies.

**Problem 2: No Ownership Validation**  
The frontend sent a `bank_id` directly in the request. If someone guessed another business's bank ID, the backend would query it. There was no server-side check that the bank actually belonged to the current user and business.

I considered a few approaches:
- **Tag-based filtering**: Store everything in one bank, tag each memory with `product_id`, and filter recalls. This felt fragile—Hindsight's recall doesn't guarantee tags are respected as hard filters, and one bad query could still leak context.
- **Separate Hindsight instances per product**: Overkill and expensive.
- **Product-scoped banks with server-side registry**: Each product gets its own bank, and the backend maintains a SQLite registry mapping `(user_id, business_id, product_id) -> bank_id`. Ownership is validated before every operation.

I went with the third option. It maps cleanly to how the data is already scoped, and the registry makes bank resolution deterministic.

## Server-Side Bank Registry

The backend maintains a `memory_banks` table:

```sql
CREATE TABLE memory_banks (
    id INTEGER PRIMARY KEY,
    user_id TEXT NOT NULL,
    business_id INTEGER NOT NULL,
    product_id INTEGER,
    bank_id TEXT NOT NULL UNIQUE,
    mission TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_verified_at TEXT
)
```

When the assistant needs memory for "Business 1, Product 3", it calls `resolve_bank(business_id=1, product_id=3)`. The method:

1. Validates ownership (does Product 3 belong to Business 1?)
2. Looks up or creates a bank registry row
3. Provisions the bank on [Hindsight Cloud](https://hindsight.vectorize.io/) if it doesn't exist yet
4. Returns the validated `bank_id`

Here's the core logic:

```python
def resolve_bank(self, business_id: int, product_id: int | None, user_id: str = "default"):
    business, product = self._validate_ownership(business_id, product_id)
    self._ensure_registry()
    
    with sqlite3.connect(_db_path(), timeout=10) as db:
        db.row_factory = sqlite3.Row
        row = db.execute(
            "SELECT * FROM memory_banks WHERE user_id = ? AND business_id = ? AND product_id = ?",
            (user_id, business_id, product_id),
        ).fetchone()
        
        if row:
            record = dict(row)
        else:
            bank_id = self._canonical_bank_id(user_id, business_id, product_id)
            # e.g., "marketmind-u-default-b-1-p-3"
            mission = f"Remember marketing profile, campaign outcomes, and performance lessons for {business['name']} / {product['name']}."
            now = datetime.now(timezone.utc).isoformat()
            db.execute(
                "INSERT OR IGNORE INTO memory_banks(user_id, business_id, product_id, bank_id, mission, created_at, last_verified_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (user_id, business_id, product_id, bank_id, mission, now, None),
            )
            row = db.execute("SELECT * FROM memory_banks WHERE bank_id = ?", (bank_id,)).fetchone()
            record = dict(row)
    
    self._ensure_cloud_bank(record["bank_id"], record["mission"], business, product)
    return record
```

The `INSERT OR IGNORE` handles concurrent requests—if two requests try to provision the same bank simultaneously, one wins, the other's insert is ignored, and both read back the same row. No race condition, no duplicate banks.

The frontend never sees or sends `bank_id` anymore. It sends `business_id` and `product_id`, and the backend resolves the correct bank. If someone tries to query a product they don't own, `_validate_ownership` raises a 403 before the Hindsight call happens.

## Thread Safety With the Hindsight SDK

FastAPI runs on an async event loop. The [Hindsight Python client](https://github.com/vectorize-io/hindsight) is a blocking SDK with its own internal `aiohttp` session. When I first wrapped `client.recall()` in `asyncio.to_thread()`, I hit intermittent crashes:

```
RuntimeError: Event loop is closed
RuntimeError: Timeout context manager should be used inside a task
```

The problem: `asyncio.to_thread()` runs the callable on a thread pool, but each invocation could land on a different worker thread. The SDK's internal session and event loop weren't thread-safe across those boundaries.

The fix: a single-threaded executor dedicated to Hindsight SDK calls.

```python
class Memory:
    def __init__(self):
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="hindsight-cloud")
        self._client = None
    
    def _call_sdk(self, fn):
        def invoke():
            client = self._get_client()
            return fn(client)
        
        # Always run on the same dedicated thread
        return self._executor.submit(invoke).result(timeout=20.0)
```

Now every `client.retain()`, `client.recall()`, and `client.reflect()` call happens on the same thread. The SDK's session stays on its original thread, and the async FastAPI handlers offload the blocking call without crossing thread boundaries.

This pattern applies to any blocking SDK with internal async state. If you're wrapping a library that uses `aiohttp`, `httpx`, or any event loop under the hood, a single-threaded executor is safer than a general thread pool.

## Fast-Path Analytics: When Memory Isn't Needed

Once memory was scoped correctly, I noticed another issue: simple questions like "How many posts do I have?" were triggering memory recall and an LLM call. That's slow and expensive for a question SQLite can answer instantly.

I added a deterministic fast-path. Before calling the LLM or Hindsight, the assistant checks if the question matches a pattern it can answer directly from SQL:

```python
def _deterministic_analytics_answer(message: str, analysis: dict, scope_label: str):
    text = message.lower()
    # Avoid fast-path for strategic questions
    if any(kw in text for kw in ("why", "strategy", "suggest", "recommend", "lesson")):
        return None
    
    if not analysis.get("post_count"):
        if "how many posts" in text or "post count" in text:
            return f"No posts are logged for {scope_label} yet."
    
    if "average engagement" in text or "avg engagement" in text:
        return f"{scope_label} averaged {analysis['average_engagement']} engagements across {analysis['post_count']} posts."
    
    if "best post type" in text or "best format" in text:
        best = analysis.get("best_post_type")
        return f"{best['name']} posts performed best for {scope_label}, averaging {best['average_engagement']} engagements."
    
    # ... more patterns
    return None  # Fall through to LLM + memory
```

If the fast-path returns an answer, the request completes in under 20ms with zero LLM calls and zero Hindsight calls. If it returns `None`, the assistant falls through to the full memory recall + LLM pipeline.

This pattern logs as `cache_hit: true` in the observability layer, even though it's not a cache—it's a deterministic computation. The term "cache" here just means "answered without calling external APIs."

The fast-path applies only to product-scoped questions. If the user asks "Why did cookie posts outperform cake posts?", that's a comparison across products, and it needs the full LLM context. The fast-path recognizes "compare" and "why" keywords and bails out.

## What This Looks Like in Practice

A bakery creates two products: **Birthday Cakes** and **Cookies**. Each gets its own memory bank:

- `marketmind-u-default-b-1-p-1` (Birthday Cakes)
- `marketmind-u-default-b-1-p-2` (Cookies)

The owner switches to the Birthday Cakes product and asks the assistant: "What content format worked best?" The backend:

1. Resolves `business_id=1, product_id=1` to bank `marketmind-u-default-b-1-p-1`
2. Queries SQLite for posts where `product_id=1`
3. Checks the fast-path: "best format" matches a pattern
4. Returns immediately: "Photo posts performed best, averaging 847 engagements."

No LLM call. No Hindsight recall. Just SQL.

Now the owner switches to Cookies and asks: "What lessons did we learn from previous campaigns?" The backend:

1. Resolves `business_id=1, product_id=2` to bank `marketmind-u-default-b-1-p-2`
2. Sees "lessons" and "previous campaigns" keywords—not a fast-path question
3. Calls `memory.recall_for_scope(business_id=1, product_id=2, query="campaign lessons")`
4. Gets back memories: "Close-up texture photos of cookies drove 34% higher engagement than wide shots."
5. Merges with SQL analytics and sends to the LLM for a natural-language answer

The key difference: the Cookies memory bank doesn't see Birthday Cake lessons. The isolation is complete.

## Lessons Learned

**1. Product isolation needs to go all the way down**  
UI state isn't enough. The backend must validate ownership and scope every query—database, memory, analytics, everything. If one layer leaks, the isolation breaks.

**2. Thread safety matters when wrapping blocking SDKs**  
If the library uses `aiohttp` or any async internals, don't assume it's safe to call from arbitrary threads. A single-threaded executor is a simple, reliable fix.

**3. Not every question needs agent memory**  
Deterministic questions like "How many posts?" are faster and cheaper answered directly from the database. Memory is for learned insights, not arithmetic.

**4. Server-side validation prevents unauthorized access**  
Never trust `bank_id` or `product_id` from the client. Always resolve and validate on the server. The registry pattern makes this straightforward.

**5. INSERT OR IGNORE handles concurrency elegantly**  
When two requests try to provision the same bank, the database handles it. No explicit locking, no retry logic—just idempotent SQL.

## What's Next

The product-scoped memory design scales to other contexts—teams, campaigns, locations—anywhere you need isolated agent memory within a larger account. The registry pattern is the key: map high-level identifiers to Hindsight banks server-side, validate ownership, and never trust client-supplied bank IDs.

For [agent memory](https://vectorize.io/what-is-agent-memory) systems that serve multiple products or tenants, scoped banks aren't optional—they're a correctness requirement. Mixing context across isolation boundaries makes the agent less useful, not more.

The code is in production now. Each product remembers its own lessons, the assistant answers simple questions instantly, and the thread safety issues are gone. If you're building a multi-tenant agent or anything with product/team/project isolation, start with the registry pattern. It's simpler than it sounds, and it prevents an entire class of bugs before they happen.

---

**Resources**:
- [Hindsight GitHub](https://github.com/vectorize-io/hindsight) — Open-source agent memory
- [Hindsight Docs](https://hindsight.vectorize.io/) — API reference and guides
- [What is Agent Memory?](https://vectorize.io/what-is-agent-memory) — Concepts and use cases
