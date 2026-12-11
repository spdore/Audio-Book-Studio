"""Build a native installer on its target OS; no remote jobs, publishing or signing setup."""
import argparse
import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys

from build_engine import ROOT, OUT, native_target

DESKTOP = ROOT / "desktop"


def commands(target, python):
    if target.endswith("apple-darwin"):
        bundle, suffix = "dmg", ""
    elif target == "x86_64-pc-windows-msvc":
        bundle, suffix = "nsis", ".exe"
    else:
        raise ValueError("Installers must be built on macOS or Windows. For a Linux engine smoke test use build_engine.py.")
    return [([python, "desktop/scripts/build_engine.py", "--target", target], ROOT),
            ([python, "desktop/scripts/verify_engine.py", str(OUT / ("studio-engine-" + target + suffix))], ROOT),
            (["cargo", "tauri", "build", "--target", target, "--bundles", bundle], DESKTOP)]


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--show-plan", choices=["aarch64-apple-darwin", "x86_64-apple-darwin", "x86_64-pc-windows-msvc"],
                     help="print another OS's commands without building or relabeling any binary")
    args = arg.parse_args()
    target = args.show_plan or native_target(platform.system(), platform.machine())
    try:
        plan = commands(target, sys.executable)
    except ValueError as e:
        arg.error(str(e))
    for cmd, cwd in plan:
        print(f"[{cwd}] {shlex.join(cmd)}", flush=True)
    if args.show_plan:
        return
    host = subprocess.check_output(["rustc", "-vV"], text=True).splitlines()
    if "host: " + target not in host:
        arg.error("Rust host and Python architecture must match; use native Python and rustup")
    for cmd, cwd in plan:
        subprocess.run(cmd, cwd=cwd, check=True)
    # Cargo can relocate its target directory through config; trust Cargo rather than guessing it.
    import json
    meta = json.loads(subprocess.check_output(["cargo","metadata","--format-version","1","--no-deps"],
                                              cwd=DESKTOP/"src-tauri"))
    bundle = Path(meta["target_directory"]) / target / "release/bundle"
    outputs = sorted(bundle.glob("dmg/*.dmg" if platform.system() == "Darwin" else "nsis/*-setup.exe"))
    if not outputs:
        raise SystemExit(f"No expected installer found: {bundle}")
    for out in outputs:
        print(f"Built: {out} ({out.stat().st_size:,} bytes). Install and test on a clean machine before release.")


if __name__ == "__main__":
    main()
