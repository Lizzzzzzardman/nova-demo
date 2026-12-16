import asyncio
from types import SimpleNamespace

from nova.src.security.rate_limit import RateLimitMiddleware, client_ip


def _request(path, headers=None, host=None):
    client = SimpleNamespace(host=host) if host else None
    return SimpleNamespace(url=SimpleNamespace(path=path), headers=headers or {}, client=client)


def test_regel_passt_auf_pfad_praefix():
    middleware = RateLimitMiddleware(app=None)

    assert middleware._rule_for("/token") == ("/token", 30, 60, True)
    assert middleware._rule_for("/authorize/login") == ("/authorize/login", 5, 900, False)


def test_unbekannter_pfad_hat_keine_regel():
    assert RateLimitMiddleware(app=None)._rule_for("/health") is None


def test_client_ip_nimmt_erste_adresse_aus_forwarded_header():
    request = _request("/mcp", headers={"x-forwarded-for": "203.0.113.7, 198.51.100.1"}, host="198.51.100.1")

    assert client_ip(request) == "203.0.113.7"


def test_client_ip_faellt_auf_verbindung_zurueck():
    assert client_ip(_request("/mcp", host="198.51.100.4")) == "198.51.100.4"


def test_blockiert_nach_ueberschreiten_des_limits():
    async def call_next(request):
        return "ok"

    middleware = RateLimitMiddleware(app=None)
    request = _request("/token", headers={"x-forwarded-for": "203.0.113.9"})

    async def versuche():
        return [await middleware.dispatch(request, call_next) for _ in range(31)]

    antworten = asyncio.run(versuche())

    assert antworten[:30] == ["ok"] * 30
    assert antworten[30].status_code == 429


def test_login_limit_ist_global_trotz_gefaelschter_ip():
    """/authorize/login darf sich nicht durch wechselnde X-Forwarded-For-Werte umgehen lassen."""

    async def call_next(request):
        return "ok"

    middleware = RateLimitMiddleware(app=None)

    async def versuche():
        antworten = []
        for i in range(6):
            request = _request(
                "/authorize/login", headers={"x-forwarded-for": f"203.0.113.{i}"}
            )
            antworten.append(await middleware.dispatch(request, call_next))
        return antworten

    antworten = asyncio.run(versuche())

    assert antworten[:5] == ["ok"] * 5
    assert antworten[5].status_code == 429
