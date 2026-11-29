from openmidiencoders.updates import newer, parse


def test_parse():
    assert parse("v1.2.3") == (1, 2, 3)
    assert parse("0.1.0-beta") == (0, 1, 0)
    assert parse("latest") == ()


def test_newer():
    assert newer("v0.0.2", "0.0.1")
    assert newer("1.0", "0.9.9")
    assert not newer("0.0.1", "0.0.1")
    assert not newer("v0.0.1.0", "0.0.1")
    assert not newer("0.0.1", "0.1.0")
    assert not newer("nightly", "0.0.1")
