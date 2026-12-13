from typing import Any

from rest_framework import serializers


class ErrorSerializer(serializers.Serializer[dict[str, object]]):
    code = serializers.CharField(
        help_text=(
            "Stable error code. From this API: validation_error, no_route_found, trip_too_long, "
            "throttled, provider_bad_response, provider_unavailable, routing_timeout, "
            "server_error. From Django and Django REST framework: bad_request, not_found, "
            "method_not_allowed, not_acceptable, unsupported_media_type, parse_error."
        )
    )
    message = serializers.CharField(
        help_text="Fixed text for the code. Never carries a provider reply, exception text or URL."
    )

    def get_fields(self) -> dict[str, serializers.Field[Any, Any, Any, Any]]:
        # A declared attribute named "fields" would shadow Serializer.fields.
        fields = super().get_fields()
        fields["fields"] = serializers.DictField(
            child=serializers.ListField(child=serializers.CharField()),
            help_text=(
                "Dotted field path to its messages, e.g. origin.lat; non_field_errors for "
                "cross-field checks. Always present; {} unless code is validation_error."
            ),
        )
        return fields
