from django.urls import include, path

urlpatterns = [
    path("", include("apps.common.urls")),
    path("auth/", include("apps.authentication.urls")),
    path("market/", include("apps.market_data.urls")),
]