import httpx
import pytest

import routes.plants as plants_module


@pytest.fixture()
def web(monkeypatch):
    """Answer outgoing requests from a function instead of the internet."""

    def _web(answer):
        class Client(httpx.AsyncClient):
            def __init__(self, **kwargs):
                kwargs["transport"] = httpx.MockTransport(answer)
                super().__init__(**kwargs)

        monkeypatch.setattr(plants_module.httpx, "AsyncClient", Client)

    return _web


def _wiki(client, headers, name="Ficus lyrata"):
    return client.get(
        f"/plants/species/wiki-description?scientific_name={name}", headers=headers
    )


def test_every_lookup_says_who_is_asking(client, auth_headers, web, monkeypatch):
    # Wikipedia turned down "PlantaApp/1.0", so nobody got a description.
    monkeypatch.setenv("FLORACODEX_API_KEY", "k")
    asked = {}

    def answer(request):
        asked[request.url.host] = request.headers["user-agent"]
        return httpx.Response(404, request=request)

    web(answer)
    client.get("/plants/species/search?q=fern", headers=auth_headers)
    _wiki(client, auth_headers)
    assert len(asked) == 3
    assert all("SproutVibe" in ua and "https://" in ua for ua in asked.values()), asked


def test_description_and_picture_come_from_wikipedia(client, auth_headers, web):
    page = {
        "extract": "One. Two. Three. Four.",
        "thumbnail": {"source": "https://upload.wikimedia.org/fig.jpg"},
    }
    web(lambda request: httpx.Response(200, json=page, request=request))
    assert _wiki(client, auth_headers).json() == {
        "description": "One. Two. Three.",
        "thumbnail": "https://upload.wikimedia.org/fig.jpg",
    }


def test_a_failed_lookup_can_be_found_in_the_log(client, auth_headers, web, caplog):
    web(lambda request: httpx.Response(403, request=request))
    r = _wiki(client, auth_headers)
    assert r.json() == {"description": None, "thumbnail": None}
    assert "Wikipedia lookup failed: 403" in caplog.text
