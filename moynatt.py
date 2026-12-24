
#!/usr/bin/env python3

import requests
import json
import time
import os
from datetime import datetime, timezone

BASE_URL = "https://web.aynaott.com"
TENANT_ID = "019dd92f-107c-7056-9e79-e5233f6e51d9"

HEADERS = {
    "Accept": "application/json",
    "Content-Type": "application/json",
    "Origin": BASE_URL,
    "Referer": BASE_URL,
    "User-Agent": "Mozilla/5.0",
    "X-Tenant-ID": TENANT_ID,
}

OUTPUT_DIR = "output"
M3U_FILE = os.path.join(OUTPUT_DIR, "moynatt.m3u")
JSON_FILE = os.path.join(OUTPUT_DIR, "aynaott_live.json")


def timestamp():
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )


def get_json(url):
    try:
        response = requests.get(
            url,
            headers=HEADERS,
            timeout=30
        )
        response.raise_for_status()
        return response.json()

    except requests.RequestException as error:
        print(f"Request error: {error}")
        return None

    except ValueError:
        print(f"Invalid JSON: {url}")
        return None


def get_catalog():
    channels = []
    page = 1

    while True:
        url = (
            f"{BASE_URL}/api/v5/catalog/contents"
            f"?type=live-tvs&per_page=100&page={page}"
        )

        data = get_json(url)

        if not data:
            break

        items = data.get("data", [])

        if isinstance(items, dict):
            items = items.get("data", [])

        if not items:
            break

        channels.extend(items)

        print(
            f"Page {page}: "
            f"{len(items)} channels found"
        )

        if len(items) < 100:
            break

        page += 1
        time.sleep(0.5)

    return channels


def get_channel_details(slug):
    url = (
        f"{BASE_URL}/api/v5/browse/live-tvs/{slug}"
    )

    data = get_json(url)

    if not data:
        return {}

    result = data.get("data", data)

    if isinstance(result, dict):
        nested = result.get("data")

        if isinstance(nested, dict):
            result = nested

    return result if isinstance(result, dict) else {}


def extract_stream(details):
    stream = details.get("stream") or {}

    if isinstance(stream, dict):
        return stream.get("url") or ""

    return ""


def collect_channels():
    catalog = get_catalog()
    channels = []

    for item in catalog:

        slug = item.get("slug")

        if not slug:
            continue

        details = get_channel_details(slug)

        title = (
            details.get("title")
            or item.get("title")
            or "Unknown Channel"
        )

        channel_id = (
            details.get("id")
            or item.get("id")
            or slug
        )

        # Keep the original logo supplied by the API.
        logo = (
            details.get("logo")
            or details.get("thumbnail")
            or item.get("logo")
            or item.get("thumbnail")
            or ""
        )

        access_level = (
            details.get("access_level")
            or item.get("access_level")
            or ""
        )

        stream_url = extract_stream(details)

        channels.append({
            "id": str(channel_id),
            "slug": slug,
            "title": str(title),
            "logo": str(logo),
            "access_level": str(access_level),
            "stream_url": stream_url,
        })

        print(f"Added: {title}")

        time.sleep(0.3)

    return channels


def generate_m3u(channels):

    lines = [
        "#EXTM3U",
        f"# Generated: {timestamp()}",
        f"# Total Channels: {len(channels)}",
        ""
    ]

    for ch in sorted(
        channels,
        key=lambda x: x["title"].lower()
    ):

        title = ch["title"].replace('"', "'")
        logo = ch["logo"].replace('"', "%22")

        lines.append(
            f'#EXTINF:-1 tvg-id="{ch["id"]}" '
            f'tvg-name="{title}" '
            f'tvg-logo="{logo}" '
            f'group-title="♥️AYNA♥️",'
            f'{title}'
        )

        if ch["stream_url"]:
            lines.append(ch["stream_url"])

        lines.append("")

    return "\n".join(lines)


def save_files(channels):

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    m3u_data = generate_m3u(channels)

    with open(
        M3U_FILE,
        "w",
        encoding="utf-8"
    ) as file:
        file.write(m3u_data)

    with open(
        JSON_FILE,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            channels,
            file,
            ensure_ascii=False,
            indent=2
        )

    print(f"M3U saved: {M3U_FILE}")
    print(f"JSON saved: {JSON_FILE}")


def main():

    print("=" * 45)
    print("       AYNAOTT LIVE TV SCRAPER")
    print("=" * 45)

    channels = collect_channels()

    if not channels:
        print("No channels found.")
        print("Existing output files will be kept.")
        return

    save_files(channels)

    print("=" * 45)
    print(f"Total Channels: {len(channels)}")
    print("Group Title: ♥️AYNA♥️")
    print("PAID suffix: Disabled")
    print("Update completed!")
    print("=" * 45)


if __name__ == "__main__":
    main()
