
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

MAX_RETRIES = 3
DELAY = 0.4

session = requests.Session()
session.headers.update(HEADERS)


def timestamp():
    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )


def get_json(url):

    for attempt in range(1, MAX_RETRIES + 1):

        try:
            response = session.get(
                url,
                timeout=30
            )

            print(f"HTTP Status: {response.status_code}")

            response.raise_for_status()

            data = response.json()

            if not isinstance(data, (dict, list)):
                print("Unexpected API response type")
                return None

            return data

        except requests.RequestException as error:

            print(
                f"Request error ({attempt}/{MAX_RETRIES}): {error}"
            )

        except ValueError:

            print("Invalid JSON response")
            print(response.text[:2000])
            return None

        if attempt < MAX_RETRIES:
            time.sleep(2)

    return None


def extract_items(data):

    if isinstance(data, list):
        return data

    if not isinstance(data, dict):
        return []

    current = data

    for _ in range(4):

        if isinstance(current, list):
            return current

        if not isinstance(current, dict):
            break

        found = False

        for key in ("data", "contents", "items", "results"):

            value = current.get(key)

            if isinstance(value, list):
                return value

            if isinstance(value, dict):
                current = value
                found = True
                break

        if not found:
            break

    return []


def get_catalog():

    channels = []
    page = 1

    while True:

        url = (
            f"{BASE_URL}/api/v5/catalog/contents"
            f"?type=live-tvs&per_page=100&page={page}"
        )

        print(f"\nFetching catalog page: {page}")

        data = get_json(url)

        if data is None:
            raise RuntimeError(
                f"Catalog API failed on page {page}"
            )

        items = extract_items(data)

        if not items:

            print("No catalog items found.")

            if page == 1:
                print("API response:")
                print(
                    json.dumps(
                        data,
                        ensure_ascii=False,
                        indent=2
                    )[:4000]
                )

                raise RuntimeError(
                    "API returned zero channels. "
                    "Old output files preserved."
                )

            break

        print(f"Page {page}: {len(items)} channels")

        channels.extend(items)

        if len(items) < 100:
            break

        page += 1
        time.sleep(DELAY)

    return channels


def get_channel_details(slug):

    url = (
        f"{BASE_URL}/api/v5/browse/live-tvs/{slug}"
    )

    data = get_json(url)

    if data is None:
        return None

    result = data.get("data", data) if isinstance(data, dict) else data

    if isinstance(result, dict):

        nested = result.get("data")

        if isinstance(nested, dict):
            result = nested

    return result if isinstance(result, dict) else None


def extract_stream(details):

    stream = details.get("stream") or {}

    if isinstance(stream, dict):
        return stream.get("url") or ""

    if isinstance(stream, str):
        return stream

    return ""


def collect_channels():

    catalog = get_catalog()

    channels = []
    seen = set()
    failed = []

    print(f"\nTotal catalog items: {len(catalog)}")

    for index, item in enumerate(catalog, 1):

        if not isinstance(item, dict):
            continue

        slug = item.get("slug")

        if not slug:
            continue

        if slug in seen:
            continue

        print(
            f"\n[{index}/{len(catalog)}] Fetching: {slug}"
        )

        details = get_channel_details(slug)

        if details is None:

            failed.append(slug)

            print(f"Details unavailable: {slug}")

            continue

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

        channel = {
            "id": str(channel_id),
            "slug": str(slug),
            "title": str(title),
            "logo": str(logo),
            "access_level": str(access_level),
            "stream_url": str(stream_url),
        }

        channels.append(channel)
        seen.add(slug)

        print(f"Added: {title}")

        if not stream_url:
            print(f"Warning: Stream URL missing for {title}")

        time.sleep(DELAY)

    print("\nCollection summary:")
    print(f"Successful: {len(channels)}")
    print(f"Failed details: {len(failed)}")

    if failed:
        print("Failed slugs:", ", ".join(failed[:30]))

    if not channels:
        raise RuntimeError(
            "No channels collected. Old output files preserved."
        )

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
        channel_id = ch["id"].replace('"', "'")

        lines.append(
            f'#EXTINF:-1 tvg-id="{channel_id}" '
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

    json_data = json.dumps(
        channels,
        ensure_ascii=False,
        indent=2
    )

    temp_m3u = M3U_FILE + ".tmp"
    temp_json = JSON_FILE + ".tmp"

    try:

        with open(
            temp_m3u,
            "w",
            encoding="utf-8"
        ) as file:
            file.write(m3u_data)

        with open(
            temp_json,
            "w",
            encoding="utf-8"
        ) as file:
            file.write(json_data)

        os.replace(temp_json, JSON_FILE)
        os.replace(temp_m3u, M3U_FILE)

    finally:

        for path in (temp_m3u, temp_json):

            if os.path.exists(path):
                os.remove(path)

    print(f"\nM3U saved: {M3U_FILE}")
    print(f"JSON saved: {JSON_FILE}")


def main():

    print("=" * 50)
    print("          AYNAOTT LIVE TV SCRAPER")
    print("=" * 50)

    print("Starting catalog collection...")

    channels = collect_channels()

    save_files(channels)

    print("=" * 50)
    print(f"Total Channels: {len(channels)}")
    print("Group Title: ♥️AYNA♥️")
    print("PAID suffix: Disabled")
    print("Original Logo: Preserved")
    print("Auto Update: Enabled")
    print("Update completed!")
    print("=" * 50)


if __name__ == "__main__":

    try:
        main()

    except Exception as error:

        print(f"\nUPDATE FAILED: {error}")

        raise
