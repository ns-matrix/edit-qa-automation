from app import security


def test_password_hash_roundtrip():
    digest = security.password_hash("correct horse battery staple")
    assert digest != "correct horse battery staple"
    assert security.password_ok("correct horse battery staple", digest)
    assert not security.password_ok("wrong", digest)


def test_invalid_password_hash():
    assert not security.password_ok("anything", "not-a-hash")
