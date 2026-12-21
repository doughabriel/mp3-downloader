"""Tests for cookie handling, admin auth and the updater scheduler."""

from app.cookies import CookieSource, cookie_source_for_mode
from app.admin import AdminAuth, _constant_time_equals


# --- cookies ----------------------------------------------------------------

def test_cookies_disabled_in_web_mode():
    src = cookie_source_for_mode(browser="edge", cookies_file="x.txt", mode="web")
    assert not src.enabled
    opts = {"quiet": True}
    assert src.apply(opts) == opts  # nothing injected


def test_cookies_enabled_in_local_mode():
    src = cookie_source_for_mode(browser="edge", cookies_file="", mode="local")
    assert src.enabled
    opts = src.apply({"quiet": True})
    assert opts["cookiesfrombrowser"] == ("edge",)


def test_cookies_file_in_desktop_mode():
    src = cookie_source_for_mode(browser="", cookies_file="C:/cookies.txt", mode="desktop")
    # The file need not exist for the source to be *configured*; the engine
    # will only actually read it at download time. But _validate drops missing
    # files, so use an existing one for the positive test.
    import tempfile, os
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(b"# Netscape HTTP Cookie File\n")
        p = f.name
    src2 = cookie_source_for_mode(browser="", cookies_file=p, mode="desktop")
    assert src2.enabled
    opts = src2.apply({})
    assert opts["cookiefile"] == p
    os.unlink(p)


def test_unknown_browser_is_dropped():
    src = cookie_source_for_mode(browser="notabrowser", cookies_file="", mode="local")
    assert not src.enabled


def test_summary_never_leaks_paths():
    src = cookie_source_for_mode(browser="edge", cookies_file="", mode="local")
    s = src.summary
    assert "edge" in s
    # No absolute path should appear in the summary.
    assert ":/" not in s and "\\" not in s


# --- admin ------------------------------------------------------------------

class _FakeSettings:
    def __init__(self, mode, pin):
        self.app_mode = mode
        self.admin_pin = pin

    @property
    def admin_auth_enabled(self):
        return self.app_mode in ("local", "desktop")


def test_admin_disabled_in_web_mode():
    auth = AdminAuth(_FakeSettings("web", "1234"))
    assert not auth.is_configured()
    assert not auth.verify_pin("1234")


def test_admin_requires_pin_when_enabled():
    auth = AdminAuth(_FakeSettings("local", "1234"))
    assert auth.is_configured()
    assert auth.verify_pin("1234")
    assert not auth.verify_pin("0000")


def test_admin_denied_when_no_pin():
    auth = AdminAuth(_FakeSettings("local", ""))
    assert not auth.is_configured()
    assert not auth.verify_pin("")


def test_constant_time_compare():
    assert _constant_time_equals("abc", "abc")
    assert not _constant_time_equals("abc", "xyz")
    assert not _constant_time_equals("", "")


def test_token_roundtrip():
    auth = AdminAuth(_FakeSettings("local", "1234"))
    token = auth.issue_token()
    assert token
    assert auth.verify_token(token)
    assert not auth.verify_token("bogus")


# --- updater ----------------------------------------------------------------

from app.updater import YtDlpUpdater


def test_updater_due_when_no_marker():
    import pathlib

    class S:
        ytdlp_auto_update = True
        ytdlp_update_check_hours = 24
        ytdlp_path = ""
        ffmpeg_path = ""

        def __init__(self):
            self.log_dir = pathlib.Path(__file__).parent / "tmp_updater_test"
            self.log_dir.mkdir(parents=True, exist_ok=True)
            # remove any marker so the check is due
            marker = self.log_dir / ".yt-dlp-update-check"
            if marker.exists():
                marker.unlink()

        def ensure_dirs(self):
            pass

    up = YtDlpUpdater(S())
    assert up.due_for_check() is True
    # after marking, it is no longer due
    up._mark_checked()
    assert up.due_for_check() is False
