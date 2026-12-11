"""Freeze a model-free, self-contained engine for the current host, not cross-compilation."""
import argparse
import os
import importlib.metadata
import sysconfig
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "desktop/src-tauri/binaries"


def native_target(system, machine):
    arch = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64",
            "aarch64": "aarch64"}.get(machine.lower())
    if system == "Darwin" and arch:
        return arch + "-apple-darwin"
    if system == "Windows" and arch == "x86_64":
        return arch + "-pc-windows-msvc"
    if system == "Linux" and arch and platform.libc_ver()[0] == "glibc":
        return arch + "-unknown-linux-gnu"
    raise SystemExit(f"Unsupported host: {system} {machine}")


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--target", help="safety assertion for release automation; must match native Python")
    arg.add_argument("--print-target", action="store_true")
    arg.add_argument("--out", type=Path, default=OUT)
    args = arg.parse_args()
    target = native_target(platform.system(), platform.machine())
    if args.target and args.target != target:
        arg.error(f"cannot label a {target} engine as {args.target}; run on the matching host")
    if args.print_target:
        return print(target)
    name = "studio-engine-" + target
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="abs-freeze-") as tmp:
        work = Path(tmp)
        cmd = [sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", "--onefile", "--console",
               "--noupx", "--name", name, "--paths", str(ROOT), "--distpath", str(work / "dist"),
               "--workpath", str(work / "build"), "--specpath", str(work),
               "--add-data", f"{ROOT / 'studio/static'}:studio/static",
               "--add-data", f"{ROOT / 'LICENSE'}:licenses"]
        # Include interpreter and bootloader notices with the redistributed runtime.
        licenses = work / "notices"
        licenses.mkdir()
        cp = next((p for p in (Path(sysconfig.get_path("stdlib")) / "LICENSE.txt",
                              Path(sys.base_prefix) / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE")
                   if p.is_file()), None)
        if not cp:
            raise SystemExit("CPython license not found; install a complete python.org build before packaging")
        shutil.copyfile(cp, licenses / "CPython-LICENSE.txt")
        dist = importlib.metadata.distribution("PyInstaller")
        boot_notice = next(f for f in dist.files if str(f).endswith("/COPYING.txt"))
        shutil.copyfile(dist.locate_file(boot_notice), licenses / "PyInstaller-COPYING.txt")
        cmd.extend(("--add-data", f"{licenses}:licenses"))
        # The default engine contains only the workstation. Never collect ML
        # dependencies just because they happen to be present on the build machine.
        for mod in ("qwen_tts", "torch", "torchaudio", "numpy", "transformers", "huggingface_hub",
                    "scipy", "soundfile", "tkinter", "pytest"):
            cmd.extend(("--exclude-module", mod))
        cmd.append(str(ROOT / "desktop/engine/entry.py"))
        subprocess.run(cmd, cwd=work, check=True)
        exe = name + (".exe" if os.name == "nt" else "")
        src = work / "dist" / exe
        # Preserve permissions and publish just the finished binary.
        with tempfile.NamedTemporaryFile(dir=args.out, prefix=".stage-", delete=False) as f:
            staged = Path(f.name)
        try:
            shutil.copy2(src, staged)
            os.replace(staged, args.out / exe)
        finally:
            staged.unlink(missing_ok=True)
    print(args.out / exe)


if __name__ == "__main__":
    main()
