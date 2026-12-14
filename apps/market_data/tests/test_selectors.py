from apps.market_data import selectors


def make_quote(ins_code, symbol, **overrides):
    quote = {
        "ins_code": ins_code,
        "isin": f"ISIN{ins_code}",
        "symbol": symbol,
        "name": f"name {symbol}",
        "industry_code": "34",
        "security_type_code": 300,
        "volume": 10,
        "value": 100,
        "trade_count": 1,
        "first_price": 1,
        "high_price": 2,
        "low_price": 1,
        "last_price": 2,
        "close_price": 2,
        "yesterday_close": 1,
        "last_trade_time": "10:00:00",
    }
    quote.update(overrides)
    return quote


def test_ordering_puts_missing_values_last_in_both_directions():
    quotes = [
        make_quote("1", "A", value=None),
        make_quote("2", "B", value=50),
        make_quote("3", "C", value=70),
    ]
    descending = selectors.filter_quotes(quotes, ordering="-value")
    ascending = selectors.filter_quotes(quotes, ordering="value")
    assert [quote["symbol"] for quote in descending] == ["C", "B", "A"]
    assert [quote["symbol"] for quote in ascending] == ["B", "C", "A"]


def test_filters_combine():
    quotes = [
        make_quote("1", "A", industry_code="34", security_type_code=300),
        make_quote("2", "B", industry_code="68", security_type_code=300),
        make_quote("3", "C", industry_code="68", security_type_code=380),
    ]
    result = selectors.filter_quotes(
        quotes, industry_code="68", security_type_code=380
    )
    assert [quote["symbol"] for quote in result] == ["C"]


def test_search_normalizes_arabic_letters():
    persian_yeh = "\u0646\u0641\u06cc\u0633"
    arabic_yeh = "\u0646\u0641\u064a\u0633"
    quotes = [make_quote("1", persian_yeh), make_quote("2", "OTHER")]
    result = selectors.filter_quotes(quotes, search=arabic_yeh)
    assert [quote["ins_code"] for quote in result] == ["1"]


def test_search_matches_exact_isin_and_ins_code():
    quotes = [make_quote("111", "A"), make_quote("222", "B")]
    assert len(selectors.filter_quotes(quotes, search="isin222")) == 1
    assert len(selectors.filter_quotes(quotes, search="111")) == 1


def test_summarize_counts_by_code():
    quotes = [
        make_quote("1", "A", industry_code="34"),
        make_quote("2", "B", industry_code="34"),
        make_quote("3", "C", industry_code="68", security_type_code=380),
    ]
    summary = selectors.summarize(quotes)
    assert summary["total"] == 3
    assert summary["by_industry"][0] == {"code": "34", "count": 2}
    assert {"code": 380, "count": 1} in summary["by_security_type"]