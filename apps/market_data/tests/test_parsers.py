import pytest

from apps.market_data.exceptions import TsetmcParseError
from apps.market_data.ingestion.parsers import (
    normalize_text,
    parse_market_watch,
    parse_time,
    to_number,
)


def make_item(**overrides):
    item = {
        "insCode": "65883838195688438",
        "insID": "IRO1IKCO0001",
        "lva": "SYMBOL",
        "lvc": "Name",
        "csv": "34 ",
        "yVal": 300,
        "qtj": 974300214.0,
        "qtc": 990863317638.0,
        "ztt": 2695.0,
        "pmx": 1017.0,
        "pmn": 1000.5,
        "pf": 1017.0,
        "pdv": 1017.0,
        "pcl": 1017.0,
        "py": 988.0,
        "hEven": 122949,
    }
    item.update(overrides)
    return item


def test_normalize_text_unifies_arabic_letters_and_whitespace():
    assert normalize_text("a\u064a\u0643\t b ") == "a\u06cc\u06a9 b"
    assert normalize_text(None) == ""


def test_to_number():
    assert to_number(5.0) == 5
    assert isinstance(to_number(5.0), int)
    assert to_number(1000.5) == 1000.5
    assert to_number(None) is None
    assert to_number("abc") is None
    assert to_number(float("nan")) is None


def test_parse_time_pads_and_validates():
    assert parse_time(133324) == "13:33:24"
    assert parse_time(91500) == "09:15:00"
    assert parse_time(0) is None
    assert parse_time(256100) is None
    assert parse_time(None) is None


def test_parse_market_watch_maps_fields():
    result = parse_market_watch({"marketwatch": [make_item()]})
    assert result.skipped == 0
    quote = result.quotes[0]
    assert quote.industry_code == "34"
    assert quote.security_type_code == 300
    assert quote.volume == 974300214
    assert quote.value == 990863317638
    assert quote.low_price == 1000.5
    assert quote.last_trade_time == "12:29:49"


def test_parse_market_watch_skips_invalid_and_dedupes():
    payload = {
        "marketwatch": [
            make_item(),
            make_item(insCode=""),
            make_item(lva=""),
            "not-a-dict",
            make_item(pdv=2000.0),
        ]
    }
    result = parse_market_watch(payload)
    assert result.skipped == 3
    assert len(result.quotes) == 1
    assert result.quotes[0].last_price == 2000


@pytest.mark.parametrize("payload", [[], {}, {"marketwatch": "x"}, None])
def test_parse_market_watch_rejects_bad_payload(payload):
    with pytest.raises(TsetmcParseError):
        parse_market_watch(payload)