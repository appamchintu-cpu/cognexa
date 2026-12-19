from __future__ import annotations

import os

from .db import connect
from .memory import memory
from .products import ensure_table, create_product, list_products

POSTS = [
    ("reel", "cake decorating", 82, 18, "2026-11-14"),
    ("image", "product image", 18, 3, "2026-11-20"),
    ("reel", "student weekend offer", 74, 16, "2026-11-22"),
    ("image", "cookies", 21, 4, "2026-11-27"),
    ("reel", "birthday cake offer", 91, 22, "2026-11-29"),
    ("carousel", "family celebration", 54, 11, "2026-12-04"),
    ("image", "pastry product image", 16, 2, "2026-12-06"),
    ("reel", "student weekend offer", 88, 20, "2026-12-13"),
]


def seed_demo() -> None:
    # Isolated test databases stay empty unless a test explicitly adds data.
    db_env = os.getenv("COGNEXA_DB", "") or os.getenv("MARKETMIND_DB", "")
    if db_env.startswith("/tmp/") or "/pytest" in db_env:
        return
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS posts (id INTEGER PRIMARY KEY AUTOINCREMENT, business_id INTEGER NOT NULL, post_type TEXT NOT NULL, topic TEXT NOT NULL, likes INTEGER NOT NULL, comments INTEGER NOT NULL, engagement INTEGER NOT NULL, date TEXT NOT NULL)")
        if db.execute("SELECT 1 FROM posts WHERE business_id = 1 LIMIT 1").fetchone() is None:
            db.executemany("INSERT INTO posts(business_id, post_type, topic, likes, comments, engagement, date) VALUES (1, ?, ?, ?, ?, ?, ?)", [(kind, topic, likes, comments, likes + comments, date) for kind, topic, likes, comments, date in POSTS])
        db.execute("CREATE TABLE IF NOT EXISTS recommendations (id INTEGER PRIMARY KEY AUTOINCREMENT, business_id INTEGER NOT NULL, type TEXT NOT NULL, content TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'suggested', linked_post_id INTEGER, outcome_score REAL)")
        if db.execute("SELECT 1 FROM recommendations WHERE business_id = 1 LIMIT 1").fetchone() is None:
            db.executemany("INSERT INTO recommendations(business_id, type, content, status, outcome_score) VALUES (1, ?, ?, 'published', ?)", [("post", "Student offer reel on weekends", "2.1"), ("post", "Cake decorating reel", "1.7"), ("campaign", "Family celebration carousel", "1.0")])
        db.execute("CREATE TABLE IF NOT EXISTS competitors (id INTEGER PRIMARY KEY AUTOINCREMENT, business_id INTEGER NOT NULL, name TEXT NOT NULL, location TEXT NOT NULL, price_range TEXT NOT NULL, posting_frequency TEXT NOT NULL DEFAULT 'Not available', content_types TEXT NOT NULL DEFAULT 'Not available', topics TEXT NOT NULL DEFAULT 'Not available', engagement_trend TEXT NOT NULL DEFAULT 'Not available', source_url TEXT NOT NULL, source_note TEXT NOT NULL DEFAULT 'Public source; sample data', removed INTEGER NOT NULL DEFAULT 0)")
        if db.execute("SELECT 1 FROM competitors WHERE business_id = 1 LIMIT 1").fetchone() is None:
            competitors = [("Bakingo Kukatpally", "Kukatpally, Hyderabad", "affordable to mid-range", "3–4 posts/week", "reels, product photos", "cakes, celebrations, offers", "steady", "https://www.bakingo.com/"), ("Conçu Banjara Hills", "Hyderabad", "mid-range to premium", "2–3 posts/week", "reels, behind-the-scenes", "desserts, gifting, occasions", "steady", "https://www.concu.in/"), ("Karachi Bakery", "Hyderabad", "affordable to mid-range", "4–5 posts/week", "product photos, festival posts", "cookies, gifts, festivals", "seasonal", "https://www.karachibakery.com/")]
            db.executemany("INSERT INTO competitors(business_id, name, location, price_range, posting_frequency, content_types, topics, engagement_trend, source_url) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)", competitors)
    ensure_table()
    if not list_products(1):
        create_product(1, {"name": "Birthday Cakes", "description": "Custom cakes for local celebrations", "category": "Cakes", "target_audience": "Families and college students", "positioning": "Affordable, cheerful custom cakes", "marketing_goal": "Increase celebration cake orders", "target_geography": "Kukatpally, Hyderabad"})
        create_product(1, {"name": "Cookies", "description": "Everyday cookies and gifting boxes", "category": "Cookies", "target_audience": "Families, students, and gift buyers", "positioning": "Affordable local treats for sharing", "marketing_goal": "Increase repeat visits", "target_geography": "Kukatpally, Hyderabad"})
    memory.safe_retain("business-1", "Demo history seeded: eight posts, three competitors, two products, and three published recommendations with outcomes.")
