"""Unit tests for _pick_trailer_key -- the trailer selection used by detail().

No network: _pick_trailer_key is a pure function over TMDB's videos list.
"""

from app.tmdb import _pick_trailer_key


def _video(key, *, site="YouTube", type="Trailer", official=True):
    return {"key": key, "site": site, "type": type, "official": official}


def test_returns_a_youtube_trailer_key():
    assert _pick_trailer_key([_video("abc123")]) == "abc123"


def test_no_videos_is_none():
    assert _pick_trailer_key([]) is None


def test_non_youtube_video_is_ignored():
    # The frontend only knows how to link YouTube keys.
    assert _pick_trailer_key([_video("v1", site="Vimeo")]) is None
