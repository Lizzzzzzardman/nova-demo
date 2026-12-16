"""Nova MCP-Server: stellt den iCloud-Kalender als MCP-Tools bereit.

Über eine öffentliche HTTPS-URL erreichbar (z.B. über einen Reverse-Proxy oder
Tunnel), abgesichert mit OAuth, Rate Limiting und Logging fehlgeschlagener
Login-Versuche.
"""
import importlib
import logging
import os
import sys
from pathlib import Path
from urllib.parse import urlparse

if __package__ is None and __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "nova.src"

from dotenv import load_dotenv
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse

from .calender import caldav_client
from .security.oauth_provider import SimpleOAuthProvider
from .security.rate_limit import RateLimitMiddleware, client_ip

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
auth_log = logging.getLogger("nova.auth")

oauth_provider: SimpleOAuthProvider | None = None
mcp: MCPServer | None = None


def _load_env() -> tuple[str, str]:
    """Lade die notwendigen Umgebungsvariablen aus .env und dem Prozess."""
    load_dotenv()
    return os.environ["NOVA_ISSUER_URL"], os.environ["NOVA_OAUTH_PASSWORD"]


def _port() -> int:
    """Port, auf dem der Server lauscht (NOVA_PORT, Standard 8000)."""
    return int(os.environ.get("NOVA_PORT") or 8000)


def _build_transport_security(issuer_url: str) -> TransportSecuritySettings:
    public_host = urlparse(issuer_url).netloc
    port = _port()
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[public_host, f"127.0.0.1:{port}", f"localhost:{port}"],
        allowed_origins=[issuer_url, f"http://127.0.0.1:{port}", f"http://localhost:{port}"],
    )


def _build_auth_settings(issuer_url: str) -> AuthSettings:
    return AuthSettings(
        issuer_url=issuer_url,
        resource_server_url=issuer_url,
        client_registration_options=ClientRegistrationOptions(
            enabled=True,
            valid_scopes=["calendar"],
            default_scopes=["calendar"],
        ),
        revocation_options=RevocationOptions(enabled=True),
    )


def _register_routes(server: MCPServer, oauth_provider_obj: SimpleOAuthProvider) -> None:
    """Registriere alle benutzerdefinierten Routen und MCP-Tools am Server."""
    global mcp, oauth_provider
    mcp = server
    oauth_provider = oauth_provider_obj

    server.custom_route("/authorize/login", methods=["GET"])(login_page)
    server.custom_route("/authorize/login", methods=["POST"])(login_submit)

    server.tool()(list_events)
    server.tool()(create_event)
    server.tool()(update_event)
    server.tool()(delete_event)
    server.tool()(list_reminders)


async def login_page(request: Request):
    """Zeige das Login-Formular für ausstehende OAuth-Authorizations."""
    login_id = request.query_params.get("login_id", "")
    if oauth_provider.get_pending_login(login_id) is None:
        body = LOGIN_FORM.format(error='<p class="error">Login-Link abgelaufen oder ung&uuml;ltig.</p>', login_id="")
        return HTMLResponse(body, status_code=400)
    return HTMLResponse(LOGIN_FORM.format(error="", login_id=login_id))


async def login_submit(request: Request):
    """Verarbeite das Login-Formular, prüfe das Passwort und leite dann weiter."""
    ip = client_ip(request)
    form = await request.form()
    login_id = str(form.get("login_id", ""))
    password = str(form.get("password", ""))

    if oauth_provider.get_pending_login(login_id) is None:
        auth_log.warning("Login mit abgelaufener/ungültiger login_id von %s", ip)
        body = LOGIN_FORM.format(error='<p class="error">Login-Link abgelaufen oder ung&uuml;ltig.</p>', login_id="")
        return HTMLResponse(body, status_code=400)

    if not oauth_provider.check_password(password):
        auth_log.warning("Fehlgeschlagener Login-Versuch (falsches Passwort) von %s", ip)
        body = LOGIN_FORM.format(error='<p class="error">Falsches Passwort.</p>', login_id=login_id)
        return HTMLResponse(body, status_code=401)

    auth_log.info("Erfolgreicher Login von %s", ip)
    redirect_url = oauth_provider.complete_login(login_id)
    return RedirectResponse(redirect_url, status_code=302)


