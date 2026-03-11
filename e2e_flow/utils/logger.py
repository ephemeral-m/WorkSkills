"""
Logging utilities for e2e-flow framework.
"""

import sys
from datetime import datetime
from typing import Optional


class Logger:
    """Logger with verbosity control and formatting."""

    LEVELS = {
        "DEBUG": 0,
        "INFO": 1,
        "WARNING": 2,
        "ERROR": 3,
        "CRITICAL": 4,
    }

    def __init__(self, verbose: int = 0):
        """
        Initialize logger.

        Args:
            verbose: Verbosity level (0=normal, 1=verbose, 2=debug)
        """
        self.verbose = verbose
        self._indent = 0

    def _format_message(self, level: str, message: str) -> str:
        """Format a log message."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        indent = "  " * self._indent
        return f"[{timestamp}] [{level}] {indent}{message}"

    def debug(self, message: str) -> None:
        """Log debug message (only shown with verbose >= 2)."""
        if self.verbose >= 2:
            print(f"\033[36m{self._format_message('DEBUG', message)}\033[0m", file=sys.stderr)

    def info(self, message: str) -> None:
        """Log info message."""
        if self.verbose >= 0:
            print(f"\033[37m{self._format_message('INFO', message)}\033[0m")

    def warning(self, message: str) -> None:
        """Log warning message."""
        print(f"\033[33m{self._format_message('WARN', message)}\033[0m", file=sys.stderr)

    def error(self, message: str) -> None:
        """Log error message."""
        print(f"\033[31m{self._format_message('ERROR', message)}\033[0m", file=sys.stderr)

    def critical(self, message: str) -> None:
        """Log critical error message."""
        print(f"\033[35m{self._format_message('CRIT', message)}\033[0m", file=sys.stderr)

    def success(self, message: str) -> None:
        """Log success message."""
        print(f"\033[32m{self._format_message('OK', message)}\033[0m")

    def header(self, message: str) -> None:
        """Log header message with formatting."""
        line = "=" * 60
        print(f"\n\033[1;36m{line}\033[0m")
        print(f"\033[1;36m  {message}\033[0m")
        print(f"\033[1;36m{line}\033[0m\n")

    def step(self, name: str, description: str = "") -> None:
        """Log step execution."""
        msg = f"► {name}"
        if description:
            msg += f" - {description}"
        print(f"\033[34m{msg}\033[0m")

    def exception(self, message: str) -> None:
        """Log exception with traceback."""
        import traceback
        print(f"\033[31m{self._format_message('EXCEPTION', message)}\033[0m", file=sys.stderr)
        if self.verbose >= 1:
            traceback.print_exc()

    def indent(self) -> None:
        """Increase indentation level."""
        self._indent += 1

    def dedent(self) -> None:
        """Decrease indentation level."""
        if self._indent > 0:
            self._indent -= 1

    def command(self, cmd: str) -> None:
        """Log command being executed."""
        if self.verbose >= 1:
            print(f"\033[90m  $ {cmd}\033[0m")

    def output(self, output: str) -> None:
        """Log command output."""
        if self.verbose >= 1:
            for line in output.strip().split("\n"):
                print(f"\033[90m    {line}\033[0m")