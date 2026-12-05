"""API tests for the reference-data endpoints (SPEC 2, 7)."""

from __future__ import annotations

from tests.conftest import FakeTMDB


def test_languages_lists_all_supported_in_order(make_api):
    client = make_api(FakeTMDB())
    langs = client.get("/languages").json()

    assert len(langs) == 15  # the SPEC 2 fixed list
    assert langs[0] == {"code": "en", "name": "English"}  # order preserved
    codes = [entry["code"] for entry in langs]
    assert "gu" in codes and "pa" in codes  # regional languages present
