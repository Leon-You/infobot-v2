from __future__ import annotations

import ast
import asyncio
import json
import textwrap
import traceback
from typing import Any

from app.browser.session import BrowserSession, PageGroup, PageTarget

DEFAULT_TIMEOUT_MS = 10_000
DEFAULT_MAX_PAYLOAD_CHARS = 20_000

_BLOCKED_NAMES = {
    "__builtins__",
    "__import__",
    "compile",
    "eval",
    "exec",
    "globals",
    "locals",
    "open",
}
_BLOCKED_IMPORTS = {
    "asyncio",
    "builtins",
    "importlib",
    "io",
    "multiprocessing",
    "os",
    "pathlib",
    "socket",
    "subprocess",
    "sys",
    "threading",
}
_SAFE_BUILTINS = {
    "False": False,
    "None": None,
    "True": True,
    "all": all,
    "any": any,
    "bool": bool,
    "dict": dict,
    "enumerate": enumerate,
    "float": float,
    "int": int,
    "isinstance": isinstance,
    "len": len,
    "list": list,
    "locals": locals,
    "max": max,
    "min": min,
    "range": range,
    "round": round,
    "set": set,
    "sorted": sorted,
    "str": str,
    "sum": sum,
    "tuple": tuple,
}


class UnsafePlaywrightScriptError(ValueError):
    pass


async def run_playwright_script(
    *,
    browser_session: BrowserSession,
    script: str,
    group: PageGroup = "exploration",
    target: PageTarget = "current",
    page_id: str | None = None,
    url: str | None = None,
    label: str | None = None,
    reset_validation_group: bool = False,
    timeout_ms: int = DEFAULT_TIMEOUT_MS,
    max_payload_chars: int = DEFAULT_MAX_PAYLOAD_CHARS,
) -> dict[str, Any]:
    timeout_seconds = max(timeout_ms, 1) / 1000

    try:
        _validate_playwright_script(script)
        if reset_validation_group:
            if group != "validation":
                raise ValueError("reset_validation_group can only be used with validation group")
            await browser_session.clear_group("validation")
        page = await browser_session.select_page(
            group=group,
            target=target,
            page_id=page_id,
            url=url,
            label=label,
        )
        result = await asyncio.wait_for(
            _execute_playwright_script(script, page),
            timeout=timeout_seconds,
        )
        ok = True
        error = None
    except Exception as exc:
        result = None
        ok = False
        error = {
            "type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(limit=3),
        }

    page_infos = [info.__dict__ for info in await browser_session.page_infos()]
    response = {
        "ok": ok,
        "result": result,
        "error": error,
        "pages": page_infos,
    }
    return _truncate_payload(response, max_payload_chars)


def _validate_playwright_script(script: str) -> None:
    try:
        tree = ast.parse(script, mode="exec")
    except SyntaxError as exc:
        raise UnsafePlaywrightScriptError(f"Invalid Playwright script syntax: {exc}") from exc

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            _validate_import_node(node)
        elif isinstance(node, ast.Name) and node.id in _BLOCKED_NAMES:
            raise UnsafePlaywrightScriptError(f"Use of '{node.id}' is not allowed")
        elif isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise UnsafePlaywrightScriptError("Dunder attribute access is not allowed")


def _validate_import_node(node: ast.Import | ast.ImportFrom) -> None:
    if isinstance(node, ast.Import):
        module_names = [alias.name for alias in node.names]
    else:
        module_names = [node.module or ""]

    for module_name in module_names:
        root_name = module_name.split(".", 1)[0]
        if root_name in _BLOCKED_IMPORTS:
            raise UnsafePlaywrightScriptError(f"Import of '{root_name}' is not allowed")

    raise UnsafePlaywrightScriptError("Imports are not allowed in Playwright scripts yet")


async def _execute_playwright_script(script: str, page: Any) -> Any:
    function_source = "async def __playwright_script(page):\n"
    function_source += textwrap.indent(script, "    ")
    function_source += "\n    return locals().get('result')\n"

    globals_dict = {"__builtins__": _SAFE_BUILTINS}
    locals_dict: dict[str, Any] = {}
    exec(function_source, globals_dict, locals_dict)
    return await locals_dict["__playwright_script"](page)


def _truncate_payload(payload: dict[str, Any], max_payload_chars: int) -> dict[str, Any]:
    serialized = json.dumps(payload, ensure_ascii=False, default=str)
    if len(serialized) <= max_payload_chars:
        return payload

    truncated = serialized[: max(max_payload_chars, 0)]
    return {
        "ok": payload["ok"],
        "result": None,
        "error": payload["error"],
        "pages": payload["pages"],
        "truncated": True,
        "payload_preview": truncated,
    }
