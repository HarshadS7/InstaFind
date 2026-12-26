"""Shared access to PDFium, which crashes if two threads use it at once, even on two files."""

from __future__ import annotations

import threading

LOCK = threading.RLock()
"""Hold this around every PDFium call. Release it between pages, so a long read never makes
the user wait for a thumbnail."""
