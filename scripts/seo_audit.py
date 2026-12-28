#!/usr/bin/env python3

import argparse
import csv
import json
import re
import threading
import xml.etree.ElementTree as ET
from collections import defaultdict
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
SITEMAP = ROOT / "dist" / "sitemap.xml"
SITEMAP_NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
WORD_RE = re.compile(r"\b[\w’'-]+\b", re.UNICODE)


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass


class PageParser:
    def __init__(self):
        from html.parser import HTMLParser

        class Parser(HTMLParser):
            def __init__(self, result):
                super().__init__(convert_charrefs=True)
                self.result = result
                self.in_title = False
                self.heading_level = None
                self.json_ld = False
                self.skip_text = False
                self.current_json = []

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "title":
                    self.in_title = True
                if tag in {"h1", "h2", "h3"}:
                    self.heading_level = int(tag[1])
                    self.result["headings"][tag].append("")
                if tag in {"script", "style", "noscript"}:
                    self.skip_text = True
                if tag == "script" and attrs.get("type") == "application/ld+json":
                    self.json_ld = True
                    self.current_json = []
                if tag == "meta" and attrs.get("name", "").lower() == "description":
                    self.result["description"] = attrs.get("content", "")
                if tag == "meta" and attrs.get("name", "").lower() == "robots":
                    self.result["robots"].append(attrs.get("content", ""))
                if tag == "link" and attrs.get("rel", "").lower() == "canonical":
                    self.result["canonicals"].append(attrs.get("href", ""))
                if tag == "link" and attrs.get("rel", "").lower() == "alternate" and attrs.get("hreflang"):
                    self.result["hreflang"].append((attrs["hreflang"], attrs.get("href", "")))
                if tag == "img":
                    self.result["images"].append((attrs.get("src", ""), attrs.get("alt", "")))
                if tag == "a" and attrs.get("href"):
                    self.result["links"].append(attrs["href"])

            def handle_endtag(self, tag):
                if tag == "title":
                    self.in_title = False
                if tag in {"h1", "h2", "h3"}:
                    self.heading_level = None
                if tag == "script" and self.json_ld:
                    try:
                        self.result["json_ld"].append(json.loads("".join(self.current_json)))
                    except json.JSONDecodeError as error:
                        self.result["json_errors"].append(str(error))
                    self.json_ld = False
                if tag in {"script", "style", "noscript"}:
                    self.skip_text = False

            def handle_data(self, data):
                if self.json_ld:
                    self.current_json.append(data)
                if self.in_title:
                    self.result["title"] += data
                if self.heading_level:
                    tag = f"h{self.heading_level}"
                    self.result["headings"][tag][-1] += data
                if not self.skip_text and not self.in_title:
                    self.result["text"].append(data)

        self.data = {
            "title": "",
            "description": "",
            "canonicals": [],
            "hreflang": [],
            "robots": [],
            "headings": {"h1": [], "h2": [], "h3": []},
            "images": [],
            "links": [],
            "json_ld": [],
            "json_errors": [],
            "text": [],
        }
        self.parser = Parser(self.data)

    def feed(self, markup):
        self.parser.feed(markup)
        return self.data


def schema_types(value):
    found = set()
    if isinstance(value, dict):
        type_value = value.get("@type")
        if isinstance(type_value, list):
            found.update(item for item in type_value if isinstance(item, str))
        elif isinstance(type_value, str):
            found.add(type_value)
        for nested in value.values():
            found.update(schema_types(nested))
    elif isinstance(value, list):
        for nested in value:
            found.update(schema_types(nested))
    return found


def route_path(url):
    path = urlparse(url).path or "/"
    return path if path.endswith("/") else f"{path}/"


