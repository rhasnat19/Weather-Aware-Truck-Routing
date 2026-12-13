import re
import runpy
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path

from django.conf import settings
from gunicorn.config import Config

BACKEND = Path(settings.BASE_DIR)
GUNICORN_CONF = BACKEND / "gunicorn_conf.py"
RENDER_BLUEPRINT = BACKEND.parent / "render.yaml"


def _conf_names() -> dict[str, object]:
    loaded = runpy.run_path(str(GUNICORN_CONF))
    return {name: value for name, value in loaded.items() if not name.startswith("__")}


def _word_after(words: Sequence[str], flag: str) -> str | None:
    # A repeated flag keeps its last value, as gunicorn's own parser does.
    return dict(pairwise(words)).get(flag)


def test_the_access_log_holds_only_method_path_status_and_duration() -> None:
    # Gunicorn's default line adds the query string (search text), client address and user agent.
    access_log_format = _conf_names()["access_log_format"]
    assert isinstance(access_log_format, str)

    atoms = set(re.findall(r"%\(([^)]*)\)", access_log_format))

    assert atoms == {"m", "U", "s", "M"}


def test_the_file_sets_only_names_gunicorn_reads() -> None:
    # Gunicorn skips unknown names silently, so a misspelt one would quietly do nothing.
    names = set(_conf_names())

    assert names == {"accesslog", "access_log_format", "forwarder_headers"}
    assert names <= set(Config().settings)


def test_the_file_turns_the_access_log_on_to_stdout() -> None:
    assert _conf_names()["accesslog"] == "-"


def test_no_client_header_is_taken_as_the_script_name_or_path() -> None:
    forwarder_headers = _conf_names()["forwarder_headers"]
    config = Config()

    config.set("forwarder_headers", forwarder_headers)

    assert forwarder_headers == ""
    assert config.forwarder_headers == []


def test_render_starts_gunicorn_with_this_file_one_worker_and_eight_threads() -> None:
    # Without -c the default access line returns; a second worker splits the in-memory caches.
    lines = RENDER_BLUEPRINT.read_text(encoding="utf-8").splitlines()

    commands = [
        line.split(":", 1)[1].split() for line in lines if line.strip().startswith("startCommand:")
    ]

    assert len(commands) == 1
    gunicorn_args = commands[0][commands[0].index("gunicorn") + 1 :]
    assert _word_after(gunicorn_args, "-c") == GUNICORN_CONF.name
    assert _word_after(gunicorn_args, "--workers") == "1"
    # Threads keep health and search answering while a plan holds a request.
    assert _word_after(gunicorn_args, "--threads") == "8"
