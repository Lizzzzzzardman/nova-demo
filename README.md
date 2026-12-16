# Nova

MCP-Server, der einen iCloud-Kalender für eine KI wie Claude zugänglich macht. Der Zugriff ist per eigenem OAuth abgesichert (PKCE, Token-Rotation). Damit eine Cloud-KI den Server nutzen kann, muss er unter einer öffentlichen HTTPS-URL erreichbar sein; wie diese URL bereitgestellt wird, ist nicht Teil dieses Repos.

**Über dieses Projekt:** Nova ist ein privates Lernprojekt, entwickelt mit KI-Unterstützung (Claude Code), um praktisch etwas über MCP-Server, OAuth und den Umgang mit einer echten API zu lernen. Es ist kein fertiges Produkt, nicht für andere Nutzer ausgelegt und wird nicht aktiv supportet. Dieses Repo ist eine bereinigte Kopie meines privaten Original-Repos ohne Zugangsdaten, Laufzeitdaten oder persönliche Angaben.

## Funktionen

Der Server stellt diese MCP-Tools bereit:

- `list_events`: Termine auflisten, optional nach Kalender und Zeitraum. Ohne Angabe gelten die nächsten 14 Tage.
- `create_event`: Termin in einem iCloud-Kalender anlegen (Titel, Start, Ende, optional Notizen und Ort).
- `update_event`: Termin per UID ändern. Nur angegebene Felder werden überschrieben.
- `delete_event`: Termin per UID löschen.
- `list_reminders`: offene Erinnerungen aus dem Kalender „Erinnerungen“ auflisten.

Zusätzlich gibt es eine Login-Seite für die OAuth-Anmeldung, Rate Limiting auf den Endpunkten und Logging fehlgeschlagener Login-Versuche. Die Ortsangaben bei Terminen werden über Nominatim (OpenStreetMap) zu einer vollständigen Adresse aufgelöst. Schlägt die Suche fehl, bleibt der eingegebene Text erhalten.

## Architektur

- Python-Programm, gedacht für den Betrieb als Docker-Container auf einem eigenen Server.
- MCP-Server (Streamable HTTP) stellt die Tools für die KI bereit.
- Eigener OAuth-Provider mit PKCE und Token-Rotation für den Login, statt eines Drittanbieter-Logins.
- CalDAV-Anbindung an iCloud für den eigentlichen Kalenderzugriff.
- Rate Limiting auf Login-, Token- und MCP-Endpunkten.

## Voraussetzungen

- Python 3.12
- Optional: Docker und Docker Compose
- Für echte Kalenderzugriffe: ein iCloud-Konto mit app-spezifischem Passwort (erstellbar auf appleid.apple.com)
- Für die Nutzung mit einer Cloud-KI: eine öffentliche HTTPS-URL, die auf den Server zeigt

## Installation

```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Für Entwicklung und Tests stattdessen `pip install -r requirements-dev.txt`.

## Konfiguration

Kopiere `.env.example` nach `.env` und trage deine eigenen Werte ein:

| Variable              | Pflicht      | Beschreibung                                               |
| --------------------- | ------------ | ----------------------------------------------------------- |
| `ICLOUD_USERNAME`     | für Kalender | Apple-ID für CalDAV                                        |
| `ICLOUD_APP_PASSWORD` | für Kalender | app-spezifisches Passwort                                  |
| `NOVA_ISSUER_URL`     | ja           | öffentliche URL des Servers, lokal `http://localhost:8000` |
| `NOVA_OAUTH_PASSWORD` | ja           | Passwort für die OAuth-Login-Seite                         |
| `NOVA_PORT`           | nein         | Port des Servers, Standard `8000`                          |
| `NOVA_HOST`           | nein         | Bind-Adresse, Standard `127.0.0.1`                         |
| `NOVA_DATA_DIR`       | nein         | Ordner für `oauth_store.json`, Standard `data/`            |
| `NOVA_SUBJECT`        | nein         | Fester Subject-Claim in ausgestellten Tokens, Standard `nova-user` |

