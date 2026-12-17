from __future__ import annotations

import json
import shutil
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from backend import ai_config, assistant, db, main, memory


def _setup_temp_db(monkeypatch, tmp_path: Path) -> Path:
    test_db = tmp_path / "phase2.db"
    monkeypatch.setenv("MARKETMIND_DB", str(test_db))
    with TestClient(main.app) as client:
        client.post("/reset-demo")
    assistant.clear_assistant_cache()
    return test_db


def test_intent_classification_examples() -> None:
    assert assistant.classify_intent("What is my average engagement last month?") == "social_analytics"
    assert assistant.classify_intent("What content performed best?") == "social_analytics"
    assert assistant.classify_intent("How many posts do I have?") == "social_analytics"
    assert assistant.classify_intent("What have we learned from previous campaigns?") == "memory"
    assert assistant.classify_intent("What worked in our previous campaigns?") == "memory"
    assert assistant.classify_intent("Compare my current performance with last month.") == "social_analytics"
    assert assistant.classify_intent("Analyse my competitor's latest strategy.") == "competitors"
    assert assistant.classify_intent("What are the latest marketing trends?") == "trends"
    assert assistant.classify_intent("Hello!") == "general"


def test_deterministic_analytics_fast_path_and_no_llm_or_hindsight(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)

    llm_calls = []
    hindsight_calls = []

    def fail_urlopen(*args, **kwargs):
        llm_calls.append(args)
        raise AssertionError("LLM HTTP call should not be made for deterministic SQL analytics")

    def fail_recall(*args, **kwargs):
        hindsight_calls.append(("recall", args))
        raise AssertionError("Hindsight recall should not be called for simple numerical analytics")

    def fail_reflect(*args, **kwargs):
        hindsight_calls.append(("reflect", args))
        raise AssertionError("Hindsight reflect should not be called for simple numerical analytics")

    monkeypatch.setattr("urllib.request.urlopen", fail_urlopen)
    monkeypatch.setattr(memory.memory, "recall_for_scope", fail_recall)
    monkeypatch.setattr(memory.memory, "reflect_for_scope", fail_reflect)

    client = TestClient(main.app)
    for question in (
        "How many posts do I have?",
        "What is my average engagement?",
        "What content performed best?",
        "What is my best format?",
        "What is my best topic?",
        "What is my best post?",
        "How many likes and comments do I have?",
        "How many shares do I have?",
    ):
        res = client.post("/assistant", json={"message": question, "business_id": 1})
        assert res.status_code == 200
        body = res.json()
        assert body["intent"] == "social_analytics"
        assert body["answer"]
        assert body["timings"]["llm_ms"] == 0.0
        assert body["timings"]["hindsight_ms"] == 0.0

    assert not llm_calls
    assert not hindsight_calls


def test_date_range_filtering_and_last_month_comparison(monkeypatch, tmp_path: Path) -> None:
    test_db = _setup_temp_db(monkeypatch, tmp_path)

    today = date.today()
    first_this = today.replace(day=1)
    last_prev = first_this - timedelta(days=1)
    prev_mid = last_prev.replace(day=min(15, last_prev.day)).isoformat()
    curr_day = today.isoformat()

    with sqlite3.connect(test_db) as conn:
        main.list_posts(1, 1)
        conn.execute("DELETE FROM posts WHERE business_id = 1")
        conn.execute(
            "INSERT INTO posts (business_id, product_id, date, post_type, topic, likes, comments, shares, engagement) VALUES (1, 1, ?, 'Reel', 'Custom Cakes', 100, 20, NULL, 120)",
            (prev_mid,),
        )
        conn.execute(
            "INSERT INTO posts (business_id, product_id, date, post_type, topic, likes, comments, shares, engagement) VALUES (1, 1, ?, 'Carousel', 'Cupcakes', 200, 40, NULL, 240)",
            (curr_day,),
        )

    client = TestClient(main.app)
    r_prev = client.post("/assistant", json={"message": "What is my average engagement last month?", "business_id": 1, "product_id": 1})
    assert r_prev.status_code == 200
    assert "120" in r_prev.json()["answer"]

    r_cmp = client.post("/assistant", json={"message": "Compare my current performance with last month.", "business_id": 1, "product_id": 1})
    assert r_cmp.status_code == 200
    ans = r_cmp.json()["answer"]
    assert "240" in ans and "120" in ans and "up by 120" in ans


def test_historical_questions_use_memory_retrieval(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)

    recalls = []
    reflects = []

    def fake_recall(business_id, product_id, query, **kwargs):
        recalls.append((business_id, product_id, query))
        return {"results": [{"text": "Reels performed well for weekend cake promos."}]}

    def fake_reflect(business_id, product_id, query, **kwargs):
        reflects.append((business_id, product_id, query))
        return {"text": "Weekend Reel campaigns drove the strongest repeat orders."}

    monkeypatch.setattr(memory.memory, "recall_for_scope", fake_recall)
    monkeypatch.setattr(memory.memory, "reflect_for_scope", fake_reflect)
    monkeypatch.setattr(assistant, "ai_chat", lambda messages, temperature=0.3: "Lesson: Weekend Reels drove repeat cake orders.")

    client = TestClient(main.app)
    res = client.post("/assistant", json={"message": "What have we learned from previous campaigns?", "business_id": 1, "product_id": 1})
    assert res.status_code == 200
    assert len(recalls) == 1
    assert len(reflects) == 1
    assert recalls[0][:2] == (1, 1)


