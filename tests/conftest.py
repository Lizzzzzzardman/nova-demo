import os
import sys
import tempfile
from pathlib import Path

import pytest

# Das Paket heißt "nova" und liegt im Elternordner des Repos. Dieser Ordner
# muss im Suchpfad stehen, damit "from nova.src ..." funktioniert.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# Tests dürfen nie in den echten data/-Ordner schreiben. Muss vor dem Import
# von oauth_provider gesetzt sein, weil der Pfad dort beim Import festgelegt wird.
os.environ["NOVA_DATA_DIR"] = tempfile.mkdtemp(prefix="nova-test-")


@pytest.fixture(autouse=True)
def keine_echten_zugangsdaten(monkeypatch):
    """Entferne Konfiguration aus der Umgebung, damit die Tests unabhängig von der .env laufen."""
    for var in (
        "ICLOUD_USERNAME",
        "ICLOUD_APP_PASSWORD",
        "NOVA_PORT",
        "NOVA_HOST",
        "NOVA_ISSUER_URL",
        "NOVA_OAUTH_PASSWORD",
    ):
        monkeypatch.delenv(var, raising=False)