Die `.env` enthält Zugangsdaten und darf nicht committet werden (ist in `.gitignore` ausgeschlossen).

## Starten

Lokal, aus dem Ordner, der den Ordner `nova/` enthält:

```bash
python -m nova.src.server
```

Mit Docker, aus dem Ordner `nova/`:

```bash
docker compose up -d --build
```

Der Container lauscht nur auf `127.0.0.1` und dem Port aus `NOVA_PORT`. Der MCP-Endpunkt ist `<NOVA_ISSUER_URL>/mcp`.

## KI-Connector einrichten (Beispiel Claude)

Claude läuft in der Cloud. Deshalb muss `NOVA_ISSUER_URL` eine öffentliche HTTPS-URL sein, die auf den Server zeigt — `localhost` funktioniert hier nicht. Wie diese URL bereitgestellt wird, ist dir überlassen.

In claude.ai (die Bezeichnungen können je nach Oberfläche abweichen):

1. **Settings → Connectors** öffnen und **Add custom connector** wählen.
2. Einen Namen vergeben, z. B. `Nova`.
3. Als URL `<NOVA_ISSUER_URL>/mcp` eintragen.
4. Speichern und **Connect** wählen. Es öffnet sich die Login-Seite von Nova. Dort das Passwort aus `NOVA_OAUTH_PASSWORD` eingeben.
5. Danach stehen die Tools `list_events`, `create_event` usw. in Claude zur Verfügung.

Alternativ mit Claude Code im Terminal:

```bash
claude mcp add --transport http nova <NOVA_ISSUER_URL>/mcp
```

Anschließend in Claude Code `/mcp` aufrufen und die Anmeldung im Browser abschließen.

Der Login-Endpunkt erlaubt 5 Versuche pro 15 Minuten, global über alle Anfragen gezählt (nicht pro IP, da sich die per `X-Forwarded-For` gemeldete IP fälschen lässt). Danach wird mit `429` abgelehnt.

## Lokal entwickeln

So lässt sich Nova lokal ausprobieren, ohne Zugriff auf einen Server. Die Kalenderfunktionen brauchen ein iCloud-Konto und lassen sich ohne dieses Konto nicht ausprobieren; alles andere funktioniert.

1. Repo in einen Ordner namens `nova` klonen (wichtig: der Code importiert das Paket `nova.src`, der Ordnername muss also `nova` heißen, nicht `nova-demo`):

   ```bash
   git clone <REPO-URL> nova
   cd nova
   ```

2. Virtuelle Umgebung anlegen und Entwicklungsabhängigkeiten installieren:

   ```bash
   python3.12 -m venv venv
   source venv/bin/activate
   pip install -r requirements-dev.txt
   ```

3. Konfiguration anlegen:

   ```bash
   cp .env.example .env
   ```

   In der `.env` setzt du mindestens diese Werte:

   ```
   NOVA_ISSUER_URL=http://localhost:8000
   NOVA_OAUTH_PASSWORD=ein-beliebiges-testpasswort
   ```

   Die iCloud-Zugangsdaten kannst du als Platzhalter stehen lassen.

4. Tests ausführen:

   ```bash
   python -m pytest tests
   ```

5. Server starten, aus dem Elternordner von `nova/` (die venv ist dabei aktiv):

   ```bash
   cd ..
   python -m nova.src.server
   ```

   In einem zweiten Terminal prüfen, ob der Server antwortet:

   ```bash
   curl -i http://localhost:8000/.well-known/oauth-authorization-server
   ```

   Eine Antwort mit `200 OK` bedeutet, dass der Server läuft.

