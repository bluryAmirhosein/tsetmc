import logging
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Union

from ..exceptions import TsetmcParseError

logger = logging.getLogger(__name__)

Number = Union[int, float]

STATIC_INDUSTRY_TYPE = "IndustrialGroup"

_CHAR_MAP = str.maketrans(
    {
        "\u064a": "\u06cc",
        "\u0649": "\u06cc",
        "\u0643": "\u06a9",
        "\u200e": "",
        "\u200f": "",
    }
)


@dataclass(frozen=True)
class MarketQuote:
    ins_code: str
    isin: str
    symbol: str
    name: str
    industry_code: str
    security_type_code: Optional[int]
    volume: Optional[int]
    value: Optional[int]
    trade_count: Optional[int]
    first_price: Optional[Number]
    high_price: Optional[Number]
    low_price: Optional[Number]
    last_price: Optional[Number]
    close_price: Optional[Number]
    yesterday_close: Optional[Number]
    last_trade_time: Optional[str]


@dataclass(frozen=True)
class ParseResult:
    quotes: List[MarketQuote]
    skipped: int


def normalize_text(value: Any) -> str:
    """Unify Arabic/Persian letter variants and collapse whitespace."""
    if value is None:
        return ""
    return " ".join(str(value).translate(_CHAR_MAP).split())


def to_number(value: Any) -> Optional[Number]:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() else number


def to_int(value: Any) -> Optional[int]:
    number = to_number(value)
    return None if number is None else int(number)


def parse_time(value: Any) -> Optional[str]:
    """Convert an HHMMSS integer (leading zeros stripped) to 'HH:MM:SS'."""
    number = to_int(value)
    if number is None or number <= 0:
        return None
    digits = f"{number:06d}"
    if len(digits) != 6:
        return None
    hours, minutes, seconds = int(digits[:2]), int(digits[2:4]), int(digits[4:])
    if hours > 23 or minutes > 59 or seconds > 59:
        return None
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def parse_item(raw: Any) -> Optional[MarketQuote]:
    if not isinstance(raw, dict):
        return None

    ins_code = str(raw.get("insCode") or "").strip()
    symbol = normalize_text(raw.get("lva"))
    if not ins_code or not symbol:
        return None

    return MarketQuote(
        ins_code=ins_code,
        isin=normalize_text(raw.get("insID")),
        symbol=symbol,
        name=normalize_text(raw.get("lvc")),
        industry_code=normalize_text(raw.get("csv")),
        security_type_code=to_int(raw.get("yVal")),
        volume=to_int(raw.get("qtj")),
        value=to_int(raw.get("qtc")),
        trade_count=to_int(raw.get("ztt")),
        first_price=to_number(raw.get("pf")),
        high_price=to_number(raw.get("pmx")),
        low_price=to_number(raw.get("pmn")),
        last_price=to_number(raw.get("pdv")),
        close_price=to_number(raw.get("pcl")),
        yesterday_close=to_number(raw.get("py")),
        last_trade_time=parse_time(raw.get("hEven")),
    )


def parse_market_watch(payload: Any) -> ParseResult:
    if not isinstance(payload, dict):
        raise TsetmcParseError("Payload is not a JSON object")

    items = payload.get("marketwatch")
    if not isinstance(items, list):
        raise TsetmcParseError("Payload has no 'marketwatch' list")

    quotes: Dict[str, MarketQuote] = {}
    skipped = 0
    for raw in items:
        try:
            quote = parse_item(raw)
        except Exception:
            logger.exception("Unexpected error while parsing a market watch item")
            quote = None
        if quote is None:
            skipped += 1
            continue
        quotes[quote.ins_code] = quote

    return ParseResult(quotes=list(quotes.values()), skipped=skipped)


def _extract_static_items(payload: Any) -> List[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for value in payload.values():
            if isinstance(value, list):
                return value
    raise TsetmcParseError("Static data payload has no list of items")


def parse_static_data(payload: Any) -> Dict[str, Dict[str, str]]:
    """
    Return {type: {code: name}} for every item of the static data payload.
    Codes are stored as stripped strings to match the quote fields.
    """
    result: Dict[str, Dict[str, str]] = {}

    for raw in _extract_static_items(payload):
        if not isinstance(raw, dict):
            continue
        type_name = normalize_text(raw.get("type"))
        code = raw.get("code")
        name = normalize_text(raw.get("name"))
        if not type_name or code is None or not name:
            continue
        result.setdefault(type_name, {})[str(code).strip()] = name

    return result