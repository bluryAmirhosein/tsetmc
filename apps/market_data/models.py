from django.db import models


class DailyQuote(models.Model):
    """Final end-of-day snapshot of one instrument."""

    trade_date = models.DateField()
    ins_code = models.CharField(max_length=32)
    isin = models.CharField(max_length=20, blank=True, default="")
    symbol = models.CharField(max_length=100)
    name = models.CharField(max_length=255, blank=True, default="")

    industry_code = models.CharField(max_length=10, blank=True, default="")
    industry_name = models.CharField(max_length=255, null=True, blank=True)
    security_type_code = models.PositiveIntegerField(null=True, blank=True)
    security_type_name = models.CharField(max_length=255, null=True, blank=True)

    volume = models.BigIntegerField(null=True, blank=True)
    value = models.BigIntegerField(null=True, blank=True)
    trade_count = models.BigIntegerField(null=True, blank=True)

    first_price = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    high_price = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    low_price = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    last_price = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    close_price = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    yesterday_close = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)

    last_trade_time = models.TimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "market_daily_quote"
        constraints = [
            models.UniqueConstraint(
                fields=["trade_date", "ins_code"],
                name="uniq_daily_quote_date_ins_code",
            ),
        ]
        indexes = [
            models.Index(fields=["ins_code", "-trade_date"], name="dq_ins_code_date_idx"),
            models.Index(fields=["symbol", "-trade_date"], name="dq_symbol_date_idx"),
            models.Index(fields=["industry_code", "trade_date"], name="dq_industry_date_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.trade_date} {self.symbol}"