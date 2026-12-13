from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.serializers import ErrorSerializer
from apps.routing import services
from apps.routing.serializers import (
    PlaceSearchQuerySerializer,
    PlaceSearchResultsSerializer,
    RoutePlanParams,
    RoutePlanRequestSerializer,
    RoutePlanSerializer,
)

ERROR_RESPONSES = {
    400: ErrorSerializer,
    429: ErrorSerializer,
    502: ErrorSerializer,
    503: ErrorSerializer,
}


class RoutePlanView(APIView):
    throttle_scope = "route-plan"
    daily_throttle_scope = "route-plan-daily"

    @extend_schema(
        operation_id="plan_routes",
        summary="Plan up to three truck routes and rank them by weather risk",
        request=RoutePlanRequestSerializer,
        responses={200: RoutePlanSerializer, **ERROR_RESPONSES, 504: ErrorSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = RoutePlanRequestSerializer(data=request.data, context={"now": timezone.now()})
        serializer.is_valid(raise_exception=True)
        params: RoutePlanParams = serializer.validated_data
        plan = services.plan_routes(
            origin=params["origin"],
            destination=params["destination"],
            departure=params["departure_time"],
            load_lb=params["load_weight_lb"],
            interval_mi=params["checkpoint_interval_miles"],
        )
        return Response(RoutePlanSerializer(plan).data)


class PlaceSearchView(APIView):
    throttle_scope = "place-search"
    daily_throttle_scope = "place-search-daily"

    @extend_schema(
        operation_id="search_places",
        summary="Suggest places matching the typed text",
        parameters=[PlaceSearchQuerySerializer],
        responses={200: PlaceSearchResultsSerializer, **ERROR_RESPONSES},
    )
    def get(self, request: Request) -> Response:
        serializer = PlaceSearchQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        suggestions = services.search_places(query=serializer.validated_data["q"])
        return Response(PlaceSearchResultsSerializer({"results": suggestions}).data)
