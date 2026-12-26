import asyncio
import cli
from scraper import parse


def test_cleanup():
    links, profiles, emails, lines = parse(
        '<nav><a href="/about">menu</a></nav><script>bad</script><p>Product</p>'
        '<footer><a href="mailto:hi@company.org">email</a></footer>',
        "https://example.org", "example.org")
    assert lines == ["Product"]
    assert emails == {"hi@company.org"}
    assert "https://example.org/about" in links


def test_batch_survives_timeout(monkeypatch):
    async def fake(state):
        if state["domain"] == "bad.org":
            raise TimeoutError()
        return dict(**state, errors=[], sources=["https://good.org"],
                    data=cli.Intelligence(company_overview="One. Two.", target_audience="QA", leadership=[]))
    monkeypatch.setattr(cli.graph, "ainvoke", fake)
    rows = asyncio.run(cli.enrich(["bad.org", "good.org"]))
    assert [r["status"] for r in rows] == ["failed", "success"]
    assert rows[1]["confidence_score"] == 0.55


def test_general_api(monkeypatch):
    from fastapi.testclient import TestClient
    import main

    async def echo(domains):
        return domains

    monkeypatch.setattr(main, "enrich", echo)
    client = TestClient(main.app)
    domains = [" Stripe.COM ", "github.com", "notion.so", "openai.com", "stripe.com."]
    response = client.post("/api/v1/enrich", json={"domains": domains})
    assert response.json() == ["stripe.com", "github.com", "notion.so", "openai.com"]
    for invalid in [[], ["localhost"], ["127.0.0.1"], ["https://example.org"], ["bad-.com"]]:
        assert client.post("/api/v1/enrich", json={"domains": invalid}).status_code == 422


def test_private_dns(monkeypatch):
    from domains import public_host
    import socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **kw: [(0, 0, 0, "", ("10.0.0.1", 443))])
    assert not asyncio.run(public_host("example.org"))


def test_demo_addresses_are_excluded():
    html = """<p>sales@company.com jane.diaz@company.com demo@example.com</p>
    <code>fake@company.com</code><a href="mailto:help@company.com">Help</a>"""
    assert parse(html, "https://company.com", "company.com")[2] == {
        "sales@company.com", "help@company.com"
    }
