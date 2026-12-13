import logging
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import environ
import pytest
from django.conf import settings

from config.envfile import ignored_lines_notice, load_env_file

MARKER = "fake-marker-for-env-file-probe-0003"
GOOD = "ENV_FILE_PROBE_WELL_FORMED"
BACKEND = Path(settings.BASE_DIR)
ONE_IGNORED = "env file: 1 line is not NAME=value and was ignored"
# Named here, not taken from the helper: django-environ logs through its module's logger.
LIBRARY_LOGGER = "environ.environ"


def _probe_file(directory: Path, *, malformed: int = 1) -> Path:
    path = directory / "probe.env"
    # A space in the name: the library cannot parse the line.
    bad = [f"TomApi key{i} = '{MARKER}'" for i in range(malformed)]
    path.write_text("\n".join([*bad, f"{GOOD}=loaded", ""]), encoding="utf-8")
    return path


@pytest.fixture
def good_variable_cleared(monkeypatch: pytest.MonkeyPatch) -> None:
    # Registers GOOD for removal after the test, so the file's value does not outlive it.
    monkeypatch.setenv(GOOD, "placeholder")
    monkeypatch.delenv(GOOD)


@pytest.mark.usefixtures("good_variable_cleared")
@pytest.mark.parametrize(
    ("malformed", "notice"),
    [(1, ONE_IGNORED), (2, "env file: 2 lines are not NAME=value and were ignored")],
    ids=["one-line", "two-lines"],
)
def test_ignored_lines_give_one_constant_notice_and_their_text_goes_nowhere(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
    malformed: int,
    notice: str,
) -> None:
    caplog.set_level(logging.DEBUG)

    load_env_file(_probe_file(tmp_path, malformed=malformed))

    out, err = capsys.readouterr()
    assert os.environ.get(GOOD) == "loaded"
    assert err == notice + "\n"
    assert out == ""
    assert MARKER not in caplog.text
    assert all(MARKER not in str(record.args) for record in caplog.records)


@pytest.mark.usefixtures("good_variable_cleared")
def test_a_clean_file_prints_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    caplog.set_level(logging.DEBUG)

    load_env_file(_probe_file(tmp_path, malformed=0))

    assert os.environ.get(GOOD) == "loaded"
    assert capsys.readouterr() == ("", "")


