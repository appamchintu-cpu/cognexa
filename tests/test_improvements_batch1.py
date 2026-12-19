from fastapi.testclient import TestClient

from backend.analyzer import analyze_posts
from backend.assistant import answer, classify_intent, clear_assistant_cache
from backend.main import app
from backend.posts import clear_posts, import_posts


def test_intent_classification():
    assert classify_intent("hi") == "general"
    assert classify_intent("what is my best post?") == "social_analytics"
    assert classify_intent("Hey check my past stats and tell me about it.") == "social_analytics"
    assert classify_intent("who are my local competitors?") == "competitors"
    assert classify_intent("show latest blouse trends") == "trends"
    assert classify_intent("what do you remember from past campaigns?") == "memory"
    assert classify_intent(
        "Yeah do it for me.",
        history=[
            {"role": "user", "content": "Find my competitors and compare their prices."},
            {"role": "assistant", "content": "I found several competitors."},
        ],
    ) == "competitors"


def test_tool_markup_is_sanitized():
    from backend.ai_config import sanitize_tool_markup

    leaked = '<|tool_call|>{"name":"google_search","arguments":{}}<|tool_call|>'
    assert sanitize_tool_markup(leaked) == ""
    assert sanitize_tool_markup("Before <tool_call>google_search()</tool_call> after") == "Before  after"
    assert sanitize_tool_markup("call:google_search:{\"q\":\"cakes\"}") == ""


def test_deterministic_fast_path_zero_llm_calls(monkeypatch):
    clear_assistant_cache()
    import backend.assistant as assistant

    called = {"count": 0}

    def fail_if_called(*args, **kwargs):
        called["count"] += 1
        return {"content": "should not run"}

    monkeypatch.setattr(assistant, "ai_chat_with_tools", fail_if_called)
    res = answer(1, None, "how many posts do I have?", [])
    assert called["count"] == 0
    assert res["intent"] == "social_analytics"
    assert "timings" in res
    assert res["timings"]["llm_ms"] == 0.0


def test_assistant_stream_sse_events(monkeypatch):
    clear_assistant_cache()
    import backend.assistant as assistant

    monkeypatch.setattr(assistant, "ai_chat", lambda msgs: "Streamed reply.")
    client = TestClient(app)
    with client.stream(
        "POST",
        "/assistant/stream",
        json={"business_id": 1, "message": "hello", "history": []},
    ) as resp:
        assert resp.status_code == 200
        body = "".join(resp.iter_text())
    assert '"type": "progress"' in body
    assert '"type": "done"' in body
    assert "Streamed reply." in body


def test_social_analytics_optional_metrics_and_insights(tmp_path, monkeypatch):
    import backend.db as db_mod

    test_db = tmp_path / "test_social.db"
    monkeypatch.setenv("MARKETMIND_DB", str(test_db))
    db_mod.ensure_default()

    csv_basic = "post_type,topic,likes,comments,date\nreel,Silk Sarees,120,18,2026-12-01\ncarousel,Bridal,80,10,2026-12-02\n"
    import_posts(1, csv_basic, None)
    basic = analyze_posts(1, None, include_ai=False)
    assert basic["metrics_availability"]["likes"] is True
    assert basic["metrics_availability"]["comments"] is True
    assert basic["metrics_availability"]["shares"] is False
    assert basic["metrics_availability"]["reach"] is False
    assert basic["metrics_availability"]["impressions"] is False
    assert basic["metrics_availability"]["engagement_rate"] is False
    assert len(basic["insights"]) >= 2
    assert basic["insights"][0]["chart_data"]

    clear_posts(1, None)
    csv_full = (
        "post_type,topic,likes,comments,shares,reach,impressions,date\n"
        "reel,Silk Sarees,120,18,14,1500,2200,2026-12-01\n"
    )
    import_posts(1, csv_full, None)
    full = analyze_posts(1, None, include_ai=False)
    assert full["metrics_availability"]["shares"] is True
    assert full["metrics_availability"]["reach"] is True
    assert full["metrics_availability"]["impressions"] is True
    assert full["metrics_availability"]["engagement_rate"] is True
    assert full["time_series"][0]["engagement_rate"] == 10.13
