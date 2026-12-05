"""The V1 tool set."""
from __future__ import annotations

from typing import Dict

from .base import CHANGES, READS, Tool, ToolContext, ToolError
from .browser import BROWSER_CHOOSE, BROWSER_CLICK, BROWSER_OPEN, BROWSER_READ, BROWSER_TYPE
from .delegate import DELEGATE
from .documents import READ_DOCUMENT, SEARCH_DOCUMENTS
from .files import EDIT_FILE, FIND_TEXT, READ_FILE, WRITE_FILE
from .memory import FORGET, RECALL, REMEMBER
from .message import SEND_MESSAGE
from .render import RENDER_PAGE
from .shell import RUN_SHELL
from .skills import SAVE_SKILL, USE_SKILL
from .web import FETCH_PAGE, WEB_SEARCH

ALL_TOOLS = [READ_FILE, FIND_TEXT, WRITE_FILE, EDIT_FILE, WEB_SEARCH, FETCH_PAGE, RUN_SHELL, REMEMBER, RECALL, FORGET, SEARCH_DOCUMENTS, READ_DOCUMENT,
             USE_SKILL, SAVE_SKILL, RENDER_PAGE, SEND_MESSAGE, DELEGATE,
             BROWSER_OPEN, BROWSER_READ, BROWSER_CLICK, BROWSER_TYPE, BROWSER_CHOOSE]


def tool_map() -> Dict[str, Tool]:
    return {t.name: t for t in ALL_TOOLS}


__all__ = ["ALL_TOOLS", "tool_map", "Tool", "ToolContext", "ToolError", "READS", "CHANGES"]
