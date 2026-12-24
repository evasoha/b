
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
            response = session.get(url, timeout=30)
            response.raise_for_status()

            return response.json()

        except requests.RequestException as error:

            print(
                f"Request error ({attempt}/{MAX_RETRIES}): {error}"
            )

        except ValueError:

            print("Invalid JSON response")
            return None

        if attempt < MAX_RETRIES:
            time.sleep(2)

    return None


def find_channels(data):

    if isinstance(data, list):

        if data and all(isinstance(x, dict) for x in data):
            if any(x.get("slug") for x in data):
                return data

        for value in data:
            result = find_channels(value)

            if result:
                return result

    elif isinstance(data, dict):

        if (
            data.get("type") == "live-tvs"
            and data.get("slug")
        ):
            return [data]

        for key in ("data", "contents", "items", "results"):

            if key in data:
                result = find_channels(data[key])

                if result:
                    return result

        for key, value in data.items():

            if key in ("data", "contents", "items", "results"):
                continue

            if isinstance(value, (dict, list)):
                result = find_channels(value)

                if result:
                    return result

    return []


def get_catalog():

    channels = []
    page = 1

    while True:

        url = (
            f"{BASE_URL}/api/v5/catalog/contents"
            f"?type=live-tvs&per_page=100&page={page}"
        )

        print(f"Fetching catalog page {page}")

        data = get_json(url)

        if data is None:
            raise RuntimeError(
                f"Catalog API failed on page {page}"
            )

        items = find_channels(data)

        if not items:

            if page == 1:
                print("API response preview:")
                print(
                    json.dumps(
                        data,
                        ensure_ascii=False,
                        indent=2
                    )[:5000]
                )

                raise RuntimeError(
                    "No Live TV channels found in API response"
                )

            break

        print(f"Page {page}: {len(items)} channels found")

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


def extract_logo(details, item):

    images = details.get("images") or {}

    if not isinstance(images, dict):
        images = {}

    return (
        details.get("logo")
        or images.get("thumbnail_url")
        or images.get("poster_url")
        or images.get("thumbnail")
        or images.get("poster")
        or details.get("thumbnail")
        or item.get("logo")
        or item.get("thumbnail")
        or ""
    )


def collect_channels():

    catalog = get_catalog()

    channels = []
    seen = set()
    failed = []

    for index, item in enumerate(catalog, 1):

        if not isinstance(item, dict):
            continue

        slug = item.get("slug")

        if not slug or slug in seen:
            continue

        print(
            f"\n[{index}/{len(catalog)}] {slug}"
        )

        details = get_channel_details(slug)

        if details is None:
            failed.append(slug)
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

        logo = extract_logo(details, item)

        access = details.get("access") or {}

        if isinstance(access, dict):
            access_level = (
                access.get("level")
                or details.get("access_level")
                or item.get("access_level")
                or ""
            )
        else:
            access_level = (
                details.get("access_level")
                or item.get("access_level")
                or ""
            )

        stream_url = extract_stream(details)

        channels.append({
            "id": str(channel_id),
            "slug": str(slug),
            "title": str(title),
            "logo": str(logo),
            "access_level": str(access_level),
            "stream_url": str(stream_url),
        })

        seen.add(slug)

        print(f"Added: {title}")

        if not stream_url:
            print(f"Stream URL missing: {title}")

        time.sleep(DELAY)

    print("\nCollection summary")
    print(f"Collected: {len(channels)}")
    print(f"Failed details: {len(failed)}")

    if failed:
        print("Failed slugs:", failed[:30])

        raise RuntimeError(
            "Some channel details failed. "
            "Old output files preserved."
        )

    if not channels:
        raise RuntimeError(
            "No channels found. Old files preserved."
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

        with open(temp_m3u, "w", encoding="utf-8") as file:
            file.write(m3u_data)

        with open(temp_json, "w", encoding="utf-8") as file:
            file.write(json_data)

        os.replace(temp_json, JSON_FILE)
        os.replace(temp_m3u, M3U_FILE)

    finally:

        for path in (temp_m3u, temp_json):

            if os.path.exists(path):
                os.remove(path)

    print(f"M3U saved: {M3U_FILE}")
    print(f"JSON saved: {JSON_FILE}")


def main():

    print("=" * 50)
    print("       AYNAOTT LIVE TV SCRAPER")
    print("=" * 50)

    channels = collect_channels()

    save_files(channels)

    print("=" * 50)
    print(f"Total Channels: {len(channels)}")
    print("Group Title: ♥️AYNA♥️")
    print("Original Logo: Enabled")
    print("PAID suffix: Disabled")
    print("Update completed!")
    print("=" * 50)


if __name__ == "__main__":

    try:
        main()

    except Exception as error:

        print(f"\nUPDATE FAILED: {error}")
        raise
