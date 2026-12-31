"""SOP / Crew 共享的控制台与命令行辅助。"""

from __future__ import annotations

import sys


def configure_stdio() -> None:
    """Windows 控制台默认 GBK，统一切换为 UTF-8 输出，避免中文乱码。"""
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.reconfigure(encoding="utf-8")
            except (AttributeError, OSError, ValueError):
                pass