Ohne iCloud-Zugangsdaten melden die Kalender-Tools den Fehler „ICLOUD_USERNAME / ICLOUD_APP_PASSWORD fehlen in der .env“. Das ist erwartet. Die KI-Anbindung funktioniert lokal nicht, weil eine Cloud-KI `localhost` nicht erreichen kann — lokal lassen sich nur Tests, Serverstart und Login-Seite prüfen.

## Tests

```bash
python -m pytest tests
```

Die Tests laufen ohne eigene Zugangsdaten und ohne Netzwerkzugriff — sie entfernen vorhandene `.env`-Werte aktiv aus der Umgebung und greifen nie auf iCloud zu. Die 21 Tests decken ab:

- Passwortprüfung des OAuth-Providers
- Rate Limiting (Regeln, Client-IP, Sperre nach Überschreiten des Limits)
- Adressauflösung mit Fallback auf den Originaltext
- Zeitzonen- und Datumslogik des CalDAV-Clients
- Port-Konfiguration und Host-Prüfung des Servers

Nur `scripts/test_connection.py`, ein manuelles Skript zur Prüfung der echten iCloud-Verbindung, braucht eine befüllte `.env`:

```bash
python scripts/test_connection.py
```

## Projektstruktur

```
nova/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── requirements-dev.txt     # zusätzlich pytest
├── .env.example             # Vorlage für die Konfiguration
├── data/                    # Laufzeitdaten (oauth_store.json), nicht committet
├── scripts/
│   └── test_connection.py   # prüft die iCloud-Verbindung
├── tests/                   # pytest-Tests, laufen ohne Netzwerk
└── src/
    ├── server.py            # Einstiegspunkt, MCP-Tools, Login-Seite
    ├── calender/
    │   └── caldav_client.py # CalDAV-Zugriff auf iCloud
    ├── security/
    │   ├── oauth_provider.py  # OAuth-Server mit Token-Rotation
    │   └── rate_limit.py      # Rate Limiting
    └── toolbox/
        └── geocode.py         # Adressauflösung über Nominatim
```

## Vision

Nova soll kein Chatbot sein, sondern ein Assistent, der mitdenkt: Er kennt den Kalender, erkennt Konflikte und Lücken und bereitet Entscheidungen vor, statt nur auf Befehle zu warten. Gedacht als Unterstützung gegen Time Blindness und Planungsstress im Alltag.

Grundprinzipien:
- **Proaktiv:** Nova erkennt von selbst, wenn etwas ansteht oder nicht mehr passt.
- **Reaktiv:** Fällt ein Termin aus oder verschiebt sich etwas, plant Nova um.
- **Datenschutz zuerst:** Daten bleiben möglichst lokal, Cloud nur wo nötig.
- **Kosten im Blick:** Der Betrieb muss günstig bleiben, sonst lohnt sich das Ganze nicht.

## Roadmap

**Jetzt (Kalender-Fundament)**
- [x] Termine auflisten, anlegen, ändern und löschen
- [x] Erinnerungen auslesen
- [x] Ort als echtes Feld im Termin (nicht nur in den Notizen)
- [ ] Erinnerungszeit pro Termin einstellbar (z. B. 30 Minuten vorher)

**Als Nächstes (Reaktives Planen)**
- [ ] Freie Zeitfenster erkennen
- [ ] Wegzeit zwischen Terminen berücksichtigen
- [ ] Prioritätsregeln: feste Termine (Uni, Arzt, Arbeit) bleiben, flexible (z. B. Sport) werden verschoben
- [ ] Automatisch umplanen bei Absagen oder Verschiebungen

**Später (Proaktive Hilfe)**
- [ ] Nachricht kurz vor dem Losgehen mit der passenden Verbindung
- [ ] Warnung bei überladenen Tagen oder Wochen
- [ ] Vorschläge, wann und wo Zeit für Lernen, Sport oder Pausen ist

**Bewusst nicht im Fokus**
- Eigene Sprachpipeline, Smart-Home-Steuerung und E-Mail-Anbindung
