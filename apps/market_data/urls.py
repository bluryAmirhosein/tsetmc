from django.urls import path

from .views import (
    MarketStatusView,
    MarketSummaryView,
    QuoteDetailView,
    QuoteListView,
)

urlpatterns = [
    path("status/", MarketStatusView.as_view(), name="market-status"),
    path("summary/", MarketSummaryView.as_view(), name="market-summary"),
    path("quotes/", QuoteListView.as_view(), name="market-quote-list"),
    path("quotes/<str:ins_code>/", QuoteDetailView.as_view(), name="market-quote-detail"),
]