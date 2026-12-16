from nova.src.security.oauth_provider import SimpleOAuthProvider


def test_richtiges_passwort_wird_akzeptiert():
    provider = SimpleOAuthProvider(password="geheim-und-lang")

    assert provider.check_password("geheim-und-lang") is True


def test_falsches_passwort_wird_abgelehnt():
    provider = SimpleOAuthProvider(password="geheim-und-lang")

    assert provider.check_password("falsch") is False
    assert provider.check_password("") is False
