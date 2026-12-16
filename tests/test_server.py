from nova.src import server


def test_port_ist_standardmaessig_8000():
    assert server._port() == 8000


def test_port_kommt_aus_nova_port(monkeypatch):
    monkeypatch.setenv("NOVA_PORT", "9000")

    assert server._port() == 9000


def test_transport_security_verwendet_konfigurierten_port(monkeypatch):
    monkeypatch.setenv("NOVA_PORT", "9000")

    sicherheit = server._build_transport_security("https://nova.example.com")

    assert "nova.example.com" in sicherheit.allowed_hosts
    assert "127.0.0.1:9000" in sicherheit.allowed_hosts
    assert "localhost:9000" in sicherheit.allowed_hosts
    assert "http://localhost:9000" in sicherheit.allowed_origins
    assert "127.0.0.1:8000" not in sicherheit.allowed_hosts
