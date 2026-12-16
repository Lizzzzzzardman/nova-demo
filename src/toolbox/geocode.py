"""Adress-Geocoding über Nominatim (OpenStreetMap), kein API-Key nötig.

Ein kurzer Ortsname (z.B. "Musterstraße Berlin") wird zur vollen, offiziellen
Adresse aufgelöst. Bei Fehlern (kein Treffer, Netzwerkproblem, Timeout) wird
der Originaltext unverändert zurückgegeben, statt die Terminerstellung zu
blockieren — ein falsch geschriebener Ort soll create_event nicht crashen.
"""
import json
import logging
import urllib.parse
import urllib.request

logger = logging.getLogger("nova.geocode")

# OpenStreetMap Nominatim Endpunkt für die Such-API.
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
# Nominatim-Nutzungsbedingungen verlangen einen aussagekräftigen User-Agent.
USER_AGENT = "NovaCalendarAssistant/1.0 (persoenlicher Gebrauch, Einzelnutzer)"


def resolve_location(query: str) -> str:
    """Volle Adresse für query, oder der Originaltext falls kein Treffer/Fehler."""
    if not query or not query.strip():
        # Leere Anfrage sofort zurückgeben, damit leere Ortsfelder erhalten bleiben.
        return query

    params = urllib.parse.urlencode({"q": query, "format": "json", "limit": 1})
    url = f"{NOMINATIM_URL}?{params}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            results = json.loads(response.read())
    except Exception:
        # Geocoding darf das Event nicht blockieren. Bei jedem Fehler verwenden
        # wir den Originaltext als Fallback.
        logger.warning("Geocoding fehlgeschlagen für '%s', nutze Originaltext", query, exc_info=True)
        return query

    if not results:
        return query

    # Verwende nur den ersten Treffer, um Mehrdeutigkeiten zu vermeiden.
    return results[0].get("display_name", query)
