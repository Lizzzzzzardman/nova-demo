"""iCloud CalDAV client used by the Nova MCP tools.

This module wraps the underlying caldav library with a few iCloud-specific
behaviors:
- Env-based authentication using ICLOUD_USERNAME / ICLOUD_APP_PASSWORD
- Process-local calendar caching to avoid repeated discovery calls
- Handling of iCloud reminder calendars as VTODOs rather than VEVENTs
- Automatic local timezone interpretation for naive date/time strings
"""

import importlib
import os
import sys
from datetime import datetime, date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

if __package__ is None and __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

caldav = importlib.import_module("caldav")
try:
    dotenv = importlib.import_module("dotenv")
    load_dotenv = dotenv.load_dotenv
except ImportError:
    def load_dotenv():
        return False

from ..toolbox import geocode

load_dotenv()

LOCAL_TZ = ZoneInfo("Europe/Berlin")
ICLOUD_URL = "https://caldav.icloud.com"

_client = None
_principal = None
_calendars_cache = None


def _get_principal():
    """Erzeuge oder re-use den aktuellen CalDAV-Principal für authentifizierte Anfragen."""
    global _client, _principal
    if _principal is None:
        username = os.getenv("ICLOUD_USERNAME")
        password = os.getenv("ICLOUD_APP_PASSWORD")
        if not username or not password:
            raise RuntimeError(
                "ICLOUD_USERNAME / ICLOUD_APP_PASSWORD fehlen in der .env"
            )
        _client = caldav.DAVClient(url=ICLOUD_URL, username=username, password=password)
        _principal = _client.principal()
    return _principal


def get_calendars(refresh: bool = False) -> dict:
    """Gib alle Kalender als Name->Calendar-Mapping zurück, mit lokalem Cache."""
    global _calendars_cache
    if _calendars_cache is None or refresh:
        principal = _get_principal()
        _calendars_cache = {
            cal.get_display_name(): cal for cal in principal.calendars()
        }
    return _calendars_cache


def _localize(dt: datetime) -> datetime:
    """Behandle naive Datetimes als lokale Europe/Berlin-Zeit.

    iCloud erwartet Zeitzonendaten. Wenn ein Datum ohne tzinfo übergeben wird,
    wird es auf die konfigurierte lokale Zeitzone gesetzt.
    """
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=LOCAL_TZ)


def _parse_date(value: str | None, default: date) -> datetime:
    """Parse optionales Datum/-Zeit oder erstelle einen Default-Zeitpunkt."""
    if not value:
        return _localize(datetime.combine(default, datetime.min.time()))
    from dateutil import parser as dtparser

    return _localize(dtparser.parse(value))


def list_events(calendar: str | None = None, from_date: str | None = None, to_date: str | None = None) -> list[dict]:
    """Termine auflisten, optional gefiltert nach Kalender und Zeitraum."""
    calendars = get_calendars()

    today = date.today()
    start = _parse_date(from_date, today)
    end = _parse_date(to_date, today + timedelta(days=14))

    target_calendars = [calendars[calendar]] if calendar else list(calendars.values())
    if calendar and calendar not in calendars:
        raise ValueError(f"Unbekannter Kalender '{calendar}'. Verfügbar: {list(calendars.keys())}")

    results = []
    for cal in target_calendars:
        events = cal.search(start=start, end=end, event=True, expand=True)
        for event in events:
            comp = event.icalendar_component
            results.append(
                {
                    "calendar": cal.get_display_name(),
                    "uid": str(comp.get("uid", "")),
                    "title": str(comp.get("summary", "")),
                    "start": comp.get("dtstart").dt.isoformat() if comp.get("dtstart") else None,
                    "end": comp.get("dtend").dt.isoformat() if comp.get("dtend") else None,
                    "location": str(comp.get("location", "")) or None,
                    "notes": str(comp.get("description", "")) or None,
                }
            )
    results.sort(key=lambda e: e["start"] or "")
    return results


def _find_event_by_uid(cal, uid: str):
    """iCloud lehnt caldav's event_by_uid-Filter mit HTTP 412 ab.

    Deshalb suchen wir ohne Filter und gleichen die UID clientseitig ab.
    """
    events = cal.search(event=True, expand=False)
    for event in events:
        if str(event.icalendar_component.get("uid", "")) == uid:
            return event
    raise ValueError(f"Kein Termin mit UID '{uid}' in Kalender '{cal.get_display_name()}' gefunden.")


def create_event(
    calendar: str, title: str, start: str, end: str, notes: str | None = None, location: str | None = None
) -> dict:
    """Neuen Termin in einem der iCloud-Kalender anlegen."""
    calendars = get_calendars()
    if calendar not in calendars:
        raise ValueError(f"Unbekannter Kalender '{calendar}'. Verfügbar: {list(calendars.keys())}")

    from dateutil import parser as dtparser

    dtstart = _localize(dtparser.parse(start))
    dtend = _localize(dtparser.parse(end))

    if location:
        location = geocode.resolve_location(location)

    cal = calendars[calendar]
    kwargs = {"dtstart": dtstart, "dtend": dtend, "summary": title}
    if notes:
        kwargs["description"] = notes
    if location:
        kwargs["location"] = location
    new_event = cal.save_event(**kwargs)

    return {
        "calendar": calendar,
        "title": title,
        "start": dtstart.isoformat(),
        "end": dtend.isoformat(),
        "notes": notes,
        "location": location,
        "uid": str(new_event.icalendar_component.get("uid", "")),
    }


def update_event(
    calendar: str,
    uid: str,
    title: str | None = None,
    start: str | None = None,
    end: str | None = None,
    notes: str | None = None,
    location: str | None = None,
) -> dict:
    """Bestehenden Termin (per UID) ändern. Nur angegebene Felder werden überschrieben."""
    calendars = get_calendars()
    if calendar not in calendars:
        raise ValueError(f"Unbekannter Kalender '{calendar}'. Verfügbar: {list(calendars.keys())}")

    cal = calendars[calendar]
    event = _find_event_by_uid(cal, uid)
    comp = event.icalendar_component

    from dateutil import parser as dtparser

    def _set(prop: str, value) -> None:
        comp.pop(prop, None)
        comp.add(prop, value)

    if title is not None:
        _set("summary", title)
    if start is not None:
        _set("dtstart", _localize(dtparser.parse(start)))
    if end is not None:
        _set("dtend", _localize(dtparser.parse(end)))
    if notes is not None:
        _set("description", notes)
    if location is not None:
        if location:
            location = geocode.resolve_location(location)
        _set("location", location)

    event.save()

    return {
        "calendar": calendar,
        "uid": uid,
        "title": str(comp.get("summary", "")),
        "start": comp.get("dtstart").dt.isoformat() if comp.get("dtstart") else None,
        "end": comp.get("dtend").dt.isoformat() if comp.get("dtend") else None,
        "location": str(comp.get("location", "")) or None,
        "notes": str(comp.get("description", "")) or None,
    }


def delete_event(calendar: str, uid: str) -> dict:
    """Bestehenden Termin (per UID) löschen."""
    calendars = get_calendars()
    if calendar not in calendars:
        raise ValueError(f"Unbekannter Kalender '{calendar}'. Verfügbar: {list(calendars.keys())}")

    cal = calendars[calendar]
    event = _find_event_by_uid(cal, uid)
    title = str(event.icalendar_component.get("summary", ""))
    event.delete()

    return {"calendar": calendar, "uid": uid, "title": title, "deleted": True}
