import asyncio

import pytest

from app.browser.session import BrowserSession


class FakePage:
    def __init__(self, index: int) -> None:
        self.index = index
        self.url = "about:blank"
        self.closed = False

    async def goto(self, url: str) -> None:
        self.url = url

    async def title(self) -> str:
        return f"title-{self.index}"

    def is_closed(self) -> bool:
        return self.closed

    async def close(self) -> None:
        self.closed = True


class FakeContext:
    def __init__(self) -> None:
        self.pages = []
        self.closed = False

    async def new_page(self) -> FakePage:
        page = FakePage(len(self.pages) + 1)
        self.pages.append(page)
        return page

    async def close(self) -> None:
        self.closed = True


class FakeBrowser:
    def __init__(self) -> None:
        self.context = FakeContext()
        self.closed = False

    async def new_context(self, **kwargs):
        self.new_context_kwargs = kwargs
        return self.context

    async def close(self) -> None:
        self.closed = True


class FakeChromium:
    def __init__(self, browser: FakeBrowser) -> None:
        self.browser = browser
        self.launch_kwargs = None

    async def launch(self, **kwargs):
        self.launch_kwargs = kwargs
        return self.browser


class FakePlaywright:
    def __init__(self) -> None:
        self.browser = FakeBrowser()
        self.chromium = FakeChromium(self.browser)


class FakePlaywrightManager:
    def __init__(self) -> None:
        self.playwright = FakePlaywright()
        self.started = False
        self.stopped = False

    async def start(self):
        self.started = True
        return self.playwright

    async def stop(self):
        self.stopped = True


def make_session():
    manager = FakePlaywrightManager()
    session = BrowserSession(playwright_factory=lambda: manager)
    return session, manager


async def _test_select_page_creates_and_reuses_current_page():
    session, manager = make_session()

    first_page = await session.select_page(
        group="exploration",
        target="current",
        url="https://example.com/list",
        label="list",
    )
    second_page = await session.select_page(group="exploration", target="current")
    infos = await session.page_infos()

    assert first_page is second_page
    assert first_page.url == "https://example.com/list"
    assert len(infos) == 1
    assert infos[0].group == "exploration"
    assert infos[0].label == "list"
    assert infos[0].is_current is True
    assert manager.playwright.chromium.launch_kwargs == {
        "channel": "chrome",
        "headless": False,
    }
    assert manager.playwright.browser.new_context_kwargs == {"accept_downloads": False}


def test_select_page_creates_and_reuses_current_page():
    asyncio.run(_test_select_page_creates_and_reuses_current_page())


async def _test_fresh_pages_update_only_their_group_current_page():
    session, _manager = make_session()

    exploration_page = await session.select_page(
        group="exploration",
        target="fresh",
        url="https://example.com/a",
        label="a",
    )
    validation_page = await session.select_page(
        group="validation",
        target="fresh",
        url="https://example.com/check",
        label="check",
    )
    second_exploration_page = await session.select_page(
        group="exploration",
        target="fresh",
        url="https://example.com/b",
        label="b",
    )
    infos = await session.page_infos()

    assert exploration_page is not second_exploration_page
    assert validation_page is not second_exploration_page
    assert [
        (info.group, info.label, info.is_current)
        for info in infos
    ] == [
        ("exploration", "a", False),
        ("validation", "check", True),
        ("exploration", "b", True),
    ]


def test_fresh_pages_update_only_their_group_current_page():
    asyncio.run(_test_fresh_pages_update_only_their_group_current_page())


async def _test_page_id_target_switches_current_page():
    session, _manager = make_session()

    first_page = await session.select_page(group="exploration", target="fresh", label="a")
    await session.select_page(group="exploration", target="fresh", label="b")
    first_page_id = session.page_id_for(first_page)

    selected_page = await session.select_page(
        group="exploration",
        target="page_id",
        page_id=first_page_id,
    )
    infos = await session.page_infos()

    assert selected_page is first_page
    assert [
        (info.label, info.is_current)
        for info in infos
        if info.group == "exploration"
    ] == [("a", True), ("b", False)]


def test_page_id_target_switches_current_page():
    asyncio.run(_test_page_id_target_switches_current_page())


async def _test_close_current_page_falls_back_to_latest_page_in_group():
    session, _manager = make_session()

    first_page = await session.select_page(group="exploration", target="fresh", label="a")
    second_page = await session.select_page(group="exploration", target="fresh", label="b")
    second_page_id = session.page_id_for(second_page)

    await session.close_page(second_page_id)
    infos = await session.page_infos()

    assert second_page.closed is True
    assert [(info.page_id, info.is_current) for info in infos] == [
        (session.page_id_for(first_page), True)
    ]


def test_close_current_page_falls_back_to_latest_page_in_group():
    asyncio.run(_test_close_current_page_falls_back_to_latest_page_in_group())


async def _test_clear_group_closes_only_that_group():
    session, _manager = make_session()

    exploration_page = await session.select_page(group="exploration", target="fresh")
    validation_page = await session.select_page(group="validation", target="fresh")

    await session.clear_group("validation")
    infos = await session.page_infos()

    assert validation_page.closed is True
    assert exploration_page.closed is False
    assert [(info.group, info.is_current) for info in infos] == [("exploration", True)]


def test_clear_group_closes_only_that_group():
    asyncio.run(_test_clear_group_closes_only_that_group())


async def _test_unknown_page_id_raises_value_error():
    session, _manager = make_session()

    with pytest.raises(ValueError, match="Unknown page_id"):
        await session.select_page(
            group="exploration",
            target="page_id",
            page_id="missing",
        )


def test_unknown_page_id_raises_value_error():
    asyncio.run(_test_unknown_page_id_raises_value_error())


async def _test_close_session_closes_pages_context_browser_and_playwright():
    session, manager = make_session()

    page = await session.select_page(group="exploration", target="fresh")
    await session.aclose()

    assert page.closed is True
    assert manager.playwright.browser.context.closed is True
    assert manager.playwright.browser.closed is True
    assert manager.stopped is True
    assert await session.page_infos() == []


def test_close_session_closes_pages_context_browser_and_playwright():
    asyncio.run(_test_close_session_closes_pages_context_browser_and_playwright())
