"""Windows-only environment limits, reported as skips instead of failures.

* WinError 1314: creating symlinks needs Developer Mode or admin.
* WinError 4551: an Application Control policy blocks an executable (the sh /
  git-annex / datalad shims on some managed machines).
* WinError 193: a #! shell script run directly (Windows needs sh to start it).
* `git annex` installed but not runnable (same policy, seen as exit status 1).

With the limitation lifted the tests run normally. Done on the report (not
around the test body) so it also covers unittest.TestCase tests.
"""

import functools
import subprocess

import pytest

_REASONS = {
    "WinError 1314": "creating symlinks needs Windows Developer Mode or admin",
    "WinError 4551": "an executable is blocked by this machine's Application Control policy",
    "WinError 193": "a #!/bin/sh test fixture cannot be executed directly on Windows",
}


@functools.cache
def _annex_works() -> bool:
    try:
        return subprocess.run(["git", "annex", "version"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _environment_reason(exc: BaseException) -> str | None:
    text = str(exc)
    for marker, reason in _REASONS.items():
        if marker in text:
            return reason
    if isinstance(exc, subprocess.CalledProcessError) and "annex" in str(exc.cmd) and not _annex_works():
        return "git-annex is installed but not runnable here"
    return None


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if report.failed and call.excinfo is not None:
        reason = _environment_reason(call.excinfo.value)
        if reason:
            report.outcome = "skipped"
            report.longrepr = (str(item.path), item.location[1] or 0, f"Skipped: {reason}")
    return report


@pytest.fixture(autouse=True)
def _no_user_app_settings(monkeypatch, tmp_path_factory):
    """A test must not read the developer's own Studio settings (their global library folder, for one): the
    settings folder is an empty one. Only the settings location is moved, not HOME (git and DataLad read it)."""
    import shutil
    import sys

    import src.config  # noqa: F401  (make sure the module is loaded)

    empty = tmp_path_factory.getbasetemp() / "no_user_settings"
    # An empty settings file there: without one the app falls back to the checkout's own app/prism_studio_settings.json.
    empty.mkdir(parents=True, exist_ok=True)
    (empty / src.config.APP_SETTINGS_FILENAME).write_text("{}", encoding="utf-8")
    for module in list(sys.modules.values()):
        if getattr(module, "__name__", "").endswith("config") and hasattr(module, "_get_user_app_settings_dir"):
            monkeypatch.setattr(module, "_get_user_app_settings_dir", lambda: empty)
    # The recent-projects list too, whichever module imported its path function by name (pytest temp folders
    # once ended up in the developer's real list).
    for module in list(sys.modules.values()):
        for name in ("recent_projects_file", "_recent_projects_file"):
            if getattr(module, "__name__", "").startswith(("src.", "tests.")) and hasattr(module, name):
                monkeypatch.setattr(module, name, lambda: empty / "prism_recent_projects.json")
    yield
    shutil.rmtree(empty, ignore_errors=True)  # a test that saved settings must not leave them for the next one


@pytest.fixture(autouse=True)
def _no_specification_fetch(monkeypatch, tmp_path_factory):
    """No test downloads a specification release or reads the developer's cache of them."""
    monkeypatch.setenv("PRISM_SPEC_AUTOFETCH", "0")
    monkeypatch.setenv("PRISM_SPEC_CACHE", str(tmp_path_factory.mktemp("spec_cache")))


@pytest.fixture
def make_edf():
    """Factory building a minimal valid EDF by hand.

    make_edf(path, {label: (physical_samples, rate_hz)}, pmin=-100, pmax=100,
    dmin=-32768, dmax=32767, duration=1.0) -> path. Samples are encoded to
    int16 with the EDF physical/digital mapping; length must be a whole number
    of records for every channel.
    """
    import numpy as np

    def _make(path, channels, *, pmin=-100.0, pmax=100.0, dmin=-32768, dmax=32767, duration=1.0):
        labels = list(channels)
        spr = [int(round(rate * duration)) for _, rate in channels.values()]
        n_rec = len(channels[labels[0]][0]) // spr[0]
        ns = len(labels)

        def f(v, n):
            return str(v).ljust(n)[:n].encode("ascii")

        head = (
            f("0", 8) + f("X X X X", 80) + f("Startdate X X X X", 80) + f("01.01.20", 8)
            + f("00.00.00", 8) + f(256 * (ns + 1), 8) + f("", 44) + f(n_rec, 8)
            + f(duration, 8) + f(ns, 4)
        )
        sig = b"".join(f(l, 16) for l in labels) + f("", 80 * ns) + f("uV", 8 * ns)
        sig += b"".join(f(pmin, 8) for _ in labels) + b"".join(f(pmax, 8) for _ in labels)
        sig += b"".join(f(dmin, 8) for _ in labels) + b"".join(f(dmax, 8) for _ in labels)
        sig += f("", 80 * ns) + b"".join(f(s, 8) for s in spr) + f("", 32 * ns)
        digital = [
            np.round((np.asarray(channels[l][0], float) - pmin) * (dmax - dmin) / (pmax - pmin) + dmin)
            .astype("<i2").reshape(n_rec, s)
            for l, s in zip(labels, spr)
        ]
        data = np.concatenate(digital, axis=1).tobytes()
        path.write_bytes(head + sig + data)
        return path

    return _make