@pytest.mark.usefixtures("good_variable_cleared")
def test_a_closed_stderr_skips_the_notice_and_still_loads(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Python sets sys.stderr to None when fd 2 is closed at start-up.
    monkeypatch.setattr(sys, "stderr", None)

    load_env_file(_probe_file(tmp_path))

    assert os.environ.get(GOOD) == "loaded"
    assert capsys.readouterr().out == ""


def test_the_notice_is_constant_text_and_a_count() -> None:
    assert ignored_lines_notice(1) == ONE_IGNORED
    assert ignored_lines_notice(3) == "env file: 3 lines are not NAME=value and were ignored"


def _fresh_load(path: Path) -> subprocess.CompletedProcess[str]:
    script = (
        "import os, sys; from pathlib import Path; from config.envfile import load_env_file; "
        f"load_env_file(Path(sys.argv[1])); print(os.environ.get('{GOOD}'))"
    )
    return subprocess.run(
        [sys.executable, "-c", script, str(path)],
        cwd=BACKEND,
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_before_logging_is_configured_only_the_notice_reaches_stderr(tmp_path: Path) -> None:
    result = _fresh_load(_probe_file(tmp_path))

    assert result.returncode == 0, "the helper failed in a fresh process"
    assert result.stdout == "loaded\n"
    assert result.stderr == ONE_IGNORED + "\n"


def test_before_logging_is_configured_a_clean_file_prints_nothing(tmp_path: Path) -> None:
    result = _fresh_load(_probe_file(tmp_path, malformed=0))

    assert result.returncode == 0, "the helper failed in a fresh process"
    assert (result.stdout, result.stderr) == ("loaded\n", "")


def test_settings_read_the_env_file_only_through_the_quiet_helper() -> None:
    # Everything is stubbed: no file is checked, created or read.
    script = "\n".join(
        [
            "import pathlib, environ",
            "import config.envfile as envfile",
            "helper, direct = [], []",
            "envfile.load_env_file = lambda path: helper.append(path)",
            "environ.Env.read_env = lambda *args, **kwargs: direct.append(1)",
            "pathlib.Path.is_file = lambda self: True",
            "import config.settings as s",
            "print(len(helper), len(direct), all(p.parent == s.BASE_DIR for p in helper))",
        ]
    )

    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND,
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert result.returncode == 0, "settings failed to import with the helper stubbed"
    assert result.stdout.split() == ["1", "0", "True"]


class _Collect(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@pytest.fixture
def library_handler() -> Iterator[_Collect]:
    """A handler on the library's own logger, which a later setup could attach."""
    logger = logging.getLogger(LIBRARY_LOGGER)
    handler, level = _Collect(), logger.level
    logger.addHandler(handler)
    yield handler
    logger.removeHandler(handler)
    logger.setLevel(level)


def _bad_file(directory: Path) -> Path:
    path = directory / "bad.env"
    path.write_text(f"TomApi key = '{MARKER}'\n", encoding="utf-8")
    return path


@pytest.mark.usefixtures("good_variable_cleared")
def test_during_the_read_a_handler_on_the_library_logger_receives_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], library_handler: _Collect
) -> None:
    load_env_file(_probe_file(tmp_path))

    assert library_handler.records == []
    assert capsys.readouterr().err == ONE_IGNORED + "\n"


@pytest.mark.usefixtures("good_variable_cleared")
def test_after_the_helper_a_direct_read_with_root_at_debug_emits_nothing(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    load_env_file(_probe_file(tmp_path, malformed=0))
    caplog.set_level(logging.DEBUG)

    environ.Env.read_env(_bad_file(tmp_path))

    assert [r for r in caplog.records if r.name.startswith("environ")] == []
    assert MARKER not in caplog.text
    assert capsys.readouterr() == ("", "")


@pytest.mark.usefixtures("good_variable_cleared")
def test_after_the_helper_a_direct_read_with_the_library_logger_at_debug_emits_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], library_handler: _Collect
) -> None:
    load_env_file(_probe_file(tmp_path, malformed=0))
    logging.getLogger(LIBRARY_LOGGER).setLevel(logging.DEBUG)

    environ.Env.read_env(_bad_file(tmp_path))

    assert library_handler.records == []
    assert capsys.readouterr() == ("", "")


@pytest.mark.usefixtures("good_variable_cleared")
def test_two_calls_each_count_their_own_lines(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "first").mkdir()
    (tmp_path / "second").mkdir()

    load_env_file(_probe_file(tmp_path / "first", malformed=2))
    first = capsys.readouterr().err
    load_env_file(_probe_file(tmp_path / "second", malformed=1))
    second = capsys.readouterr().err

    assert first == "env file: 2 lines are not NAME=value and were ignored\n"
    assert second == ONE_IGNORED + "\n"


def test_before_logging_is_configured_a_later_direct_read_prints_nothing(tmp_path: Path) -> None:
    script = "\n".join(
        [
            "import logging, sys, environ",
            "from pathlib import Path",
            "from config.envfile import load_env_file",
            "load_env_file(Path(sys.argv[1]))",
            "logging.getLogger('environ.environ').setLevel(logging.DEBUG)",
            "environ.Env.read_env(Path(sys.argv[2]))",
        ]
    )

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            str(_probe_file(tmp_path, malformed=0)),
            str(_bad_file(tmp_path)),
        ],
        cwd=BACKEND,
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )

    assert result.returncode == 0, "the reads failed in a fresh process"
    assert (result.stdout, result.stderr) == ("", "")


@pytest.mark.usefixtures("good_variable_cleared", "library_handler")
def test_a_quieter_library_level_still_counts_and_is_restored(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    logging.getLogger(LIBRARY_LOGGER).setLevel(logging.ERROR)

    load_env_file(_probe_file(tmp_path))

    assert capsys.readouterr().err == ONE_IGNORED + "\n"
    assert logging.getLogger(LIBRARY_LOGGER).level == logging.ERROR


@pytest.mark.usefixtures("library_handler")
def test_the_library_level_is_restored_when_the_read_fails(tmp_path: Path) -> None:
    logging.getLogger(LIBRARY_LOGGER).setLevel(logging.ERROR)
    unreadable = tmp_path / "unreadable.env"
    unreadable.write_bytes(b"\xff\xfe not utf-8\n")

    with pytest.raises(UnicodeDecodeError):
        load_env_file(unreadable)

    assert logging.getLogger(LIBRARY_LOGGER).level == logging.ERROR
