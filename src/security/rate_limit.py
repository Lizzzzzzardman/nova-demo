"""Einfaches In-Memory Sliding-Window Rate Limiting pro (Pfad-Präfix, IP).

Reicht für einen Single-User-Server (kein Overengineering): Zähler leben nur
im Prozessspeicher, ein Neustart setzt sie zurück, das ist hier unkritisch.
Die Client-IP kommt aus X-Forwarded-For (vom vorgeschalteten Proxy gesetzt),
sonst aus der Verbindung selbst.
"""
import time
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

# (Pfad-Präfix, max. Anfragen, Zeitfenster in Sekunden, nach IP trennen?)
# "/authorize/login" prüft ein Passwort und ist über Tailscale Funnel öffentlich
# erreichbar. Die Client-IP kommt nur aus X-Forwarded-For, den ein Angreifer
# selbst setzen kann - IP-Trennung wäre hier also wirkungslos (pro Versuch eine
# neue erfundene IP = nie gedrosselt). Deshalb hier bewusst *ein* globaler
# Zähler über alle Anfragen, nicht nach (angeblicher) IP getrennt.
RULES = [
    ("/authorize/login", 5, 900, False),  # 5 Versuche / 15 Min, global (nicht pro IP)
    ("/token", 30, 60, True),
    ("/register", 10, 3600, True),
    ("/mcp", 120, 60, True),
]


def client_ip(request: Request) -> str:
    """Bestimme die Client-IP, bevorzugt X-Forwarded-For, ansonsten die direkte Verbindung."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)

    def _rule_for(self, path: str):
        """Finde die passende Rate-Limit-Regel für einen angefragten Pfad."""
        for prefix, limit, window, per_ip in RULES:
            if path.startswith(prefix):
                return prefix, limit, window, per_ip
        return None

    async def dispatch(self, request: Request, call_next):
        """Wende das Rate-Limit an und blockiere bei zu vielen Anfragen."""
        rule = self._rule_for(request.url.path)
        if rule is not None:
            prefix, limit, window, per_ip = rule
            key = (prefix, client_ip(request) if per_ip else "*")
            now = time.time()
            hits = self._hits[key]
            # Entferne alte Treffer aus dem Fenster.
            while hits and now - hits[0] > window:
                hits.popleft()
            if len(hits) >= limit:
                return JSONResponse(
                    {"error": "too_many_requests"},
                    status_code=429,
                    headers={"Retry-After": str(int(window))},
                )
            hits.append(now)
        return await call_next(request)
