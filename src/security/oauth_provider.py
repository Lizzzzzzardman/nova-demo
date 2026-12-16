"""Single-User-OAuth-Provider für den Nova-MCP-Server.

Kein Drittanbieter-Login: authorize() zeigt eine eigene Passwort-Seite
(siehe server.py: /authorize/login). Nach korrektem Passwort wird ein
Authorization-Code ausgestellt, den die SDK-eigenen Routen (PKCE-Prüfung
inklusive) gegen Access-/Refresh-Token tauschen.

Clients (per Dynamic Client Registration) und Refresh-Tokens werden in
~/nova/data/oauth_store.json persistiert, damit ein Server-Neustart nicht
erzwingt, dass Claude sich neu verbinden muss. Auth-Codes und Access-Tokens
sind kurzlebig genug, dass In-Memory-Speicherung reicht.
"""
import json
import os
import secrets
import time
from pathlib import Path

# Speicherort für persistente OAuth-Daten, die zwischen Neustarts erhalten bleiben.
DATA_DIR = Path(os.environ.get("NOVA_DATA_DIR") or Path(__file__).resolve().parent.parent / "data")
STORE_FILE = DATA_DIR / "oauth_store.json"

# Lebensdauer in Sekunden für temporäre Tokens und Login-Sessions.
AUTH_CODE_TTL_SECONDS = 600
ACCESS_TOKEN_TTL_SECONDS = 3600
LOGIN_TTL_SECONDS = 600

# Fester Subject-Claim für Single-User-Tokens (kein Nutzer-Verzeichnis).
SUBJECT = os.environ.get("NOVA_SUBJECT", "nova-user")

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    OAuthAuthorizationServerProvider,
    RefreshToken,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from mcp.server.auth.provider import construct_redirect_uri

DATA_DIR = Path(os.environ.get("NOVA_DATA_DIR") or Path(__file__).resolve().parent.parent / "data")
STORE_FILE = DATA_DIR / "oauth_store.json"

AUTH_CODE_TTL_SECONDS = 600
ACCESS_TOKEN_TTL_SECONDS = 3600
LOGIN_TTL_SECONDS = 600


