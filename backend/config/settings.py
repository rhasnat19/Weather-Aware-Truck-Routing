from pathlib import Path
from urllib.parse import urlsplit

import environ
from django.core.exceptions import ImproperlyConfigured

from config.envfile import load_env_file

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
# Subprocess tests set DJANGO_READ_ENV_FILE=false so only the variables they pass apply.
if env.bool("DJANGO_READ_ENV_FILE", default=True) and (BASE_DIR / ".env").is_file():
    load_env_file(BASE_DIR / ".env")

DEBUG = env.bool("DJANGO_DEBUG", default=False)
PRODUCTION = env.bool("DJANGO_PRODUCTION", default=False)
SECRET_KEY = env.str("DJANGO_SECRET_KEY", default="django-insecure-local-dev-only")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
# Render gives the full commit id; the status chip shows the short form.
APP_VERSION: str = (
    env.str("APP_VERSION", default="") or env.str("RENDER_GIT_COMMIT", default="")[:7] or "dev"
)

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "apps.core",
    "apps.routing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.core.middleware.ApiServerErrorMiddleware",
]

ROOT_URLCONF = "config.urls"
# A plan body is under 1 KB; Django's default would accept 2.5 MB.
DATA_UPLOAD_MAX_MEMORY_SIZE = 32 * 1024
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    },
]

DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}

# In-process caches; swap for Redis when running more than one process.
CACHES = {
    # Throttle counters.
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "weather-truck-routing",
        "TIMEOUT": env.int("CACHE_DEFAULT_TIMEOUT", default=900),
        "OPTIONS": {"MAX_ENTRIES": 5000},
    },
    # Forecasts, kept apart so heavy planning cannot evict throttle counters.
    "forecasts": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "weather-truck-routing-forecasts",
        # Weather is cached per place and a plan can touch 550 places; the default 300 thrashes.
        "OPTIONS": {"MAX_ENTRIES": 5000},
    },
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS", default=["http://localhost:5173", "http://127.0.0.1:5173"]
)
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
# A frontend on another origin can then read how long a 429 asks it to wait.
CORS_EXPOSE_HEADERS = ["Retry-After"]
# Proxy hops in front of the app; empty counts as unset, which production refuses (see the end).
_num_proxies = env.str("API_NUM_PROXIES", default="").strip()
API_NUM_PROXIES: int | None = int(_num_proxies) if _num_proxies else None
# DRF indexes X-Forwarded-For with it, so a negative count would trust a client-written address.
if API_NUM_PROXIES is not None and API_NUM_PROXIES < 0:
    raise ImproperlyConfigured("API_NUM_PROXIES must be 0 or more.")

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        *(["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
    ],
    "DEFAULT_PARSER_CLASSES": ["apps.core.parsers.NestingSafeJSONParser"],
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    "EXCEPTION_HANDLER": "apps.core.exceptions.exception_handler",
    # Public demo: protects third-party API quotas from bursts.
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
        "apps.core.throttling.DailyScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env.str("API_ANON_THROTTLE_RATE", default="120/min"),
        "route-plan": env.str("API_ROUTE_PLAN_THROTTLE_RATE", default="10/min"),
        "place-search": env.str("API_PLACE_SEARCH_THROTTLE_RATE", default="60/min"),
        # Per-client caps on provider spend; they do not guarantee the free allowances.
        "route-plan-daily": env.str("API_ROUTE_PLAN_DAILY_THROTTLE_RATE", default="100/day"),
        "place-search-daily": env.str("API_PLACE_SEARCH_DAILY_THROTTLE_RATE", default="300/day"),
    },
    # Proxy hops in front of the app; unset, DRF keys throttles on the spoofable X-Forwarded-For.
    "NUM_PROXIES": API_NUM_PROXIES if API_NUM_PROXIES is not None else 0,
}

SWAGGER_UI_VERSION = "5.36.0"

