"""Reference-data invariants (SPEC sections 2 and 3).

These are cheap guards against the two static tables drifting apart: if someone
adds a language to SUPPORTED_LANGUAGES but forgets its vote_count floor, the deck
builder would hit a KeyError (or worse, a silent default) at runtime. A failing
test here is far easier to read than that.
"""

from __future__ import annotations

from app.config import SUPPORTED_LANGUAGES, VOTE_COUNT_FLOORS


def test_every_supported_language_has_a_vote_floor():
    """Each language we offer must have a floor, and we must not carry a floor
    for a language that is not offered."""
    assert set(VOTE_COUNT_FLOORS) == set(SUPPORTED_LANGUAGES)


def test_english_has_the_strictest_floor():
    """A sanity check on the SPEC 3 intent: English cinema clears high vote
    counts, so its floor is the maximum; regional floors are deliberately lower."""
    assert VOTE_COUNT_FLOORS["en"] == max(VOTE_COUNT_FLOORS.values())
