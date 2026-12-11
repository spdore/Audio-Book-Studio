"""Desktop host contract: listen on loopback, emit one URL, never open a browser."""
from __future__ import annotations

import argparse
import os
import sys
import threading
from pathlib import Path


def prepare_tools():
    """Frozen apps must not leak private bundled libraries to external FFmpeg."""
    if getattr(sys, "frozen", False):
        if os.name == "nt":
            import ctypes
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        elif sys.platform.startswith("linux"):
            original = os.environ.get("LD_LIBRARY_PATH_ORIG")
            if original is not None:
                os.environ["LD_LIBRARY_PATH"] = original
            else:
                os.environ.pop("LD_LIBRARY_PATH", None)
    # GUI app PATH on macOS usually omits both Homebrew locations. Only the
    # explicitly configured, absolute tools directory may override system PATH.
    supplied = os.environ.get("AUDIOBOOK_FFMPEG_DIR")
    prefix = []
    if supplied:
        p = Path(supplied)
        if not p.is_absolute() or not p.is_dir():
            raise ValueError("AUDIOBOOK_FFMPEG_DIR must point to an existing absolute directory")
        prefix.append(str(p))
    extra = ["/opt/homebrew/bin", "/usr/local/bin"] if sys.platform == "darwin" else []
    system_path = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p and os.path.isabs(p)]
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys(prefix + system_path + extra))


def main():
    # Set before importing any optional speech package: transitive native
    # runtimes may initialize telemetry on import, even for local inference.
    os.environ["ORT_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    from .server import serve
    parser = argparse.ArgumentParser(description="Audio Book Studio desktop engine")
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true", help="accepted for CLI compatibility")
    args = parser.parse_args()
    if not args.data.is_absolute():
        parser.error("--data must be an absolute directory")
    prepare_tools()
    with serve(args.data, args.port) as server:
        if os.environ.get("STUDIO_DESKTOP_PARENT_PIPE") == "1":
            # EOF means the host closed or crashed. Do not orphan the listening
            # service even when a self-extracting bootloader adds a child process.
            def watch_parent():
                try:
                    while sys.stdin.buffer.read(1):
                        pass
                finally:
                    server.shutdown()
            threading.Thread(target=watch_parent, daemon=True).start()
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever(poll_interval=0.10)
        except KeyboardInterrupt:
            pass
        finally:
            with server.studio.lock:
                for signal in server.studio.cancelled.values():
                    signal.set()
            server.studio.pool.shutdown(wait=True, cancel_futures=True)