def main():
    parser = argparse.ArgumentParser(description="Crawl the built sitemap and validate SEO essentials.")
    parser.add_argument("--inventory", help="Write full page inventory to this CSV path.")
    args = parser.parse_args()

    if not SITEMAP.is_file():
        raise SystemExit("Missing dist/sitemap.xml; run npm run build first.")

    sitemap_root = ET.parse(SITEMAP).getroot()
    urls = [
        item.findtext("s:loc", namespaces=SITEMAP_NS)
        for item in sitemap_root.findall("s:url", SITEMAP_NS)
    ]
    urls = [url for url in urls if url]
    if not urls:
        raise SystemExit("Sitemap has no URLs.")
    site_origin = f"{urlparse(urls[0]).scheme}://{urlparse(urls[0]).netloc}"
    if any(f"{urlparse(url).scheme}://{urlparse(url).netloc}" != site_origin for url in urls):
        raise SystemExit("Sitemap URLs do not share one origin.")

    handler = partial(QuietHandler, directory=str(ROOT / "dist"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    local_origin = f"http://127.0.0.1:{server.server_port}"

    failures = []
    records = {}
    if len(urls) != len(set(urls)):
        failures.append("Sitemap contains duplicate URLs.")
    try:
        for url in urls:
            path = route_path(url)
            try:
                with urlopen(local_origin + path, timeout=10) as response:
                    status = response.status
                    markup = response.read().decode("utf-8", errors="replace")
                if status != 200:
                    failures.append(f"{url}: HTTP {status}")
                    continue
            except Exception as error:
                failures.append(f"{url}: load failed: {error}")
                continue

            data = PageParser().feed(markup)
            title = data["title"].strip()
            description = data["description"].strip()
            canonical = data["canonicals"][0] if len(data["canonicals"]) == 1 else ""
            if len(data["canonicals"]) != 1 or canonical != url:
                failures.append(f"{url}: canonical must be unique and match sitemap URL")
            if not any(href == canonical for _, href in data["hreflang"]):
                failures.append(f"{url}: missing self-referencing hreflang")
            if len(data["headings"]["h1"]) != 1:
                failures.append(f"{url}: expected exactly one H1, found {len(data['headings']['h1'])}")
            if not title or len(title) > 60:
                failures.append(f"{url}: title length must be 1-60, found {len(title)}")
            if not description or len(description) > 160:
                failures.append(f"{url}: description length must be 1-160, found {len(description)}")
            if not data["json_ld"] or data["json_errors"]:
                failures.append(f"{url}: missing or invalid JSON-LD ({'; '.join(data['json_errors'])})")

            internal_links = set()
            for href in data["links"]:
                resolved = urlparse(href)
                if resolved.scheme and resolved.netloc != urlparse(site_origin).netloc:
                    continue
                if resolved.netloc and resolved.netloc != urlparse(site_origin).netloc:
                    continue
                if resolved.path:
                    internal_links.add(route_path(site_origin + resolved.path))
            records[path] = {
                **data,
                "url": url,
                "title": title,
                "description": description,
                "canonical": canonical,
                "internal_links": internal_links,
                "schema_types": sorted(set().union(*(schema_types(item) for item in data["json_ld"]))),
                "words": len(WORD_RE.findall(" ".join(data["text"]))),
            }
    finally:
        server.shutdown()
        server.server_close()

    sitemap_paths = set(records)
    title_urls = defaultdict(list)
    description_urls = defaultdict(list)
    for path, record in records.items():
        title_urls[record["title"]].append(record["url"])
        description_urls[record["description"]].append(record["url"])
        record["links_out"] = sorted(record["internal_links"] & sitemap_paths)
        record["links_in"] = sorted(
            source for source, other in records.items()
            if path in other["internal_links"] and source != path
        )
    failures.extend(
        f"Duplicate title {title!r}: {', '.join(duplicates)}"
        for title, duplicates in title_urls.items() if len(duplicates) > 1
    )
    failures.extend(
        f"Duplicate description: {', '.join(duplicates)}"
        for duplicates in description_urls.values() if len(duplicates) > 1
    )

    if args.inventory:
        output = Path(args.inventory)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=[
                "url", "title", "description", "canonical", "hreflang", "robots",
                "h1", "h2", "h3", "word_count", "schema_types", "image_alt_text",
                "internal_links_in", "internal_links_out",
            ])
            writer.writeheader()
            for record in records.values():
                writer.writerow({
                    "url": record["url"],
                    "title": record["title"],
                    "description": record["description"],
                    "canonical": record["canonical"],
                    "hreflang": json.dumps(record["hreflang"], ensure_ascii=False),
                    "robots": "; ".join(record["robots"]),
                    "h1": " | ".join(x.strip() for x in record["headings"]["h1"]),
                    "h2": " | ".join(x.strip() for x in record["headings"]["h2"]),
                    "h3": " | ".join(x.strip() for x in record["headings"]["h3"]),
                    "word_count": record["words"],
                    "schema_types": ", ".join(record["schema_types"]),
                    "image_alt_text": json.dumps(record["images"], ensure_ascii=False),
                    "internal_links_in": " | ".join(site_origin + p for p in record["links_in"]),
                    "internal_links_out": " | ".join(site_origin + p for p in record["links_out"]),
                })

    print(f"Checked {len(records)}/{len(urls)} sitemap URLs from the local production build.")
    if args.inventory:
        print(f"Inventory: {args.inventory}")
    if failures:
        print("\n".join(f"FAIL {failure}" for failure in failures))
        raise SystemExit(1)
    print("PASS: page loads, one H1, self-canonical, self-hreflang, valid JSON-LD, title <=60, description <=160.")


if __name__ == "__main__":
    main()
