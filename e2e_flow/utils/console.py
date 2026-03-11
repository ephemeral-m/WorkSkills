"""
Console utilities for e2e-flow framework.
Provides pretty output formatting for terminal.
Windows-compatible (ASCII fallback for encoding issues).
"""

import json
import sys
import os
from typing import Any, Dict, List, Optional, Union


def _supports_unicode() -> bool:
    """Check if terminal supports Unicode."""
    try:
        # Check Windows console code page
        if sys.platform == 'win32':
            try:
                import ctypes
                kernel32 = ctypes.windll.kernel32
                code_page = kernel32.GetConsoleOutputCP()
                # UTF-8 code page is 65001
                if code_page == 65001:
                    return True
                # Default Windows code pages don't support these characters
                return False
            except:
                return False
        return True
    except:
        return False


# Use ASCII-safe characters on Windows
_UNICODE = _supports_unicode()

# Icons based on Unicode support
if _UNICODE:
    ICON_OK = "[OK]"
    ICON_FAIL = "[FAIL]"
    ICON_WARN = "[WARN]"
    ICON_INFO = "[*]"
    ICON_BULLET = "-"
    ICON_DASH = "-"
else:
    ICON_OK = "[OK]"
    ICON_FAIL = "[FAIL]"
    ICON_WARN = "[WARN]"
    ICON_INFO = "[*]"
    ICON_BULLET = "-"
    ICON_DASH = "-"


class Console:
    """Console output formatter with colors and styling."""

    # ANSI color codes
    COLORS = {
        "reset": "\033[0m",
        "bold": "\033[1m",
        "dim": "\033[2m",
        "red": "\033[31m",
        "green": "\033[32m",
        "yellow": "\033[33m",
        "blue": "\033[34m",
        "magenta": "\033[35m",
        "cyan": "\033[36m",
        "white": "\033[37m",
        "bright_black": "\033[90m",
    }

    # Disable colors on Windows if needed
    _USE_COLORS = True

    @classmethod
    def _colorize(cls, text: str, color: str) -> str:
        """Apply color to text."""
        if not cls._USE_COLORS:
            return text
        return f"{cls.COLORS.get(color, '')}{text}{cls.COLORS['reset']}"

    @classmethod
    def success(cls, message: str) -> None:
        """Print success message."""
        icon = cls._colorize(ICON_OK, "green")
        print(f"{icon} {message}")

    @classmethod
    def error(cls, message: str) -> None:
        """Print error message."""
        icon = cls._colorize(ICON_FAIL, "red")
        print(f"{icon} {cls._colorize(message, 'red')}", file=sys.stderr)

    @classmethod
    def warning(cls, message: str) -> None:
        """Print warning message."""
        icon = cls._colorize(ICON_WARN, "yellow")
        print(f"{icon} {cls._colorize(message, 'yellow')}")

    @classmethod
    def info(cls, message: str) -> None:
        """Print info message."""
        icon = cls._colorize(ICON_INFO, "blue")
        print(f"{icon} {message}")

    @classmethod
    def header(cls, message: str) -> None:
        """Print header with formatting."""
        line = ICON_DASH * 60
        print(f"\n{cls._colorize(line, 'cyan')}")
        print(f"  {cls._colorize(message, 'bold')}")
        print(f"{cls._colorize(line, 'cyan')}\n")

    @classmethod
    def subheader(cls, message: str) -> None:
        """Print subheader."""
        print(f"\n{cls._colorize(message, 'bold')}")

    @classmethod
    def item(cls, key: str, value: Any, indent: int = 0) -> None:
        """Print key-value item."""
        prefix = "  " * indent
        key_str = cls._colorize(key, "cyan")
        print(f"{prefix}{key_str}: {value}")

    @classmethod
    def list(cls, items: List[str], indent: int = 0) -> None:
        """Print list of items."""
        prefix = "  " * indent
        for item in items:
            print(f"{prefix}{ICON_BULLET} {item}")

    @classmethod
    def table(cls, headers: List[str], rows: List[List[str]]) -> None:
        """Print table."""
        # Calculate column widths
        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                if i < len(widths):
                    widths[i] = max(widths[i], len(cell))

        # Print header
        header_row = "  ".join(h.ljust(w) for h, w in zip(headers, widths))
        print(cls._colorize(header_row, "bold"))
        print(cls._colorize("  ".join(ICON_DASH * w for w in widths), "dim"))

        # Print rows
        for row in rows:
            row_str = "  ".join(cell.ljust(w) for cell, w in zip(row, widths))
            print(row_str)

    @classmethod
    def json_output(cls, data: Union[Dict, List], indent: int = 2) -> None:
        """Print JSON with syntax highlighting."""
        output = json.dumps(data, indent=indent, ensure_ascii=False)
        for line in output.split("\n"):
            # Simple syntax highlighting
            line = line.replace(": ", cls._colorize(": ", "dim"))
            print(cls._colorize(line, "cyan"))

    @classmethod
    def progress(cls, current: int, total: int, message: str = "") -> None:
        """Print progress indicator."""
        percent = (current / total) * 100 if total > 0 else 0
        bar_length = 30
        filled = int(bar_length * current / total) if total > 0 else 0
        bar = cls._colorize("#" * filled, "green") + cls._colorize("-" * (bar_length - filled), "dim")
        print(f"\r  [{bar}] {percent:.0f}% {message}", end="", flush=True)

    @classmethod
    def clear_line(cls) -> None:
        """Clear current line."""
        print("\r" + " " * 80 + "\r", end="")

    @classmethod
    def step(cls, name: str, description: str = "") -> None:
        """Print step message."""
        msg = f">> {name}"
        if description:
            msg += f" - {description}"
        print(cls._colorize(msg, "blue"))