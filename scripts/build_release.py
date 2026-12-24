#!/usr/bin/env python3
"""Build the downloadable SolveOnce handler release assets into dist/:

  solveonce-<ver>-py3-none-any.whl      pip install <release-url>
  solveonce-<ver>.tar.gz                sdist
  solveonce-handler-<ver>.tgz           npm install <release-url>
  solveonce-handler-bundle-<ver>.zip    widget.js + React + example + guide
  solveonce-widget.js                   the one-line embed file, standalone

Usage: python3 scripts/build_release.py   (needs node/npm for the tgz)
"""
import json, shutil, subprocess, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
VER = json.loads((ROOT / "package.json").read_text())["version"]

def run(*cmd):
    print("+", " ".join(cmd)); subprocess.run(cmd, cwd=ROOT, check=True)

def main():
    if DIST.exists(): shutil.rmtree(DIST)
    DIST.mkdir()
    # Python wheel + sdist via pip/setuptools (no `build` package needed)
    run(sys.executable, "-m", "pip", "wheel", ".", "--no-deps", "-w", "dist")
    run(sys.executable, "-c",
        "import setuptools; setuptools.setup(script_args=['sdist','--dist-dir','dist'])")
    # npm tarball
    run("npm", "pack", "--pack-destination", "dist")
    # standalone widget + bundle zip
    shutil.copy(ROOT / "embed/solveonce-widget.js", DIST / "solveonce-widget.js")
    bundle = DIST / f"solveonce-handler-bundle-{VER}.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(ROOT / "embed/solveonce-widget.js", "widget.js")
        z.write(ROOT / "embed/SolveOnceWidget.jsx", "SolveOnceWidget.jsx")
        z.write(ROOT / "embed/example-other-website.html", "example-other-website.html")
        z.write(ROOT / "docs/handler.md", "handler.md")
        z.write(ROOT / "LICENSE", "LICENSE")
    # drop pip build leftovers from the repo root
    for junk in ROOT.glob("*.egg-info"):
        shutil.rmtree(junk, ignore_errors=True)
    shutil.rmtree(ROOT / "build", ignore_errors=True)
    print("\nRelease assets:")
    for f in sorted(DIST.iterdir()):
        print(f"  {f.name}  ({f.stat().st_size} bytes)")

if __name__ == "__main__":
    main()
