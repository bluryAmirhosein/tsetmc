from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.pagination import StandardPagePagination

from . import selectors
from .serializers import (
    MarketErrorSerializer,
    MarketStatusSerializer,
    MarketSummarySerializer,
    QuoteDetailSerializer,
    QuoteFilterSerializer,
    QuotePageSerializer,
    QuoteSerializer,
    SnapshotInfoSerializer,
)

TAGS = ["Market Data"]
INFO_KEYS = ("fetched_at", "age_seconds", "is_stale")

PAGINATION_PARAMETERS = [
    OpenApiParameter(
        "page",
        int,
        OpenApiParameter.QUERY,
        description="Page number, starting at 1.",
    ),
    OpenApiParameter(
        "page_size",
        int,
        OpenApiParameter.QUERY,
        description="Items per page (default 50, maximum 500).",
    ),
]


def _info(snapshot_status: dict) -> dict:
    return SnapshotInfoSerializer(
        {key: snapshot_status[key] for key in INFO_KEYS}
    ).data


class MarketStatusView(APIView):
    @extend_schema(
        tags=TAGS,
        summary="Snapshot status",
        description=(
            "Freshness and health of the cached market snapshot. "
            "Outside trading hours `is_stale` is expected to be true."
        ),
        responses={200: MarketStatusSerializer, 401: MarketErrorSerializer},
    )
    def get(self, request):
        return Response(MarketStatusSerializer(selectors.get_status()).data)


class MarketSummaryView(APIView):
    @extend_schema(
        tags=TAGS,
        summary="Snapshot summary",
        description="Number of cached instruments grouped by industry and security type.",
        responses={
            200: MarketSummarySerializer,
            401: MarketErrorSerializer,
            503: MarketErrorSerializer,
        },
    )
    def get(self, request):
        snapshot_status, quotes = selectors.get_snapshot()
        payload = {"meta": _info(snapshot_status), **selectors.summarize(quotes)}
        return Response(MarketSummarySerializer(payload).data)


class QuoteListView(APIView):
    @extend_schema(
        tags=TAGS,
        summary="List quotes",
        description=(
            "Cached market quotes with filtering, search, ordering and pagination. "
            "Values come from the latest snapshot and are refreshed in the background."
        ),
        parameters=[QuoteFilterSerializer, *PAGINATION_PARAMETERS],
        responses={
            200: QuotePageSerializer,
            400: MarketErrorSerializer,
            401: MarketErrorSerializer,
            503: MarketErrorSerializer,
        },
    )
    def get(self, request):
        filters = QuoteFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        params = filters.validated_data

        snapshot_status, quotes = selectors.get_snapshot()
        matched = selectors.filter_quotes(
            quotes,
            search=params.get("search"),
            symbol=params.get("symbol"),
            industry_code=params.get("industry_code"),
            security_type_code=params.get("security_type_code"),
            ordering=params["ordering"],
        )

        paginator = StandardPagePagination()
        page = paginator.paginate_queryset(matched, request, view=self)
        page = selectors.enrich_quotes(page)
        paginated = paginator.get_paginated_response(
            QuoteSerializer(page, many=True).data
        )
        return Response({"meta": _info(snapshot_status), **paginated.data})


class QuoteDetailView(APIView):
    @extend_schema(
        tags=TAGS,
        summary="Quote details",
        description="Latest cached quote of one instrument, looked up by its instrument code (`ins_code`).",
        responses={
            200: QuoteDetailSerializer,
            401: MarketErrorSerializer,
            404: MarketErrorSerializer,
            503: MarketErrorSerializer,
        },
    )
    def get(self, request, ins_code: str):
        snapshot_status, quote = selectors.get_quote(ins_code)
        if quote is None:
            raise NotFound("Instrument not found in the current snapshot.")
        payload = {
            "meta": _info(snapshot_status),
            "data": selectors.enrich_quotes([quote])[0],
        }
        return Response(QuoteDetailSerializer(payload).data)