LOGIN_FORM = """<!doctype html>
<html><head><meta charset="utf-8"><title>Nova Login</title>
<style>
body {{ font-family: sans-serif; max-width: 400px; margin: 80px auto; padding: 0 16px; }}
input {{ width: 100%; padding: 8px; margin: 8px 0; box-sizing: border-box; }}
button {{ padding: 8px 16px; }}
.error {{ color: #c00; }}
</style></head>
<body>
<h2>Nova Kalender &ndash; Login</h2>
{error}
<form method="post" action="/authorize/login">
<input type="hidden" name="login_id" value="{login_id}">
<input type="password" name="password" placeholder="Passwort" autofocus required>
<button type="submit">Anmelden</button>
</form>
</body></html>"""


def list_events(calendar: str | None = None, from_date: str | None = None, to_date: str | None = None) -> list[dict]:
    """Termine auflisten, optional gefiltert nach Kalender-Namen und Zeitraum (ISO-Datum/Zeit).

    Ohne Angabe: alle Kalender, die nächsten 14 Tage ab heute.
    """
    return caldav_client.list_events(calendar=calendar, from_date=from_date, to_date=to_date)


def create_event(
    calendar: str, title: str, start: str, end: str, notes: str | None = None, location: str | None = None
) -> dict:
    """Neuen Termin in einem iCloud-Kalender anlegen.

    calendar: exakter Kalendername (z.B. "Privat", "Arbeit")
    start/end: ISO-Datum/Zeit, z.B. "2026-08-10T14:00:00"
    location: Ort oder Videoanruf-Link, landet im eigenen iCalendar-LOCATION-Feld
    """
    return caldav_client.create_event(
        calendar=calendar, title=title, start=start, end=end, notes=notes, location=location
    )


def update_event(
    calendar: str,
    uid: str,
    title: str | None = None,
    start: str | None = None,
    end: str | None = None,
    notes: str | None = None,
    location: str | None = None,
) -> dict:
    """Bestehenden Termin ändern (per UID aus list_events/create_event).

    Nur angegebene Felder werden überschrieben, der Rest bleibt unverändert.
    """
    return caldav_client.update_event(
        calendar=calendar, uid=uid, title=title, start=start, end=end, notes=notes, location=location
    )


def delete_event(calendar: str, uid: str) -> dict:
    """Bestehenden Termin löschen (per UID aus list_events/create_event)."""
    return caldav_client.delete_event(calendar=calendar, uid=uid)


def list_reminders() -> list[dict]:
    """Offene (nicht erledigte) Erinnerungen aus dem Kalender 'Erinnerungen' auflisten."""
    return caldav_client.list_reminders()


def create_app(issuer_url: str | None = None, oauth_password: str | None = None):
    """Erzeuge die Starlette-App inklusive MCP-Server und Rate-Limit-Middleware."""
    if issuer_url is None or oauth_password is None:
        issuer_url, oauth_password = _load_env()

    oauth_provider_obj = SimpleOAuthProvider(password=oauth_password)
    server = MCPServer(
        "nova-calendar",
        auth_server_provider=oauth_provider_obj,
        auth=_build_auth_settings(issuer_url),
    )
    _register_routes(server, oauth_provider_obj)

    app = server.streamable_http_app(
        streamable_http_path="/mcp",
        transport_security=_build_transport_security(issuer_url),
        host="127.0.0.1",
    )
    app.add_middleware(RateLimitMiddleware)
    return app


def main() -> None:
    app = create_app()
    import uvicorn

    config = uvicorn.Config(app, host=os.environ.get("NOVA_HOST", "127.0.0.1"), port=_port(), log_level="info")
    uvicorn.Server(config).run()


if __name__ == "__main__":
    main()
