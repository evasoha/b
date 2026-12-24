
#!/usr/bin/env python3

"""
AynaOTT Live TV Scraper
Version: 2.2.0
Group Title: 💢Ayna💢
"""

import requests
import json
import time
import os
import sys

from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin

# ==========================================
# CONFIGURATION
# ==========================================

BASE_URL = "https://web.aynaott.com"

TENANT_ID = "019dd92f-107c-7056-9e79-e5233f6e51d9"

MAX_WORKERS = 10
REQUEST_TIMEOUT = 30
RETRY_COUNT = 3
RETRY_DELAY = 2

GROUP_TITLE = "💢Ayna💢"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/145.0.0.0 Safari/537.36"
)

OUTPUT_DIR = Path(__file__).parent / "output"

M3U_FILE = OUTPUT_DIR / "moynatt.m3u"
JSON_FILE = OUTPUT_DIR / "aynaott_live.json"

HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json",
    "Content-Type": "application/json",
    "Origin": BASE_URL,
    "Referer": BASE_URL,
    "X-Tenant-ID": TENANT_ID,
}


# ==========================================
# TIMESTAMP
# ==========================================

def timestamp():

    return datetime.now(timezone.utc).strftime(
        "%Y-%m-%d %H:%M:%S UTC"
    )


# ==========================================
# HTTP REQUEST
# ==========================================

def fetch_json(url):

    for attempt in range(1, RETRY_COUNT + 1):

        try:

            response = requests.get(
                url,
                headers=HEADERS,
                timeout=REQUEST_TIMEOUT
            )

            response.raise_for_status()

            return response.json()

        except (requests.RequestException, ValueError) as error:

            print(
                f"Request failed "
                f"{attempt}/{RETRY_COUNT}: {error}"
            )

            if attempt < RETRY_COUNT:

                time.sleep(RETRY_DELAY * attempt)

    return None


# ==========================================
# CATALOG
# ==========================================

def get_all_channels():

    all_channels = {}

    page = 1

    while True:

        url = (
            f"{BASE_URL}/api/v5/catalog/contents"
            f"?type=live-tvs&per_page=100&page={page}"
        )

        print(f"[{timestamp()}] Fetching page {page}")

        data = fetch_json(url)

        if data is None:

            raise RuntimeError(
                f"Catalog API failed on page {page}"
            )

        records = data.get("records", [])

        if not records:

            nested = data.get("data", {})

            if isinstance(nested, dict):

                records = (
                    nested.get("records")
                    or nested.get("data")
                    or []
                )

            elif isinstance(nested, list):

                records = nested

        if not isinstance(records, list):

            raise RuntimeError(
                "Invalid catalog response"
            )

        if not records:

            if page == 1:

                print(
                    json.dumps(
                        data,
                        ensure_ascii=False
                    )[:3000]
                )

                raise RuntimeError(
                    "No catalog channels found"
                )

            break

        for channel in records:

            if not isinstance(channel, dict):
                continue

            slug = channel.get("slug")

            if slug:

                all_channels[slug] = channel

        print(
            f"Page {page}: {len(records)} records | "
            f"Total: {len(all_channels)}"
        )

        if len(records) < 100:
            break

        page += 1

        if page > 100:

            raise RuntimeError(
                "Pagination safety limit reached"
            )

        time.sleep(0.3)

    return all_channels


# ==========================================
# LOGO EXTRACTION
# ==========================================

def extract_logo(record, catalog):

    images = record.get("images") or {}

    catalog_images = catalog.get("images") or {}

    if not isinstance(images, dict):
        images = {}

    if not isinstance(catalog_images, dict):
        catalog_images = {}

    logo = (

        images.get("playlist_poster_url")

        or images.get("thumbnail_url")

        or images.get("poster_url")

        or catalog_images.get("playlist_poster_url")

        or catalog_images.get("thumbnail_url")

        or catalog_images.get("poster_url")

        or record.get("logo")

        or catalog.get("logo")

        or record.get("thumbnail")

        or catalog.get("thumbnail")

        or ""

    )

    if logo and not logo.startswith(
        ("http://", "https://")
    ):

        logo = urljoin(BASE_URL, logo)

    return logo


# ==========================================
# STREAM EXTRACTION
# ==========================================

def extract_stream(record, catalog):

    stream = record.get("stream") or {}

    if isinstance(stream, dict):

        stream_url = stream.get("url") or ""

    elif isinstance(stream, str):

        stream_url = stream

    else:

        stream_url = ""

    if not stream_url:

        for key in (
            "stream_url",
            "hls",
            "dash",
            "m3u8",
            "mpd"
        ):

            if record.get(key):

                stream_url = record[key]
                break

    if not stream_url:

        catalog_stream = catalog.get("stream") or {}

        if isinstance(catalog_stream, dict):

            stream_url = (
                catalog_stream.get("url") or ""
            )

        elif isinstance(catalog_stream, str):

            stream_url = catalog_stream

    return stream_url


# ==========================================
# CHANNEL DETAILS
# ==========================================

