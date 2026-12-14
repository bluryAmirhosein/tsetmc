from rest_framework import serializers

from .selectors import DEFAULT_ORDERING, ORDERING_FIELDS

ORDERING_CHOICES = [*ORDERING_FIELDS, *(f"-{field}" for field in ORDERING_FIELDS)]


class MarketErrorSerializer(serializers.Serializer):
    detail = serializers.CharField()


class QuoteSerializer(serializers.Serializer):
    ins_code = serializers.CharField()
    isin = serializers.CharField(allow_blank=True)
    symbol = serializers.CharField()
    name = serializers.CharField(allow_blank=True)
    industry_code = serializers.CharField(allow_blank=True)
    industry_name = serializers.CharField(allow_null=True, required=False)
    security_type_code = serializers.IntegerField(allow_null=True)
    security_type_name = serializers.CharField(allow_null=True, required=False)
    volume = serializers.IntegerField(allow_null=True)
    value = serializers.IntegerField(allow_null=True)
    trade_count = serializers.IntegerField(allow_null=True)
    first_price = serializers.FloatField(allow_null=True)
    high_price = serializers.FloatField(allow_null=True)
    low_price = serializers.FloatField(allow_null=True)
    last_price = serializers.FloatField(allow_null=True)
    close_price = serializers.FloatField(allow_null=True)
    yesterday_close = serializers.FloatField(allow_null=True)
    last_trade_time = serializers.CharField(allow_null=True)


class QuoteFilterSerializer(serializers.Serializer):
    search = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=100,
        help_text="Substring of the symbol or name, or an exact ISIN / instrument code.",
    )
    symbol = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=50,
        help_text="Exact symbol.",
    )
    industry_code = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=10,
        help_text="Exact industry code.",
    )
    security_type_code = serializers.IntegerField(
        required=False,
        help_text="Exact security type code.",
    )
    ordering = serializers.ChoiceField(
        choices=ORDERING_CHOICES,
        required=False,
        default=DEFAULT_ORDERING,
        help_text="Prefix a field with '-' for descending order.",
    )


class SnapshotInfoSerializer(serializers.Serializer):
    fetched_at = serializers.DateTimeField(allow_null=True)
    age_seconds = serializers.FloatField(allow_null=True)
    is_stale = serializers.BooleanField()


class MarketStatusSerializer(SnapshotInfoSerializer):
    sync_window_open = serializers.BooleanField()
    trade_date = serializers.CharField(allow_null=True)
    mode = serializers.CharField(allow_null=True)
    count = serializers.IntegerField()
    skipped = serializers.IntegerField()
    duration_ms = serializers.IntegerField(allow_null=True)
    last_error = serializers.CharField(allow_null=True)
    last_error_at = serializers.DateTimeField(allow_null=True)


class QuotePageSerializer(serializers.Serializer):
    meta = SnapshotInfoSerializer()
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = QuoteSerializer(many=True)


class QuoteDetailSerializer(serializers.Serializer):
    meta = SnapshotInfoSerializer()
    data = QuoteSerializer()


class IndustryCountSerializer(serializers.Serializer):
    code = serializers.CharField(allow_blank=True)
    name = serializers.CharField(allow_null=True)
    count = serializers.IntegerField()


class SecurityTypeCountSerializer(serializers.Serializer):
    code = serializers.IntegerField(allow_null=True)
    name = serializers.CharField(allow_null=True)
    count = serializers.IntegerField()


class MarketSummarySerializer(serializers.Serializer):
    meta = SnapshotInfoSerializer()
    total = serializers.IntegerField()
    by_industry = IndustryCountSerializer(many=True)
    by_security_type = SecurityTypeCountSerializer(many=True)