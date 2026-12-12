#!/usr/bin/env python3
# Copyright 2026 The Drasi Authors.
# Licensed under the Apache License, Version 2.0.
"""Serve the live results page for an SSE reaction's outputs.

The page (scripts/viewer/) reads the reaction's snapshot of each output and
then its event stream; the reaction must allow the page's origin in its
`corsAllowedOrigins`. Tutorial helpers call serve(), which blocks until Ctrl+C,
or start(), which serves from a background thread.
"""

import functools
import http.server
from pathlib import Path
import threading
import urllib.parse

DIRECTORY = Path(__file__).resolve().parent / "viewer"


def origin(port):
    return f"http://127.0.0.1:{int(port)}"


def page_url(port, sse_origin, outputs, title):
    query = urllib.parse.urlencode({"sse": sse_origin, "outputs": ",".join(outputs), "title": title})
    return f"{origin(port)}/?{query}"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def start(port, sse_origin, outputs, title):
    """Serve the page from a background thread; returns the server (call shutdown())."""
    handler = functools.partial(_Quiet, directory=str(DIRECTORY))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", int(port)), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Open {page_url(port, sse_origin, outputs, title)}", flush=True)
    return server


def serve(port, sse_origin, outputs, title):
    """Serve the page until Ctrl+C."""
    server = start(port, sse_origin, outputs, title)
    print("Ctrl+C stops the page server.", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
