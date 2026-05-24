from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal
from uuid import uuid4

PageGroup = Literal["exploration", "validation"]
PageTarget = Literal["current", "fresh", "page_id"]


@dataclass(frozen=True)
class BrowserPageInfo:
    page_id: str
    group: PageGroup
    label: str | None
    url: str
    title: str
    opener_page_id: str | None
    is_current: bool


@dataclass
class _ManagedPage:
    page_id: str
    group: PageGroup
    page: Any
    label: str | None = None
    opener_page_id: str | None = None


class BrowserSession:
    def __init__(
        self,
        *,
        headless: bool = False,
        browser_channel: str | None = "chrome",
        playwright_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._headless = headless
        self._browser_channel = browser_channel
        self._playwright_factory = playwright_factory
        self._playwright_manager: Any | None = None
        self._playwright: Any | None = None
        self._browser: Any | None = None
        self._context: Any | None = None
        self._pages: dict[str, _ManagedPage] = {}
        self._current_page_ids: dict[PageGroup, str | None] = {
            "exploration": None,
            "validation": None,
        }

    @property
    def is_open(self) -> bool:
        return self._context is not None

    async def aopen(self) -> None:
        if self._context is not None:
            return

        factory = self._playwright_factory
        if factory is None:
            from playwright.async_api import async_playwright

            factory = async_playwright

        self._playwright_manager = factory()
        self._playwright = await self._playwright_manager.start()
        launch_options: dict[str, Any] = {"headless": self._headless}
        if self._browser_channel is not None:
            launch_options["channel"] = self._browser_channel
        self._browser = await self._playwright.chromium.launch(**launch_options)
        self._context = await self._browser.new_context(accept_downloads=False)

    async def aclose(self) -> None:
        if self._context is not None:
            for managed_page in list(self._pages.values()):
                await self._close_playwright_page(managed_page.page)
            self._pages.clear()
            self._current_page_ids = {"exploration": None, "validation": None}
            await self._context.close()
            self._context = None

        if self._browser is not None:
            await self._browser.close()
            self._browser = None

        if self._playwright is not None and hasattr(self._playwright, "stop"):
            await self._playwright.stop()
        elif self._playwright_manager is not None:
            await self._playwright_manager.stop()

        self._playwright_manager = None
        self._playwright = None

    async def select_page(
        self,
        *,
        group: PageGroup,
        target: PageTarget = "current",
        page_id: str | None = None,
        url: str | None = None,
        label: str | None = None,
        opener_page_id: str | None = None,
    ) -> Any:
        await self.aopen()

        if target == "fresh":
            return await self.new_page(
                group=group,
                url=url,
                label=label,
                opener_page_id=opener_page_id,
            )

        if target == "page_id":
            if not page_id:
                raise ValueError("page_id is required when target is 'page_id'")
            return self.set_current_page(page_id)

        if target != "current":
            raise ValueError(f"Unsupported page target: {target}")

        current_page_id = self._current_page_ids[group]
        if current_page_id is not None and current_page_id in self._pages:
            managed_page = self._pages[current_page_id]
            if label is not None:
                managed_page.label = label
            if url:
                await managed_page.page.goto(url)
            return managed_page.page

        return await self.new_page(group=group, url=url, label=label)

    async def new_page(
        self,
        *,
        group: PageGroup,
        url: str | None = None,
        label: str | None = None,
        opener_page_id: str | None = None,
    ) -> Any:
        await self.aopen()
        if self._context is None:
            raise RuntimeError("Browser context is not open")

        page = await self._context.new_page()
        page_id = self._new_page_id()
        self._pages[page_id] = _ManagedPage(
            page_id=page_id,
            group=group,
            page=page,
            label=label,
            opener_page_id=opener_page_id,
        )
        self._current_page_ids[group] = page_id

        if url:
            await page.goto(url)

        return page

    def set_current_page(self, page_id: str) -> Any:
        managed_page = self._get_managed_page(page_id)
        self._current_page_ids[managed_page.group] = page_id
        return managed_page.page

    async def close_page(self, page_id: str) -> None:
        managed_page = self._get_managed_page(page_id)
        await self._close_playwright_page(managed_page.page)
        del self._pages[page_id]

        if self._current_page_ids[managed_page.group] == page_id:
            replacement = self._latest_page_id_for_group(managed_page.group)
            self._current_page_ids[managed_page.group] = replacement

    async def clear_group(self, group: PageGroup) -> None:
        page_ids = [
            page_id
            for page_id, managed_page in self._pages.items()
            if managed_page.group == group
        ]
        for page_id in page_ids:
            await self.close_page(page_id)
        self._current_page_ids[group] = None

    async def page_infos(self) -> list[BrowserPageInfo]:
        infos = []
        for managed_page in self._pages.values():
            infos.append(await self._page_info(managed_page))
        return infos

    def page_id_for(self, page: Any) -> str:
        for page_id, managed_page in self._pages.items():
            if managed_page.page is page:
                return page_id
        raise ValueError("Page is not managed by this BrowserSession")

    def _get_managed_page(self, page_id: str) -> _ManagedPage:
        try:
            return self._pages[page_id]
        except KeyError as exc:
            raise ValueError(f"Unknown page_id: {page_id}") from exc

    async def _page_info(self, managed_page: _ManagedPage) -> BrowserPageInfo:
        title = await managed_page.page.title()
        return BrowserPageInfo(
            page_id=managed_page.page_id,
            group=managed_page.group,
            label=managed_page.label,
            url=str(getattr(managed_page.page, "url", "")),
            title=title,
            opener_page_id=managed_page.opener_page_id,
            is_current=self._current_page_ids[managed_page.group] == managed_page.page_id,
        )

    def _latest_page_id_for_group(self, group: PageGroup) -> str | None:
        for page_id, managed_page in reversed(self._pages.items()):
            if managed_page.group == group:
                return page_id
        return None

    def _new_page_id(self) -> str:
        return f"page_{uuid4().hex[:12]}"

    async def _close_playwright_page(self, page: Any) -> None:
        if getattr(page, "is_closed", lambda: False)():
            return
        await page.close()
