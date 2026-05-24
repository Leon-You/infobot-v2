import json

from app.scrapers.store import save_playwright_scraper
from app.skills.registry import SkillRegistry
from app.tools.registry import load_builtin_tools


def test_save_playwright_scraper_writes_script_and_notes(tmp_path):
    saved = save_playwright_scraper(
        name="Example Product Price!",
        script="async def scrape(url):\n    return {'price': '$10'}",
        fields="price: current product price",
        url="https://example.com/products/1",
        preconditions="Close cookie banner if present.",
        validation_sample='{"price": "$10"}',
        limitations="Requires public product page.",
        output_dir=tmp_path,
    )

    assert saved.name == "example_product_price"
    assert saved.script_path.read_text(encoding="utf-8").endswith("\n")
    notes = saved.notes_path.read_text(encoding="utf-8")
    assert "# Example Product Price!" in notes
    assert "price: current product price" in notes
    assert "https://example.com/products/1" in notes
    assert '{"price": "$10"}' in notes


def test_save_playwright_scraper_tool_returns_saved_paths(tmp_path):
    tools = load_builtin_tools(SkillRegistry([]), scraper_dir=tmp_path)
    save_tool = next(tool for tool in tools if tool.name == "save_playwright_scraper")

    raw_response = save_tool.invoke(
        {
            "name": "Demo Scraper",
            "script": "def scrape():\n    return {}",
            "fields": "No fields.",
            "url": "https://example.com",
            "preconditions": "None.",
            "validation_sample": "{}",
        }
    )
    response = json.loads(raw_response)

    assert response["ok"] is True
    assert response["name"] == "demo_scraper"
    assert response["script_path"].endswith("demo_scraper.py")
    assert response["notes_path"].endswith("demo_scraper.md")
