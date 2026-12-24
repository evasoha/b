
#!/usr/bin/env python3

import json
import time
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE_URL = "https://web.aynaott.com"

TENANT_ID = "019dd92f-107c-7056-9e79-e5233f6e51d9"

MAX_WORKERS = 10
TIMEOUT = 20
RETRIES = 3

OUTPUT = Path("output/moynatt.m3u")

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "X-Tenant-Id": TENANT_ID
}


def api_get(url):
    for attempt in range(RETRIES):
        try:
            req = urllib.request.Request(
                url,
                headers=HEADERS
            )

            with urllib.request.urlopen(
                req, timeout=TIMEOUT
            ) as response:
                return json.loads(
                    response.read().decode("utf-8")
                )

        except Exception as error:
            print(f"API retry {attempt + 1}: {error}")
            time.sleep(2 * (attempt + 1))

    return None


def get_channels():
    channels = {}
    page = 1

    while page <= 100:
        url = (
            f"{BASE_URL}/api/v5/catalog/contents"
            f"?type=live-tvs&per_page=100&page={page}"
        )

        data = api_get(url)

        if data is None:
            if page == 1:
                raise RuntimeError("AynaOTT catalog API failed")
            break

        records = data.get("records", [])

        if not records:
            break

        for channel in records:
            slug = channel.get("slug")

            # Only publicly marked free channels
            access = channel.get("access") or {}
            if slug and access.get("level", "free") == "free":
                channels[slug] = channel

        if len(records) < 100:
            break

        page += 1

    return channels


def get_stream(item):
    slug, channel = item

    url = f"{BASE_URL}/api/v5/browse/live-tvs/{slug}"
    data = api_get(url)

    if not data:
        return None

    record = data.get("record", data)

    # Do not include subscription-only channels
    access = record.get("access") or channel.get("access") or {}

    if access.get("level", "free") != "free":
        return None

    stream = record.get("stream") or {}

    stream_url = (
        stream.get("url", "")
        if isinstance(stream, dict)
        else ""
    )

    if not stream_url:
        for key in ("stream_url", "hls", "m3u8"):
            value = record.get(key)
            if isinstance(value, str) and value:
                stream_url = value
                break

    if not stream_url:
        return None

    if not stream_url.startswith("https://"):
        return None

    images = channel.get("images") or {}
    logo = images.get("thumbnail_url", "")

    if logo and logo.startswith("/"):
        logo = BASE_URL + logo

    taxonomies = record.get("taxonomies") or {}
    categories = taxonomies.get("category", [])

    category_names = [
        c.get("title", "")
        for c in categories
        if isinstance(c, dict) and c.get("title")
    ]

    return {
        "title": channel.get("title", "Unknown"),
        "id": channel.get("id", ""),
        "logo": logo,
        "category": ", ".join(category_names) or "Live TV",
        "url": stream_url
    }


def generate_m3u(channels):
    lines = [
        "#EXTM3U",
        f"# Updated: {datetime.now(timezone.utc).isoformat()}",
        f"# Total Channels: {len(channels)}",
        ""
    ]

    for ch in sorted(channels, key=lambda x: x["title"].lower()):
        title = ch["title"].replace('"', "'")
        logo = ch["logo"].replace('"', "%22")
        category = ch["category"].replace('"', "'")

        lines.append(
            f'#EXTINF:-1 tvg-id="{ch["id"]}" '
            f'tvg-name="{title}" '
            f'tvg-logo="{logo}" '
            f'group-title="{category}",{title}'
        )

        lines.append(ch["url"])
        lines.append("")

    return "\n".join(lines)


def main():
    print("=" * 45)
    print("       AynaOTT API Auto Scraper")
    print("=" * 45)

    channels = get_channels()

    print(f"Free channels found: {len(channels)}")

    if not channels:
        raise RuntimeError("No free channels found")

    results = []

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [
            pool.submit(get_stream, item)
            for item in channels.items()
        ]

        for future in as_completed(futures):
            try:
                result = future.result()
                if result:
                    results.append(result)
            except Exception as error:
                print(f"Channel error: {error}")

    if not results:
        raise RuntimeError(
            "No authorized free streams returned by API"
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    content = generate_m3u(results)

    temp_file = OUTPUT.with_suffix(".tmp")
    temp_file.write_text(content, encoding="utf-8")
    temp_file.replace(OUTPUT)

    print("=" * 45)
    print(f"Successfully saved: {len(results)} channels")
    print(f"Output: {OUTPUT}")
    print("=" * 45)


if __name__ == "__main__":
    main()
