from django.urls import path

from apps.routing.views import PlaceSearchView, RoutePlanView

urlpatterns = [
    path("routes/plan/", RoutePlanView.as_view(), name="route-plan"),
    path("places/", PlaceSearchView.as_view(), name="place-search"),
]
