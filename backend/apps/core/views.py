from django.conf import settings
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    # Platform health probes and keep-warm pings must never be throttled.
    throttle_classes = ()

    @extend_schema(
        operation_id="health",
        responses=inline_serializer(
            name="Health",
            fields={"status": serializers.CharField(), "version": serializers.CharField()},
        ),
    )
    def get(self, request: Request) -> Response:
        return Response({"status": "ok", "version": settings.APP_VERSION})
