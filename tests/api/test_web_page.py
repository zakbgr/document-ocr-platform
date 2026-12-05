def test_home_page_is_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "<title>Document OCR</title>" in r.text


def test_page_uses_the_api_endpoints_that_exist(client):
    html = client.get("/").text
    for fragment in ('"documents"', '"health"', '"/text"', "documents?limit="):
        assert fragment in html


def test_page_never_writes_server_data_as_html(client):
    """File names and OCR text come from users: they must only be written as text."""
    html = client.get("/").text
    for dangerous in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
        assert dangerous not in html


def test_page_is_not_listed_in_the_api_documentation(client):
    assert "/" not in client.get("/openapi.json").json()["paths"]