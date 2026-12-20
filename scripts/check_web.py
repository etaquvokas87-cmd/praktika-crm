#!/usr/bin/env python3
"""Static checks for standalone web apps. Requires Python 3 and Node.js."""
import json
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
errors = []
checked = 0

def check_js(source, label, module=False):
    global checked
    checked += 1
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / ("script.mjs" if module else "script.js")
        file.write_text(source, encoding="utf-8")
        result = subprocess.run(["node", "--check", str(file)], capture_output=True, text=True)
        if result.returncode:
            errors.append(f"{label}: {result.stderr.strip()}")

def check_asset(origin, value):
    if not value or value.startswith(("#", "/", "//")):
        return
    url = urlsplit(value)
    if url.scheme or url.netloc or not url.path:
        return
    if not (origin.parent / unquote(url.path)).exists():
        errors.append(f"{origin.relative_to(ROOT)}: missing local asset {value}")

class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=False)
        self.path = path
        self.script = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ("script", "img", "source", "audio", "video"):
            check_asset(self.path, attrs.get("src"))
        if tag == "link" and any(rel in (attrs.get("rel") or "").split() for rel in ("stylesheet", "manifest", "icon", "apple-touch-icon")):
            check_asset(self.path, attrs.get("href"))
        if tag == "script":
            kind = (attrs.get("type") or "").strip().lower()
            if "src" not in attrs and kind in ("", "module", "text/javascript", "application/javascript"):
                self.script = (self.getpos()[0], kind == "module", [])

    def handle_data(self, data):
        if self.script is not None:
            self.script[2].append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.script is not None:
            line, module, chunks = self.script
            check_js("".join(chunks), f"{self.path.relative_to(ROOT)}:{line}", module)
            self.script = None

files = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
for name in filter(None, files):
    path = ROOT / name
    if not path.is_file():
        continue
    if path.suffix.lower() == ".html":
        page = Page(path)
        page.feed(path.read_text(encoding="utf-8-sig"))
        page.close()
        if page.script is not None:
            errors.append(f"{name}: unclosed script")
    elif path.suffix.lower() in (".js", ".mjs"):
        check_js(path.read_text(encoding="utf-8-sig"), name, path.suffix == ".mjs")
    elif path.suffix.lower() in (".json", ".webmanifest"):
        try:
            manifest = json.loads(path.read_text(encoding="utf-8-sig"))
            if path.suffix == ".webmanifest":
                if not isinstance(manifest, dict):
                    raise ValueError("manifest must be an object")
                for icon in manifest.get("icons", []):
                    check_asset(path, icon.get("src"))
                check_asset(path, manifest.get("start_url"))
        except (ValueError, TypeError, AttributeError) as exc:
            errors.append(f"{name}: {exc}")

print(f"Checked {checked} JavaScript blocks/files; validated JSON and local assets.")
if errors:
    print("\n".join(errors))
    raise SystemExit(1)
print("Static checks passed.")
