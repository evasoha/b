
#!/usr/bin/env python3

import urllib.request
import os
import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone

# Configuration
SOURCE_URL = (
    "https://raw.githubusercontent.com/"
    "evasoha/b/refs/heads/main/moynatt.m3u"
)

OUTPUT_DIR = Path("output")
OUTPUT_FILE = OUTPUT_DIR / "moynatt.m3u"

USER_AGENT = "Mozilla/5.0"
TIMEOUT = 30


def download_playlist():
    print("Starting Moyna M3U updater...")

    request = urllib.request.Request(
        SOURCE_URL,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "*/*"
        }
    )

    try:
        with urllib.request.urlopen(
            request, timeout=TIMEOUT
        ) as response:
            content = response.read()

        if not content:
            raise ValueError("Playlist is empty")

        text = content.decode("utf-8-sig")

        if not text.lstrip().startswith("#EXTM3U"):
            raise ValueError("Invalid M3U playlist")

        channels = text.count("#EXTINF:")

        if channels == 0:
            raise ValueError("No channels found")

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

        # Write atomically to avoid leaving a partial file
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=OUTPUT_DIR,
            delete=False
        ) as temp:
            temp.write(text)
            temp_path = Path(temp.name)

        temp_path.replace(OUTPUT_FILE)

        now = datetime.now(timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%S UTC"
        )

        print("Update successful!")
        print(f"Time: {now}")
        print(f"Channels: {channels}")
        print(f"File: {OUTPUT_FILE}")

    except Exception as error:
        print(f"Update failed: {error}")
        sys.exit(1)


if __name__ == "__main__":
    download_playlist()
