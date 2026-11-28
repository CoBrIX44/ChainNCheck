import pytest

from core.chainage import format_chainage, parse_chainage


@pytest.mark.parametrize(
    "text,km",
    [
        ("km 123+450", 123.45),
        ("123+450", 123.45),
        ("Km. 0+005", 0.005),
        ("12+5", 12.005),
        ("Km 123.450", 123.45),
        ("48.6", 48.6),
        ("48.6 km", 48.6),
    ],
)
def test_parse(text: str, km: float):
    assert parse_chainage(text) == pytest.approx(km)


@pytest.mark.parametrize("bad", ["", "abc", "12+1000", "+450"])
def test_parse_rejects(bad: str):
    with pytest.raises(ValueError):
        parse_chainage(bad)


@pytest.mark.parametrize(
    "km,text", [(123.45, "km 123+450"), (0, "km 0+000"), (48.6, "km 48+600"), (9.9999, "km 10+000")]
)
def test_format(km: float, text: str):
    assert format_chainage(km) == text


def test_roundtrip():
    for m in range(0, 200_000, 137):
        km = m / 1000
        assert parse_chainage(format_chainage(km)) == pytest.approx(km)
