from django.http import HttpRequest, HttpResponse
from django.urls import path
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from config import urls as project_urls


def explode(request: HttpRequest) -> HttpResponse:
    raise RuntimeError("sentinel-key-do-not-log")


class UnrenderableView(APIView):
    """Its response fails while rendering: strict JSON refuses NaN."""

    def get(self, request: Request) -> Response:
        return Response({"value": float("nan"), "note": "sentinel-key-do-not-log"})


# Django looks the handlers up on the active root URLconf, so re-export the project's.
handler400 = project_urls.handler400
handler403 = project_urls.handler403
handler404 = project_urls.handler404
handler500 = project_urls.handler500

urlpatterns = [
    path("explode/", explode),
    path("api/v1/unrenderable/", UnrenderableView.as_view()),
    *project_urls.urlpatterns,
]