class SimpleOAuthProvider(OAuthAuthorizationServerProvider):
    def __init__(self, password: str) -> None:
        self._password = password
        self._clients: dict[str, OAuthClientInformationFull] = {}
        self._refresh_tokens: dict[str, RefreshToken] = {}
        self._auth_codes: dict[str, AuthorizationCode] = {}
        self._access_tokens: dict[str, AccessToken] = {}
        self._pending_logins: dict[str, tuple[float, OAuthClientInformationFull, AuthorizationParams]] = {}
        self._load()

    # --- Persistenz -----------------------------------------------------

    def _load(self) -> None:
        """Lade persistente Clientregistrierungen und Refresh-Tokens aus dem Store."""
        if not STORE_FILE.exists():
            return
        data = json.loads(STORE_FILE.read_text())
        self._clients = {
            cid: OAuthClientInformationFull.model_validate(c) for cid, c in data.get("clients", {}).items()
        }
        self._refresh_tokens = {
            t: RefreshToken.model_validate(r) for t, r in data.get("refresh_tokens", {}).items()
        }

    def _save(self) -> None:
        """Speichere persistente OAuth-Daten sicher in einer JSON-Datei."""
        DATA_DIR.mkdir(exist_ok=True)
        data = {
            "clients": {cid: c.model_dump(mode="json") for cid, c in self._clients.items()},
            "refresh_tokens": {t: r.model_dump(mode="json") for t, r in self._refresh_tokens.items()},
        }
        STORE_FILE.write_text(json.dumps(data, indent=2))
        try:
            STORE_FILE.chmod(0o600)
        except OSError:
            pass

    # --- Dynamic Client Registration -------------------------------------

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        """Liefere registrierte Client-Informationen für einen gegebenen Client-ID."""
        return self._clients.get(client_id)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        """Registriere einen neuen OAuth-Client und persistiere ihn."""
        self._clients[client_info.client_id] = client_info
        self._save()

    # --- Login/Consent (eigene Passwort-Seite statt Drittanbieter) -------

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        """Erzeuge einen Login-Link für den OAuth-Flow und speichere die Anfrage."""
        login_id = secrets.token_urlsafe(24)
        self._pending_logins[login_id] = (time.time(), client, params)
        return f"/authorize/login?login_id={login_id}"

    def get_pending_login(self, login_id: str):
        """Gib die ausstehende Login-Anforderung zurück, solange sie noch gültig ist."""
        entry = self._pending_logins.get(login_id)
        if entry is None:
            return None
        created_at, client, params = entry
        if time.time() - created_at > LOGIN_TTL_SECONDS:
            del self._pending_logins[login_id]
            return None
        return client, params

    def check_password(self, password: str) -> bool:
        """Vergleiche das eingegebene Passwort sicher mit dem konfigurierten Passwort."""
        return secrets.compare_digest(password, self._password)

    def complete_login(self, login_id: str) -> str:
        """Setze den Login fort, erzeuge einen Auth-Code und leite zur SDK-Redirect-URI weiter."""
        entry = self._pending_logins.pop(login_id, None)
        if entry is None:
            raise AuthorizeError(error="access_denied", error_description="Login abgelaufen, bitte erneut versuchen.")
        _, client, params = entry

        code = secrets.token_urlsafe(32)
        self._auth_codes[code] = AuthorizationCode(
            code=code,
            scopes=params.scopes or [],
            expires_at=time.time() + AUTH_CODE_TTL_SECONDS,
            client_id=client.client_id,
            code_challenge=params.code_challenge,
            redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            resource=params.resource,
            subject=SUBJECT,
        )
        return construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state)

    # --- Token-Austausch --------------------------------------------------

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        """Validiert einen Authorization-Code beim Token-Austausch."""
        code = self._auth_codes.get(authorization_code)
        if code is None or code.client_id != client.client_id:
            return None
        if code.expires_at < time.time():
            del self._auth_codes[authorization_code]
            return None
        return code

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        """Tausche einen gültigen Authorization-Code gegen Access- und Refresh-Tokens."""
        self._auth_codes.pop(authorization_code.code, None)  # single use

        access_token = secrets.token_urlsafe(32)
        refresh_token = secrets.token_urlsafe(32)

        self._access_tokens[access_token] = AccessToken(
            token=access_token,
            client_id=client.client_id,
            scopes=authorization_code.scopes,
            expires_at=int(time.time() + ACCESS_TOKEN_TTL_SECONDS),
            resource=authorization_code.resource,
            subject=authorization_code.subject,
        )
        self._refresh_tokens[refresh_token] = RefreshToken(
            token=refresh_token,
            client_id=client.client_id,
            scopes=authorization_code.scopes,
            subject=authorization_code.subject,
        )
        self._save()

        return OAuthToken(
            access_token=access_token,
            token_type="Bearer",
            expires_in=ACCESS_TOKEN_TTL_SECONDS,
            refresh_token=refresh_token,
            scope=" ".join(authorization_code.scopes) if authorization_code.scopes else None,
        )

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        """Lese einen Refresh-Token für die Rotations-Logik."""
        token = self._refresh_tokens.get(refresh_token)
        if token is None or token.client_id != client.client_id:
            return None
        return token

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        """Drehe einen Refresh-Token um und erzeuge ein neues Access-Token."""
        self._refresh_tokens.pop(refresh_token.token, None)  # Rotation: alten Token invalidieren

        access_token = secrets.token_urlsafe(32)
        new_refresh_token = secrets.token_urlsafe(32)
        granted_scopes = scopes or refresh_token.scopes

        self._access_tokens[access_token] = AccessToken(
            token=access_token,
            client_id=client.client_id,
            scopes=granted_scopes,
            expires_at=int(time.time() + ACCESS_TOKEN_TTL_SECONDS),
            subject=refresh_token.subject,
        )
        self._refresh_tokens[new_refresh_token] = RefreshToken(
            token=new_refresh_token,
            client_id=client.client_id,
            scopes=granted_scopes,
            subject=refresh_token.subject,
        )
        self._save()

        return OAuthToken(
            access_token=access_token,
            token_type="Bearer",
            expires_in=ACCESS_TOKEN_TTL_SECONDS,
            refresh_token=new_refresh_token,
            scope=" ".join(granted_scopes) if granted_scopes else None,
        )

    async def load_access_token(self, token: str) -> AccessToken | None:
        """Validiert ein Access-Token und verwirft abgelaufene Token."""
        access_token = self._access_tokens.get(token)
        if access_token is None:
            return None
        if access_token.expires_at is not None and access_token.expires_at < time.time():
            del self._access_tokens[token]
            return None
        return access_token

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        """Ungültige ein Access- oder Refresh-Token vollständig."""
        if isinstance(token, AccessToken):
            self._access_tokens.pop(token.token, None)
        else:
            self._refresh_tokens.pop(token.token, None)
            self._save()
