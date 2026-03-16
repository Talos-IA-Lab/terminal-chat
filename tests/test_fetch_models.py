import responses as rsps

from talos.client import fetch_models
from talos.config import OLLAMA_TAGS_URL


@rsps.activate
def test_fetch_models_success():
    rsps.add(rsps.GET, OLLAMA_TAGS_URL, json={"models": [{"name": "llama3"}, {"name": "mistral"}]})
    models = fetch_models()
    assert models == ["llama3", "mistral"]


@rsps.activate
def test_fetch_models_empty():
    rsps.add(rsps.GET, OLLAMA_TAGS_URL, json={"models": []})
    assert fetch_models() == []


@rsps.activate
def test_fetch_models_connection_error():
    def raise_connection_error(_request):
        raise ConnectionError("Connection refused")

    rsps.add_callback(rsps.GET, OLLAMA_TAGS_URL, callback=raise_connection_error)
    assert fetch_models() == []
