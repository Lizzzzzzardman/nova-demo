from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from nova.src.calender import caldav_client

BERLIN = ZoneInfo("Europe/Berlin")


def test_naive_zeit_bekommt_lokale_zeitzone():
    ergebnis = caldav_client._localize(datetime(2026, 8, 10, 14, 0))

    assert ergebnis == datetime(2026, 8, 10, 14, 0, tzinfo=BERLIN)


def test_zeit_mit_zeitzone_bleibt_unveraendert():
    aware = datetime(2026, 8, 10, 14, 0, tzinfo=ZoneInfo("UTC"))

    assert caldav_client._localize(aware) is aware


def test_parse_date_ohne_wert_nimmt_mitternacht_des_defaults():
    ergebnis = caldav_client._parse_date(None, date(2026, 8, 10))

    assert ergebnis == datetime(2026, 8, 10, 0, 0, tzinfo=BERLIN)


def test_parse_date_liest_iso_string_in_lokaler_zeit():
    ergebnis = caldav_client._parse_date("2026-08-10T14:00:00", date(2000, 1, 1))

    assert ergebnis == datetime(2026, 8, 10, 14, 0, tzinfo=BERLIN)


def test_fehlende_zugangsdaten_werfen_fehler_ohne_netzwerk(monkeypatch):
    # Der Client wird nicht zwischengespeichert, damit der Test den Pfad ohne Verbindung prüft.
    monkeypatch.setattr(caldav_client, "_principal", None)
    monkeypatch.setattr(caldav_client, "_client", None)

    with pytest.raises(RuntimeError, match="ICLOUD_USERNAME"):
        caldav_client._get_principal()
