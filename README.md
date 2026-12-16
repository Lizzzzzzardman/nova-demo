# Nova

Nova ist ein MCP-Server, der einer KI (z. B. Claude) kontrollierten Zugriff auf einen iCloud-Kalender gibt: Termine ansehen, anlegen, ändern und löschen, offene Erinnerungen auflisten. Der Ortstext bei Terminen wird zusätzlich über Nominatim/OpenStreetMap zu einer vollständigen Adresse aufgelöst (Fallback: der eingegebene Text bleibt stehen, wenn die Suche fehlschlägt).

## Architektur

- Python-Programm, läuft als Docker-Container auf einem Homeserver.
- MCP-Server (Streamable HTTP) stellt die Tools für die KI bereit.
- Eigener OAuth-Provider mit PKCE und Token-Rotation für den Login, statt eines Drittanbieter-Logins.
- CalDAV-Anbindung an iCloud für den eigentlichen Kalenderzugriff.
- Rate Limiting auf Login-, Token- und MCP-Endpunkten.

Module:
- `src/server.py` — Einstiegspunkt, MCP-Tools, Login-Seite
- `src/calender/caldav_client.py` — CalDAV-Zugriff auf iCloud
- `src/security/oauth_provider.py` — Single-User-OAuth-Provider
- `src/security/rate_limit.py` — Rate Limiting
- `src/toolbox/geocode.py` — Adressauflösung

## Setup

1. `.env.example` nach `.env` kopieren und eigene Werte eintragen (iCloud-Zugang, Issuer-URL, OAuth-Passwort).
2. Mit Docker starten: `docker compose up -d --build`.
3. Der MCP-Endpunkt liegt dann unter `<NOVA_ISSUER_URL>/mcp`. Für eine Cloud-KI wie Claude muss das eine öffentliche HTTPS-URL sein; lokal (`localhost`) lässt sich nur der Serverstart selbst prüfen, keine echte Claude-Anbindung.

## Tests

```bash
python -m pytest tests
```

Die Tests laufen ohne eigene Zugangsdaten und ohne Netzwerkzugriff — sie entfernen vorhandene `.env`-Werte aus der Umgebung und greifen nie auf iCloud zu. Nur `scripts/test_connection.py`, ein manuelles Skript zur Prüfung der echten iCloud-Verbindung, braucht eine befüllte `.env`.

## Über dieses Projekt

Nova ist ein privates Lernprojekt. Ich habe es mit KI-Unterstützung (Claude Code) entwickelt, um praktisch etwas über MCP-Server, OAuth und den Umgang mit einer echten API zu lernen. Es ist kein fertiges Produkt, nicht für andere Nutzer ausgelegt und wird nicht aktiv supportet.