def fetch_channel_stream(slug, catalog):

    url = (
        f"{BASE_URL}/api/v5/browse/live-tvs/{slug}"
    )

    data = fetch_json(url)

    if not data:

        print(f"Details failed: {slug}")

        return None

    record = data.get("record", data)

    if not isinstance(record, dict):

        print(f"Invalid record: {slug}")

        return None

    title = (

        record.get("title")

        or catalog.get("title")

        or "Unknown Channel"

    )

    channel_id = (

        record.get("id")

        or catalog.get("id")

        or slug

    )

    logo = extract_logo(record, catalog)

    access = (

        record.get("access")

        or catalog.get("access")

        or {}

    )

    if isinstance(access, dict):

        access_level = access.get(
            "level",
            "free"
        )

    else:

        access_level = "free"

    stream_url = extract_stream(record, catalog)

    if not stream_url:

        print(f"Stream unavailable: {title}")

        return None

    # Category extraction

    taxonomies = (

        record.get("taxonomies")

        or catalog.get("taxonomies")

        or {}

    )

    categories = []

    if isinstance(taxonomies, dict):

        cat_list = taxonomies.get(
            "category",
            []
        )

        if isinstance(cat_list, list):

            categories = [

                c.get("title") or c.get("name")

                for c in cat_list

                if isinstance(c, dict)

                and (
                    c.get("title")
                    or c.get("name")
                )

            ]

    description = (

        record.get("description")

        or catalog.get("description")

        or ""

    )

    return {

        "id": str(channel_id),

        "slug": str(slug),

        "title": str(title),

        "description": str(description),

        "logo": str(logo),

        "stream_url": str(stream_url),

        "access_level": str(access_level),

        "categories": categories,

        "nav_path": f"{BASE_URL}/live-tvs/{slug}"

    }


# ==========================================
# SCRAPE ALL CHANNELS
# ==========================================

def scrape_all():

    print(
        f"[{timestamp()}] Starting AynaOTT scraper"
    )

    catalog = get_all_channels()

    print(
        f"Found {len(catalog)} catalog channels"
    )

    if not catalog:

        raise RuntimeError(
            "Catalog is empty"
        )

    results = []

    failed = []

    with ThreadPoolExecutor(
        max_workers=MAX_WORKERS
    ) as executor:

        futures = {

            executor.submit(
                fetch_channel_stream,
                slug,
                channel
            ): slug

            for slug, channel in catalog.items()

        }

        done = 0

        for future in as_completed(futures):

            done += 1

            slug = futures[future]

            try:

                result = future.result()

                if result:

                    results.append(result)

                else:

                    failed.append(slug)

            except Exception as error:

                print(
                    f"Channel error {slug}: {error}"
                )

                failed.append(slug)

            if done % 20 == 0 or done == len(futures):

                print(
                    f"Progress: {done}/{len(futures)} | "
                    f"Streams: {len(results)}"
                )

    print(
        f"Successful streams: {len(results)}"
    )

    print(
        f"Unavailable channels: {len(failed)}"
    )

    if not results:

        raise RuntimeError(
            "No streams found. Old output preserved."
        )

    return results


# ==========================================
# M3U GENERATOR
# ==========================================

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

        # All channels use the same group title.

        group = GROUP_TITLE

        lines.append(

            f'#EXTINF:-1 tvg-id="{channel_id}" '

            f'tvg-name="{title}" '

            f'tvg-logo="{logo}" '

            f'group-title="{group}",'

            f'{title}'

        )

        lines.append(ch["stream_url"])

        lines.append("")

    return "\n".join(lines)


# ==========================================
# JSON GENERATOR
# ==========================================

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

            "title": "AynaOTT Live TV Playlist",

            "version": "2.2.0",

            "group_title": GROUP_TITLE,

            "generated_at": timestamp(),

            "source_url": BASE_URL,

            "tenant_id": TENANT_ID

        },

        "stats": {

            "total_channels": len(channels),

            "free_channels": free_count,

            "paid_channels": paid_count,

            "categories": categories,

            "total_categories": len(categories)

        },

        "channels": channels

    }

    return json.dumps(

        data,

        indent=2,

        ensure_ascii=False

    )


# ==========================================
# SAVE OUTPUTS
# ==========================================

def save_outputs(channels):

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    m3u_content = generate_m3u(channels)

    json_content = generate_json(channels)

    temp_m3u = M3U_FILE.with_suffix(".m3u.tmp")

    temp_json = JSON_FILE.with_suffix(".json.tmp")

    try:

        temp_m3u.write_text(
            m3u_content,
            encoding="utf-8"
        )

        temp_json.write_text(
            json_content,
            encoding="utf-8"
        )

        os.replace(temp_json, JSON_FILE)

        os.replace(temp_m3u, M3U_FILE)

    finally:

        for path in (temp_m3u, temp_json):

            if path.exists():

                path.unlink()

    print(f"Saved M3U: {M3U_FILE}")

    print(f"Saved JSON: {JSON_FILE}")


# ==========================================
# MAIN
# ==========================================

def main():

    print("=" * 50)

    print("AYNAOTT LIVE TV SCRAPER v2.2.0")

    print(f"GROUP TITLE: {GROUP_TITLE}")

    print("=" * 50)

    start = time.time()

    channels = scrape_all()

    save_outputs(channels)

    elapsed = time.time() - start

    print("=" * 50)

    print(f"Total Channels: {len(channels)}")

    print(
        "Free Channels:",
        sum(
            1 for c in channels
            if c["access_level"] == "free"
        )
    )

    print(
        "Paid Channels:",
        sum(
            1 for c in channels
            if c["access_level"] == "subscription"
        )
    )

    print(f"Group Title: {GROUP_TITLE}")

    print("TVG ID: Enabled")

    print("TVG Name: Enabled")

    print("TVG Logo: Enabled")

    print("PAID suffix: Disabled")

    print(f"Completed in: {elapsed:.1f}s")

    print("UPDATE SUCCESSFUL")

    print("=" * 50)


if __name__ == "__main__":

    try:

        main()

    except Exception as error:

        print(f"\nUPDATE FAILED: {error}")

        sys.exit(1)