SPECTACULAR_SETTINGS = {
    "TITLE": "Weather-Aware Truck Routing API",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    # Nullable enums become "RiskLevel | null" instead of an extra NullEnum component.
    "ENUM_ADD_EXPLICIT_BLANK_NULL_CHOICE": False,
    "ENUM_NAME_OVERRIDES": {
        "RiskLevel": "apps.routing.serializers.RISK_LEVEL_CHOICES",
        "RecommendationStatus": "apps.routing.serializers.RECOMMENDATION_STATUS_CHOICES",
        "DecidedBy": "apps.routing.serializers.DECIDED_BY_CHOICES",
        "CheckpointInterval": "apps.routing.serializers.CHECKPOINT_INTERVAL_CHOICES",
    },
    # One pinned Swagger UI build instead of drf-spectacular's default @latest.
    "SWAGGER_UI_DIST": f"https://cdn.jsdelivr.net/npm/swagger-ui-dist@{SWAGGER_UI_VERSION}",
    "SWAGGER_UI_FAVICON_HREF": (
        f"https://cdn.jsdelivr.net/npm/swagger-ui-dist@{SWAGGER_UI_VERSION}/favicon-32x32.png"
    ),
}

# Providers. TomTom Routing and Search: the key travels in every request URL, so it is never logged.
TOMTOM_API_KEY = env.str("TOMTOM_API_KEY", default="")
# Outbound HTTP limits in seconds; routing reads for up to the 15 s call cap instead.
PROVIDER_CONNECT_TIMEOUT_S = 3.0
PROVIDER_READ_TIMEOUT_S = 10.0
# One outbound budget per plan, well under gunicorn's 30 s worker timeout.
ROUTE_PLAN_BUDGET_S = 20.0
# Forecasts per snapped place and day window; each key is jittered by up to 3 minutes.
WEATHER_CACHE_TTL_S = 30 * 60
# Open-Meteo forecasts; a relay keeps a shared outbound address from tripping its per-IP limit.
OPEN_METEO_FORECAST_URL: str = (
    env.str("OPEN_METEO_FORECAST_URL", default="").strip()
    or "https://api.open-meteo.com/v1/forecast"
)


def _is_plain_https_url(value: str) -> bool:
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        return False
    # urlsplit drops tabs and newlines and takes "x?" or "@x" as empty parts; httpx would not.
    return (
        parts.scheme == "https"
        and bool(parts.hostname)
        and port != 0
        and "@" not in parts.netloc
        and "?" not in value
        and "#" not in value
        and value.isprintable()
        and " " not in value
    )


# The message never quotes the value: user-info in it could be a credential.
if not _is_plain_https_url(OPEN_METEO_FORECAST_URL):
    raise ImproperlyConfigured(
        "OPEN_METEO_FORECAST_URL must be https with a host and no user-info, query or fragment."
    )

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            "class": "apps.core.logging.RedactingFormatter",
            # Several gunicorn workers share one stream, so each line names its process.
            "format": "%(asctime)s %(levelname)s %(name)s pid=%(process)d %(message)s",
        },
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard"},
        "null": {"class": "logging.NullHandler"},
    },
    "root": {"handlers": ["console"], "level": env.str("DJANGO_LOG_LEVEL", default="INFO")},
    "loggers": {
        # Django's default handlers skip the redacting formatter; its records go to root instead.
        "django": {"handlers": [], "level": "INFO"},
        # httpx logs every request URL at INFO, and TomTom URLs carry the key.
        "httpx": {"level": "WARNING"},
        "httpcore": {"level": "WARNING"},
        # Every request with a bad Host header would log a traceback; the client still gets a 400.
        "django.security.DisallowedHost": {"handlers": ["null"], "propagate": False},
    },
}

if PRODUCTION:
    if DEBUG:
        raise ImproperlyConfigured("DJANGO_DEBUG must be false when DJANGO_PRODUCTION is true.")
    if SECRET_KEY.startswith("django-insecure"):
        raise ImproperlyConfigured("Set a real DJANGO_SECRET_KEY in production.")
    if len(SECRET_KEY) < 50:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY must be at least 50 characters in production."
        )
    if "*" in ALLOWED_HOSTS:
        raise ImproperlyConfigured("List the API's host names in DJANGO_ALLOWED_HOSTS, not *.")
    if API_NUM_PROXIES is None:
        raise ImproperlyConfigured(
            "Set API_NUM_PROXIES in production to the host's proxy hop count."
        )
    if not TOMTOM_API_KEY:
        raise ImproperlyConfigured("Set TOMTOM_API_KEY in production; planning and search need it.")
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^api/v1/health/$"]
    SECURE_HSTS_SECONDS = env.int("DJANGO_SECURE_HSTS_SECONDS", default=3600)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    CSRF_COOKIE_SECURE = True
    # HSTS preload needs an owned apex domain; platform subdomains cannot be preloaded.
    SILENCED_SYSTEM_CHECKS = ["security.W021"]
