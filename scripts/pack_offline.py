"""Build a wheelhouse for the current Python, OS and architecture."""
import argparse
import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = "-m pip install --no-index --find-links ./wheels tuyi"


def pack(output, dry_run=False):
    output = output.resolve()
    wheels = output / "wheels"
    pip = [sys.executable, "-m", "pip"]
    build = pip + ["wheel", "--no-deps", "-w", str(wheels), str(ROOT)]
    download = pip + ["download", "--only-binary=:all:", "-d", str(wheels)]
    manifest = dict(platform=platform.platform(), python=platform.python_version(),
                    output=str(output), commands=[build, download + ["tuyi-*.whl"]],
                    files=["wheels/", "install_offline.ps1", "install_offline.sh", "README.md"])
    if dry_run:
        return manifest
    if output.exists() and any(output.iterdir()):
        raise ValueError("Choose an empty output directory")
    wheels.mkdir(parents=True, exist_ok=True)
    subprocess.run(build, check=True)
    wheel, = wheels.glob("tuyi-*.whl")
    manifest["commands"][1] = download + [str(wheel)]
    subprocess.run(manifest["commands"][1], check=True)
    (output / "install_offline.ps1").write_text(
        'Push-Location $PSScriptRoot\ntry {\n    python ' + INSTALL +
        '\n    if ($LASTEXITCODE) { throw "Installation failed" }\n} finally { Pop-Location }\n', encoding="utf8")
    shell = output / "install_offline.sh"
    shell.write_text('#!/bin/sh\nset -eu\ncd "$(dirname "$0")"\npython3 ' + INSTALL + '\n',
                     encoding="utf8", newline="\n")
    shell.chmod(0o755)
    (output / "README.md").write_text(
        f"# Tuyi offline\n\nBuilt for Python {manifest['python']} on {manifest['platform']}.\n"
        "Activate a matching virtual environment with pip. Run ./install_offline.ps1 on Windows "
        "or sh install_offline.sh on Linux. Set TUYI_OFFLINE=1 and run tuyi doctor --json. "
        "DWG requires a separate ODA File Converter installation.\n", encoding="utf8")
    manifest["wheels"] = sorted(p.name for p in wheels.glob("*.whl"))
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", "-o", type=Path, default=ROOT / "dist/tuyi-offline")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    print(json.dumps(pack(args.output, args.dry_run), indent=2))
