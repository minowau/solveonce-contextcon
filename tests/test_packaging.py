"""Downloadable handler packaging: versions in sync, one-line embed, config."""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def test_versions_in_sync():
    pkg = json.loads((ROOT / "package.json").read_text())
    pyproject = (ROOT / "pyproject.toml").read_text()
    import solveonce
    assert pkg["version"] == solveonce.__version__
    assert f'version = "{pkg["version"]}"' in pyproject
    assert pkg["name"] == "solveonce-handler"
    for f in pkg["files"]:
        assert (ROOT / f).exists(), f

def test_one_line_embed_derives_api_from_script_origin():
    js = (ROOT / "embed/solveonce-widget.js").read_text()
    assert "new URL(script.src).origin" in js          # no data-api needed
    assert "window.SolveOnceConfig" in js              # config object
    for opt in ["title", "button", "placeholder", "agent", "channel",
                "lang", "position", "color", "token"]:
        assert f'"{opt}"' in js, opt
    example = (ROOT / "embed/example-other-website.html").read_text()
    scripts = re.findall(r"<script[^>]*>", example)
    assert len(scripts) == 1 and "data-" not in scripts[0]  # truly one line

def test_handler_docs_cover_install_routes():
    doc = (ROOT / "docs/handler.md").read_text()
    for needle in ["pip install", "npm install", "widget.js\"></script>",
                   "SOLVEONCE_TOKEN", "MEKO_DATAPACK", "data-position"]:
        assert needle in doc, needle

def test_packaged_assets_in_sync_and_server_importable():
    # pip-installed users get widget/example/incidents inside the package;
    # copies must never drift from the canonical embed/ + data/ files.
    for rel in ["embed/solveonce-widget.js", "embed/example-other-website.html",
                "data/incidents.json"]:
        assert (ROOT / "solveonce/assets" / rel).read_bytes() == (ROOT / rel).read_bytes(), rel
    from solveonce.server import main, _asset
    assert callable(main) and _asset("embed/solveonce-widget.js").exists()