def test_cache_correctness_invalidation_and_scope_isolation(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    monkeypatch.setattr(memory.memory, "retain", lambda *a, **kw: None)
    monkeypatch.setattr(memory.memory, "retain_for_scope", lambda *a, **kw: None)
    client = TestClient(main.app)

    # User Alice queries product 1
    r1 = client.post(
        "/assistant",
        headers={"X-User-Id": "alice"},
        json={"message": "How many posts do I have?", "business_id": 1, "product_id": 1},
    )
    assert r1.status_code == 200
    ans_p1 = r1.json()["answer"]

    # User Bob queries product 1 -> must NOT hit Alice's response cache
    r_bob = client.post(
        "/assistant",
        headers={"X-User-Id": "bob"},
        json={"message": "How many posts do I have?", "business_id": 1, "product_id": 1},
    )
    assert r_bob.status_code == 200

    # Alice queries product 2 -> different product scope
    r_p2 = client.post(
        "/assistant",
        headers={"X-User-Id": "alice"},
        json={"message": "How many posts do I have?", "business_id": 1, "product_id": 2},
    )
    assert r_p2.status_code == 200
    assert r_p2.json()["answer"] != ans_p1

    # Mutate posts -> cache must invalidate
    add_res = client.post(
        "/posts",
        json={"business_id": 1, "product_id": 1, "date": date.today().isoformat(), "post_type": "Reel", "topic": "Cache Test", "likes": 10, "comments": 5},
    )
    assert add_res.status_code in (200, 201)

    r_after = client.post(
        "/assistant",
        headers={"X-User-Id": "alice"},
        json={"message": "How many posts do I have?", "business_id": 1, "product_id": 1},
    )
    assert r_after.status_code == 200
    assert r_after.json()["answer"] != ans_p1


def test_openai_tool_call_parser_cases() -> None:
    # 1. Standard single JSON with multiple tool calls
    single = json.dumps({
        "choices": [{
            "finish_reason": "tool_calls",
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {"id": "call_1", "type": "function", "function": {"name": "search_web", "arguments": '{"query": "bakery trends"}'}},
                    {"id": "call_2", "type": "function", "function": {"name": "search_competitors", "arguments": {"query": "hyderabad bakeries"}}},
                ],
            },
        }]
    })
    parsed = ai_config._parse_chat_completion(single)
    assert parsed["finish_reason"] == "tool_calls"
    assert len(parsed["tool_calls"]) == 2
    assert parsed["tool_calls"][0]["function"]["name"] == "search_web"
    assert json.loads(parsed["tool_calls"][1]["function"]["arguments"]) == {"query": "hyderabad bakeries"}

    # 2. Concatenated JSON objects (the Extra data upstream quirk)
    concat = json.dumps({
        "choices": [{
            "finish_reason": "tool_calls",
            "message": {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "search_web", "arguments": "{}"}}]},
        }]
    }) + "\n" + json.dumps({"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": "Done."}}]})
    parsed_concat = ai_config._parse_chat_completion(concat)
    assert len(parsed_concat["tool_calls"]) == 1
    assert parsed_concat["content"] == "Done."

    # 3. SSE streaming chunks with tool_call deltas
    sse = (
        'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_9","type":"function","function":{"name":"search_web","arguments":"{\\"query\\":"}}]}}]}\n'
        'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"arguments":"\\"cakes\\"}"}}]},"finish_reason":"tool_calls"}]}\n'
        'data: [DONE]\n'
    )
    parsed_sse = ai_config._parse_chat_completion(sse)
    assert len(parsed_sse["tool_calls"]) == 1
    assert json.loads(parsed_sse["tool_calls"][0]["function"]["arguments"]) == {"query": "cakes"}

    # 4. Malformed / empty upstream response raises controlled ValueError
    for bad in ("", "not json at all", '{"error": {"message": "upstream overloaded"}}'):
        try:
            ai_config._parse_chat_completion(bad)
            raise AssertionError(f"Expected ValueError for {bad!r}")
        except ValueError:
            pass


def test_sse_stream_preserves_request_id_and_events(monkeypatch, tmp_path: Path) -> None:
    _setup_temp_db(monkeypatch, tmp_path)
    client = TestClient(main.app)

    res = client.post("/assistant/stream", json={"message": "How many posts do I have?", "business_id": 1, "product_id": 1})
    assert res.status_code == 200
    events = [
        json.loads(line[5:].strip())
        for line in res.text.splitlines()
        if line.startswith("data:")
    ]
    assert any(e.get("type") == "progress" and e.get("request_id") for e in events)
    done_events = [e for e in events if e.get("type") == "done"]
    assert len(done_events) == 1
    assert done_events[0]["request_id"]
    assert done_events[0]["data"]["intent"] == "social_analytics"
