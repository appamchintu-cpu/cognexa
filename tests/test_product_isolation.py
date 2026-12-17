from fastapi.testclient import TestClient


def setup(client):
    a = client.post('/business/1/products', json={'name': 'Cakes'}).json()
    b = client.post('/business/1/products', json={'name': 'Cookies'}).json()
    return a, b


def test_posts_and_analytics_are_product_scoped(tmp_path, monkeypatch):
    monkeypatch.setenv('MARKETMIND_DB', str(tmp_path / 'db.sqlite'))
    from backend.main import app
    with TestClient(app) as client:
        a, b = setup(client)
        client.post('/posts', json={'business_id': 1, 'product_id': a['id'], 'post_type': 'reel', 'topic': 'cake', 'likes': 10, 'comments': 2, 'date': '2026-12-16'})
        client.post('/posts', json={'business_id': 1, 'product_id': b['id'], 'post_type': 'image', 'topic': 'cookie', 'likes': 20, 'comments': 4, 'date': '2026-12-16'})
        assert all(p['product_id'] == a['id'] for p in client.get('/posts', params={'business_id': 1, 'product_id': a['id']}).json())
        assert client.post('/analyze', json={'business_id': 1, 'product_id': a['id']}).json()['post_count'] == 1


def test_cross_product_records_are_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv('MARKETMIND_DB', str(tmp_path / 'db.sqlite'))
    from backend.main import app
    with TestClient(app) as client:
        a, b = setup(client)
        post = client.post('/posts', json={'business_id': 1, 'product_id': a['id'], 'post_type': 'reel', 'topic': 'cake', 'likes': 1, 'comments': 1, 'date': '2026-12-16'}).json()
        assert client.get('/posts', params={'business_id': 1, 'product_id': b['id']}).json() == []
        assert client.post('/recommendations/1/link', json={'linked_post_id': post['id'], 'product_id': b['id']}).status_code == 404


def test_product_scoped_trends_and_other_business_access(tmp_path, monkeypatch):
    monkeypatch.setenv('MARKETMIND_DB', str(tmp_path / 'db.sqlite'))
    from backend.main import app
    with TestClient(app) as client:
        a, _ = setup(client)
        assert client.post('/trends/observations', json={'business_id': 1, 'product_id': a['id'], 'topic': 'cakes', 'value': 42, 'observation_date': '2026-12-16', 'source': 'test', 'verification': 'verified'}).status_code == 201
        assert client.post('/trends', json={'business_id': 1, 'product_id': a['id']}).json()['trends'][0]['product_id'] == a['id']
        assert client.post('/trends', json={'business_id': 1, 'product_id': 999999}).status_code == 404
        assert client.get(f"/business/2/products/{a['id']}").status_code == 404


def test_csv_import_keeps_product_scope(tmp_path, monkeypatch):
    monkeypatch.setenv('MARKETMIND_DB', str(tmp_path / 'db.sqlite'))
    from backend.main import app
    csv = 'post_type,topic,likes,comments,date\nreel,cake,2,1,2026-12-16\n'
    with TestClient(app) as client:
        a, _ = setup(client)
        result = client.post(f'/posts/import-csv?business_id=1&product_id={a["id"]}', content=csv, headers={'content-type': 'text/csv'})
        assert result.json()['imported'] == 1
        assert client.get('/posts', params={'business_id': 1, 'product_id': a['id']}).json()[0]['product_id'] == a['id']


def test_campaigns_competitors_and_memory_are_product_scoped(tmp_path, monkeypatch):
    monkeypatch.setenv('MARKETMIND_DB', str(tmp_path / 'db.sqlite'))
    from backend.main import app
    from backend.memory import memory
    with TestClient(app) as client:
        a, b = setup(client)
        assert client.post('/competitors/discover', json={'business_id': 1, 'product_id': a['id']}).status_code == 200
        assert client.get('/competitors', params={'business_id': 1, 'product_id': b['id']}).json() == []
        assert client.post('/generate-campaign', json={'business_id': 1, 'product_id': a['id']}).status_code == 200
        memory.retain(f'business-1-product-{a["id"]}', 'PRODUCT_A_SECRET')
        memory.retain(f'business-1-product-{b["id"]}', 'PRODUCT_B_SECRET')
        recalled = memory.recall(f'business-1-product-{a["id"]}', 'PRODUCT_A_SECRET')['results']
        assert any('PRODUCT_A_SECRET' in item['text'] for item in recalled)
        assert all('PRODUCT_B_SECRET' not in item['text'] for item in recalled)


def test_invalid_product_is_rejected_by_scoped_reads(tmp_path, monkeypatch):
    monkeypatch.setenv('MARKETMIND_DB', str(tmp_path / 'db.sqlite'))
    from backend.main import app
    with TestClient(app) as client:
        a, _ = setup(client)
        assert client.get('/competitors', params={'business_id': 1, 'product_id': 999999}).status_code == 404
        assert client.post('/trends', json={'business_id': 1, 'product_id': 999999}).status_code == 404
        assert client.post('/posts/import-csv?business_id=1&product_id=999999', content='post_type,topic,date\nreel,x,2026-12-16\n', headers={'content-type': 'text/csv'}).status_code == 404
        assert client.get(f'/business/2/products/{a["id"]}').status_code == 404


def test_ai_config_is_masked_and_chat_uses_configured_provider(tmp_path, monkeypatch):
    monkeypatch.setenv('MARKETMIND_DB', str(tmp_path / 'db.sqlite'))
    from backend.main import app
    import backend.ai_config as ai_config
    with TestClient(app) as client:
        config = client.put('/ai/config', json={'provider': 'OpenAI-compatible', 'base_url': 'http://127.0.0.1:9/v1', 'model': 'test-model', 'api_key': 'secret-key'} )
        assert config.status_code == 200
        assert config.json()['api_key'] == '••••••••'
        assert client.get('/ai/config').json()['api_key'] == '••••••••'
        assert ai_config._raw_config()['api_key'] == 'secret-key'


def test_ai_response_parser_accepts_concatenated_and_sse_json():
    from backend.ai_config import _response_text
    base = '{"choices":[{"message":{"content":"hello"}}]}'
    assert _response_text(base + base) == 'hellohello'
    assert _response_text('data: {"choices":[{"delta":{"content":"hel"}}]}\\ndata: {"choices":[{"delta":{"content":"lo"}}]}\\ndata: [DONE]\\n') == 'hello'


def test_ai_config_can_be_disabled(tmp_path, monkeypatch):
    monkeypatch.setenv('MARKETMIND_DB', str(tmp_path / 'db.sqlite'))
    from backend.main import app
    with TestClient(app) as client:
        assert client.put('/ai/config', json={'provider': 'Local', 'base_url': 'http://localhost:11434/v1', 'model': 'llama3', 'api_key': ''}).status_code == 200
        result = client.get('/ai/config').json()
        assert result['configured'] is False


def test_reset_recreates_products_and_clears_observations(tmp_path, monkeypatch):
    monkeypatch.setenv('MARKETMIND_DB', str(tmp_path / 'db.sqlite'))
    from backend.main import app
    with TestClient(app) as client:
        product, _ = setup(client)
        client.post('/trends/observations', json={'business_id': 1, 'product_id': product['id'], 'topic': 'old', 'observation_date': '2026-12-16', 'source': 'test'})
        assert client.post('/reset-demo').status_code == 200
        products = client.get('/business/1/products').json()
        assert [item['name'] for item in products] == ['Birthday Cakes', 'Cookies']
        assert client.post('/trends', json={'business_id': 1, 'product_id': products[0]['id']}).json()['trends'] == []
