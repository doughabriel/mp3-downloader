"""Unit tests for title cleaning and file-name sanitisation."""

from app.clean import clean_title, sanitize_filename
from app.media import MediaEngine


def test_clean_removes_official_markers():
    assert clean_title("Song (Official Video)") == "Song"
    assert clean_title("Song [Official Audio]") == "Song"
    assert clean_title("Song (Lyrics)") == "Song"
    assert clean_title("Song [4K]") == "Song"
    assert clean_title("Song [HD]") == "Song"
    assert clean_title("Song (Music Video)") == "Song"
    assert clean_title("Song (Live)") == "Song"
    assert clean_title("Song (Remastered)") == "Song"
    assert clean_title("Song (Explicit)") == "Song"


def test_clean_keeps_meaningful_title():
    # Nothing promotional -> unchanged.
    assert clean_title("Bohemian Rhapsody") == "Bohemian Rhapsody"
    # A meaningful parenthetical that is not a known promo marker stays.
    assert clean_title("Song (feat. Artist)") == "Song (feat. Artist)"


def test_clean_disabled_preserves_original():
    assert clean_title("Song (Official Video)", enabled=False) == "Song (Official Video)"


def test_clean_cleans_separators():
    assert clean_title("Song - (Official Video)") == "Song"


def test_clean_removes_pipe_trailers():
    assert clean_title("Puya - Striga (feat. Inna) | Videoclip Oficial") == "Puya - Striga (feat. Inna)"
    assert clean_title("Song | Music Video") == "Song"
    assert clean_title("Song | Official") == "Song"
    # Non-promotional pipe content is preserved.
    assert clean_title("Song | Acoustic Version") == "Song | Acoustic Version"


def test_clean_removes_emoji_but_keeps_diacritics():
    assert clean_title("Costel Biju 💣 Bum am aparut | Official Video") == "Costel Biju Bum am aparut"
    # Diacritics are preserved (no aggressive non-ASCII strip).
    assert clean_title("Cântec românesc (Live)") == "Cântec românesc"


def test_clean_removes_year_suffixed_tags():
    assert clean_title("Song [Official Video] 2022") == "Song"
    # A plain year without a promo tag is kept.
    assert clean_title("Song [2024]") == "Song [2024]"


def test_clean_dedups_artist():
    assert clean_title("Artist - Artist - Song (Official Audio)") == "Artist - Song"


def test_clean_removes_bass_boosted_and_4k():
    assert clean_title("Artist - Song (BASS BOOSTED)") == "Artist - Song"
    assert clean_title("Artist - Song [4K]") == "Artist - Song"


def test_clean_removes_video_oficial():
    assert clean_title("Tzanca Uraganu - Numele meu [video oficial]") == "Tzanca Uraganu - Numele meu"
    assert clean_title("Song [video oficial]") == "Song"
    assert clean_title("Song [VIDEO OFICIAL]") == "Song"


def test_clean_removes_emoji_and_variation_selector():
    assert clean_title("COSTEL BIJU Bum am aparut NEW LIVE 2022 Show Man 💿 🎛️") == "COSTEL BIJU Bum am aparut NEW LIVE 2022 Show Man"


def test_sanitize_forbidden_chars():
    assert sanitize_filename('a<b>c:d"e/f\\g|h?i*j') == "a b c d e f g h i j"


def test_sanitize_reserved_names():
    assert sanitize_filename("CON").startswith("_")
    assert sanitize_filename("NUL").startswith("_")
    assert sanitize_filename("AUX").startswith("_")


def test_sanitize_trailing_dots_and_spaces():
    assert sanitize_filename("Song...") == "Song"
    assert sanitize_filename("Song   ") == "Song"


def test_sanitize_length_limit():
    long = "x" * 300
    assert len(sanitize_filename(long)) <= 150


def test_sanitize_empty():
    assert sanitize_filename("") == "unknown"


def test_playlist_requeue_failed_tracks_allows_repeated_retry():
    """Repeated retries must work: failed tracks are reset to pending and the
    job reopens to 'running' on every requeue, not only the first time."""
    from app.media import PlaylistJob, Track

    pjob = PlaylistJob("pl-test", "https://youtube.com/playlist?list=PL", "192", True, "Test")
    t1 = Track(key="t1", video_id="v1", index=1, url="https://youtu.be/v1", title="Song 1")
    t2 = Track(key="t2", video_id="v2", index=2, url="https://youtu.be/v2", title="Song 2")
    t1.state = "error"
    t1.error_code = "download_failed"
    t2.state = "error"
    t2.error_code = "download_failed"
    pjob.update_track(t1)
    pjob.update_track(t2)
    pjob.state = "error"

    # First retry: both errored tracks go back to pending, job reopens.
    retried = MediaEngine.requeue_failed_tracks(None, pjob)
    assert retried == 2
    assert pjob.state == "running"
    assert pjob.tracks["t1"].state == "pending"
    assert pjob.tracks["t2"].state == "pending"
    assert pjob.tracks["t1"].error_code is None
    assert pjob.tracks["t2"].error_code is None

    # Simulate failure again and retry a second time: backend must allow it.
    pjob.tracks["t1"].state = "error"
    pjob.tracks["t1"].error_code = "download_failed"
    retried = MediaEngine.requeue_failed_tracks(None, pjob)
    assert retried == 1
    assert pjob.state == "running"
    assert pjob.tracks["t1"].state == "pending"
    assert pjob.tracks["t2"].state == "pending"  # untouched, still pending from before

