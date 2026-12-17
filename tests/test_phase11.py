from fastapi.testclient import TestClient


def test_assistant_cites_internal_history(tmp_path, monkeypatch):
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "marketmind.db"))
    from backend.main import app

    with TestClient(app) as client:
        client.post("/posts", json={"business_id": 1, "post_type": "reel", "topic": "cake offer", "likes": 80, "comments": 20, "date": "2026-12-15"})
        response = client.post("/assistant", json={"business_id": 1, "message": "What should we post this weekend?", "history": []})

    assert response.status_code == 200
    data = response.json()
    assert "cake offer" in data["answer"].lower() or "reel" in data["answer"].lower()
    assert data["used"]
    assert any(item["type"] == "memory" for item in data["used"])


def test_assistant_prompt_requires_direct_conversation(monkeypatch):
    import backend.assistant as assistant
    captured = {}

    def fake_chat(messages):
        captured['system'] = messages[0]['content']
        return 'Hi! I can help with your marketing.'

    monkeypatch.setattr(assistant, 'ai_chat', fake_chat)
    result = assistant.answer(1, None, 'hi', [])
    assert result['answer'] == 'Hi! I can help with your marketing.'
    assert 'Never output meta-commentary' in captured['system']
    assert 'If they say hello' in captured['system']
    assert 'only in clear, natural English' in captured['system']
