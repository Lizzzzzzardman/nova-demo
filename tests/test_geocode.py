import json

import pytest

from nova.src.toolbox import geocode


class _FakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return self._body


def test_gibt_anzeigenamen_des_ersten_treffers_zurueck(monkeypatch):
    payload = [{"display_name": "Musterstraße 1, 10115 Berlin"}, {"display_name": "anderer Treffer"}]
    monkeypatch.setattr(geocode.urllib.request, "urlopen", lambda req, timeout=None: _FakeResponse(payload))

    assert geocode.resolve_location("Musterstraße Berlin") == "Musterstraße 1, 10115 Berlin"


def test_kein_treffer_gibt_originaltext_zurueck(monkeypatch):
    monkeypatch.setattr(geocode.urllib.request, "urlopen", lambda req, timeout=None: _FakeResponse([]))

    assert geocode.resolve_location("Irgendwo") == "Irgendwo"


def test_netzwerkfehler_gibt_originaltext_zurueck(monkeypatch):
    def kaputt(req, timeout=None):
        raise OSError("keine Verbindung")

    monkeypatch.setattr(geocode.urllib.request, "urlopen", kaputt)

    assert geocode.resolve_location("Musterstraße Berlin") == "Musterstraße Berlin"


@pytest.mark.parametrize("leer", ["", "   "])
def test_leere_eingabe_wird_nicht_geprueft(monkeypatch, leer):
    def nicht_aufrufen(req, timeout=None):
        raise AssertionError("urlopen darf bei leerer Eingabe nicht aufgerufen werden")

    monkeypatch.setattr(geocode.urllib.request, "urlopen", nicht_aufrufen)

    assert geocode.resolve_location(leer) == leer
