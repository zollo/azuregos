"""Write (or check) the committed OpenAPI spec and MCP tool list in ``docs/``.

``docs/openapi.json`` is the contract generated clients (the Ansible collection,
and anything else built from the API) are checked against in CI;
``docs/mcp-tools.json`` lists the tools the in-app MCP server at /mcp serves,
which are generated from it. Both must be regenerated whenever a route,
parameter or schema changes:

    cd backend && python scripts/export_openapi.py          # rewrite
    cd backend && python scripts/export_openapi.py --check  # CI: fail if stale
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
SPEC_PATH = BACKEND.parent / "docs" / "openapi.json"
TOOLS_PATH = BACKEND.parent / "docs" / "mcp-tools.json"
# The deployed version is a build arg; keep the snapshot version-independent.
SNAPSHOT_VERSION = "0.0.0-snapshot"


def _app():
    sys.path.insert(0, str(BACKEND))
    from app.main import app, mcp

    return app, mcp


def render() -> str:
    """The spec snapshot (also used by ``ansible/generator/generate.py``)."""
    app, _ = _app()
    spec = json.loads(json.dumps(app.openapi()))
    spec["info"]["version"] = SNAPSHOT_VERSION
    return json.dumps(spec, indent=2, sort_keys=True) + "\n"


def render_tools() -> str:
    """The MCP tool list."""
    from app.mcp_server import tools_document

    _, mcp = _app()
    return json.dumps(tools_document(mcp), indent=2) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if the file is stale")
    args = parser.parse_args()

    files = {SPEC_PATH: render(), TOOLS_PATH: render_tools()}
    if args.check:
        stale = [
            path for path, text in files.items()
            if (path.read_text() if path.exists() else "") != text
        ]
        for path in stale:
            print(
                f"{path.relative_to(BACKEND.parent)} is out of date with the API. "
                "Run: cd backend && python scripts/export_openapi.py",
                file=sys.stderr,
            )
        if stale:
            return 1
        print("OpenAPI spec and MCP tool list are up to date.")
        return 0
    for path, text in files.items():
        path.write_text(text)
        print(f"Wrote {path.relative_to(BACKEND.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
