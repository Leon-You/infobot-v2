import json

import pytest

from app.scrapers.drafts import NoValidatedScraperDraftError, ScraperDraftStore


def test_scraper_draft_store_saves_validation_script_result_and_meta(tmp_path):
    store = ScraperDraftStore(tmp_path)

    store.save_validation(
        script="result = {'price': '$10'}",
        response={"ok": True, "result": {"price": "$10"}, "error": None, "pages": []},
        url="https://example.com/products/1",
        label="validation_page",
        page_id="page_1",
    )

    assert store.script_path.read_text(encoding="utf-8") == "result = {'price': '$10'}\n"
    assert json.loads(store.result_path.read_text(encoding="utf-8")) == {"price": "$10"}
    meta = json.loads(store.meta_path.read_text(encoding="utf-8"))
    assert meta["ok"] is True
    assert meta["group"] == "validation"
    assert meta["url"] == "https://example.com/products/1"

    draft = store.load_validated()
    assert draft.result == {"price": "$10"}
    assert draft.script == "result = {'price': '$10'}\n"


def test_scraper_draft_store_rejects_failed_latest_validation(tmp_path):
    store = ScraperDraftStore(tmp_path)

    store.save_validation(
        script="raise ValueError('bad')",
        response={
            "ok": False,
            "result": None,
            "error": {"type": "ValueError", "message": "bad"},
            "pages": [],
        },
    )

    with pytest.raises(NoValidatedScraperDraftError):
        store.load_validated()
