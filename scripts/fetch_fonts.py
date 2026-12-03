"""Download the three fonts once so the app works offline. Run: python scripts/fetch_fonts.py"""
import sys
from pathlib import Path

import httpx

FONTS = {
    "bricolage-grotesque": [700],
    "hanken-grotesk": [400, 500, 600],
    "jetbrains-mono": [400, 500],
}
BASE = "https://cdn.jsdelivr.net/fontsource/fonts"
OUT = Path(__file__).resolve().parent.parent / "frontend" / "fonts"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    failed = []
    for font, weights in FONTS.items():
        for weight in weights:
            name = f"{font}-latin-{weight}-normal.woff2"
            url = f"{BASE}/{font}@latest/latin-{weight}-normal.woff2"
            try:
                response = httpx.get(url, follow_redirects=True, timeout=30)
                response.raise_for_status()
            except httpx.HTTPError as e:
                print(f"FAILED {name}: {e}")
                failed.append(name)
                continue
            (OUT / name).write_bytes(response.content)
            print(f"ok     {name} ({len(response.content) // 1024} KB)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())