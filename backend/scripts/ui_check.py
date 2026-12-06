"""UI Guardrail Check (`make ui-check`): enforces docs/DESIGN.md §13 rules on templates."""

import re
from pathlib import Path

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "app" / "web" / "templates"
# Ignore numeric HTML entities such as ``&#10003;``; they are not CSS colours.
HEX_RE = re.compile(r"(?<!&)#[0-9a-fA-F]{3,8}\b")
INLINE_STYLE_RE = re.compile(r'\sstyle="[^"]*"')
INLINE_SCRIPT_RE = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>", re.IGNORECASE)
INLINE_HANDLER_RE = re.compile(r"\bon(?:change|click|submit|input)=")


def main() -> int:
    errors: list[str] = []
    for html_file in sorted(TEMPLATES_DIR.rglob("*.html")):
        rel = html_file.relative_to(TEMPLATES_DIR)
        text = html_file.read_text(encoding="utf-8")
        if HEX_RE.search(text):
            errors.append(f"{rel}: raw hex colour found")
        if INLINE_SCRIPT_RE.search(text):
            errors.append(f"{rel}: inline <script> tag found")
        if INLINE_HANDLER_RE.search(text):
            errors.append(f"{rel}: inline JS event handler found")
        if "cdn.tailwindcss.com" in text or "cdn.jsdelivr.net" in text:
            errors.append(f"{rel}: external CDN reference found")

    if errors:
        print("UI CHECK FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"UI CHECK PASSED: {len(list(TEMPLATES_DIR.rglob('*.html')))} templates verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
