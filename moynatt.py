
#!/usr/bin/env python3
"""
AynaOTT Live TV Scraper
Free + Paid Channel Metadata
M3U + JSON Generator
"""

import urllib.request
import json
import time
import sys
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed

# Configuration
BASE_URL = "https://web.aynaott.com"
TENANT_ID = "019dd92f-107c-7056-9e79-e5233f6e51d9"

MAX_WORKERS = 10
TIMEOUT = 20
RETRIES = 3

OUTPUT_DIR = Path(__file__).parent / "output"
M3U_FILE = OUTPUT_DIR / "moynatt.m3u"
JSON_FILE = OUTPUT_DIR / "aynaott_live.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "X-Tenant-Id": TENANT_ID
}


def timestamp():
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )


def fetch_json(url):
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(
                url, headers=HEADERS
            )

            with urllib.request.urlopen(
                req, timeout=TIMEOUT
            ) as response:
                return json.loads(
                    response.read().decode("utf-8")
                )

        except Exception as error:
            print(f"Retry {attempt}: {error}")
            if attempt < RETRIES:
                time.sleep(attempt * 2)

    return None


def get_all_channels():
    channels = {}
    page = 1

    while page <= 100:
        url = (
            f"{BASE_URL}/api/v5/catalog/contents"
            f"?type=live-tvs&per_page=100&page={page}"
        )

        data = fetch_json(url)

        if data is None:
            if page == 1:
                raise RuntimeError(
                    "AynaOTT catalog API failed"
                )
            break

        records = data.get("records", [])

        if not records:
            break

        for ch in records:
            slug = ch.get("slug")

            if slug:
                channels[slug] = ch

        print(
            f"[{timestamp()}] Page {page}: "
            f"{len(records)} channels"
        )

        if len(records) < 100:
            break

        page += 1

    return channels


def fetch_channel(slug, channel):
    title = channel.get("title", "Unknown")
    ch_id = channel.get("id", "")

    images = channel.get("images") or {}
    logo = images.get("thumbnail_url", "")

    if logo and logo.startswith("/"):
        logo = BASE_URL + logo

    access = channel.get("access") or {}
    access_level = access.get("level", "unknown")

    description = channel.get("description", "")

    url = f"{BASE_URL}/api/v5/browse/live-tvs/{slug}"
    data = fetch_json(url)

    if not data:
        # Keep catalog metadata even if details are unavailable.
        return {
            "id": ch_id,
            "slug": slug,
            "title": title,
            "description": description,
            "logo": logo,
            "stream_url": "",
            "access_level": access_level,
            "categories": [],
            "nav_path": f"{BASE_URL}/live-tvs/{slug}"
        }

    record = data.get("record", data)

    # Use the actual access level returned by the API.
    detail_access = record.get("access") or {}
    access_level = detail_access.get(
        "level", access_level
    )

    stream = record.get("stream") or {}
    stream_url = ""

    if isinstance(stream, dict):
        stream_url = stream.get("url", "")

    if not stream_url:
        for key in ("stream_url", "hls", "m3u8", "dash", "mpd"):
            value = record.get(key)
            if isinstance(value, str) and value:
                stream_url = value
                break

    taxonomies = record.get("taxonomies") or {}
    categories = taxonomies.get("category", [])

    category_names = [
        item.get("title", "")
        for item in categories
        if isinstance(item, dict) and item.get("title")
    ]

    return {
        "id": ch_id,
        "slug": slug,
        "title": title,
        "description": description,
        "logo": logo,
        "stream_url": stream_url,
        "access_level": access_level,
        "categories": category_names,
        "nav_path": f"{BASE_URL}/live-tvs/{slug}"
    }


def scrape_all():
    print(f"[{timestamp()}] Starting AynaOTT scraper")

    channels = get_all_channels()

    print(
        f"[{timestamp()}] "
        f"Found {len(channels)} channels"
    )

    if not channels:
        raise RuntimeError("No channels found")

    results = []

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {
            executor.submit(
                fetch_channel, slug, channel
            ): slug
            for slug, channel in channels.items()
        }

        for future in as_completed(futures):
            try:
                result = future.result()

                if result:
                    results.append(result)

            except Exception as error:
                print(f"Channel error: {error}")

    if not results:
        raise RuntimeError("No channel metadata retrieved")

    return results


def generate_m3u(channels):
    lines = [
        "#EXTM3U",
        f"# Generated: {timestamp()}",
        "# Source: AynaOTT API",
        f"# Total Channels: {len(channels)}",
        ""
    ]

    for ch in sorted(
        channels,
        key=lambda item: item["title"].lower()
    ):
        title = ch["title"].replace('"', "'")
        logo = ch["logo"].replace('"', "%22")

        categories = ch["categories"]
        group = ", ".join(categories) if categories else "Live TV"
        group = group.replace('"', "'")

        tag = (
            " [PAID]"
            if ch["access_level"] == "subscription"
            else ""
        )

        lines.append(
            f'#EXTINF:-1 tvg-id="{ch["id"]}" '
            f'tvg-name="{title}" '
            f'tvg-logo="{logo}" '
            f'group-title="{group}",'
            f'{title}{tag}'
        )

        # Only include a stream URL returned by the API.
        if ch["stream_url"]:
            lines.append(ch["stream_url"])

        lines.append("")

    return "\n".join(lines)


def generate_json(channels):
    free_count = sum(
        1 for ch in channels
        if ch["access_level"] == "free"
    )

    paid_count = sum(
        1 for ch in channels
        if ch["access_level"] == "subscription"
    )

    categories = sorted({
        category
        for ch in channels
        for category in ch["categories"]
    })

    data = {
        "metadata": {
            "title": "AynaOTT Live TV",
            "version": "2.0.0",
            "source": BASE_URL,
            "generated_at": timestamp(),
            "license": "MIT"
        },
        "stats": {
            "total_channels": len(channels),
            "free_channels": free_count,
            "paid_channels": paid_count,
            "total_categories": len(categories),
            "categories": categories
        },
        "channels": channels
    }

    return json.dumps(
        data,
        indent=2,
        ensure_ascii=False
    )


def save_outputs(channels):
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    m3u = generate_m3u(channels)
    json_data = generate_json(channels)

    temp_m3u = M3U_FILE.with_suffix(".tmp")
    temp_json = JSON_FILE.with_suffix(".tmp")

    temp_m3u.write_text(m3u, encoding="utf-8")
    temp_json.write_text(json_data, encoding="utf-8")

    temp_m3u.replace(M3U_FILE)
    temp_json.replace(JSON_FILE)

    print(f"[{timestamp()}] M3U saved: {M3U_FILE}")
    print(f"[{timestamp()}] JSON saved: {JSON_FILE}")


def main():
    print("=" * 55)
    print("       AynaOTT Live TV Scraper v2.0.0")
    print("       Free + Paid Channel Metadata")
    print("=" * 55)

    start = time.time()

    channels = scrape_all()

    save_outputs(channels)

    free = sum(
        1 for ch in channels
        if ch["access_level"] == "free"
    )

    paid = sum(
        1 for ch in channels
        if ch["access_level"] == "subscription"
    )

    print()
    print(f"Total channels: {len(channels)}")
    print(f"Free channels: {free}")
    print(f"Paid channels: {paid}")
    print(f"Completed in: {time.time() - start:.1f}s")


if __name__ == "__main__":
    main()
