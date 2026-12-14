from rest_framework import status
from rest_framework.exceptions import APIException


class TsetmcError(Exception):
    """Base class for every error raised by the market data ingestion code."""


class TsetmcRequestError(TsetmcError):
    """The HTTP request failed or returned an unexpected status."""


class TsetmcParseError(TsetmcError):
    """The response body does not have the expected structure."""


class MarketDataUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Market data is temporarily unavailable."
    default_code = "market_data_unavailable"