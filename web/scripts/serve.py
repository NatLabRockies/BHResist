"""Serve a directory with JavaScript and WebAssembly MIME types that do not depend on the OS registry."""

import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from os import PathLike
from os.path import splitext

TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm"}


class Handler(SimpleHTTPRequestHandler):
    """Windows can map .js and .mjs to text/plain, which browsers refuse for module workers."""

    def guess_type(self, path: str | PathLike[str]) -> str:
        """Prefer fixed types for the files the worker loads."""
        return TYPES.get(splitext(path)[1].lower()) or super().guess_type(path)


def main(port: int, directory: str) -> None:
    """Serve directory on 127.0.0.1 until interrupted."""
    with ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=directory)) as server:
        server.serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2])
