#!/usr/bin/env python3
"""
Book Researcher: Scrapes best-book lists from Goodreads, NY Times, and other
sources, then aggregates results with mention counts.
"""

import json
import re
import time
import argparse
from collections import defaultdict
from datetime import datetime

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    print("Missing dependencies. Run: pip install requests beautifulsoup4")
    raise

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)


# ---------------------------------------------------------------------------
# Source scrapers
# ---------------------------------------------------------------------------

def fetch_nytimes_bestsellers() -> list[dict]:
    """NY Times Combined Print & E-Book Fiction + Nonfiction lists."""
    books = []
    lists_to_fetch = [
        ("combined-print-and-e-book-fiction", "Fiction"),
        ("combined-print-and-e-book-nonfiction", "Nonfiction"),
        ("hardcover-fiction", "Fiction"),
        ("hardcover-nonfiction", "Nonfiction"),
        ("paperback-trade-fiction", "Fiction"),
        ("advice-how-to-and-miscellaneous", "Nonfiction"),
    ]
    base = "https://www.nytimes.com/books/best-sellers"
    for list_name, genre in lists_to_fetch:
        url = f"{base}/{list_name}/"
        try:
            resp = SESSION.get(url, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            # NY Times uses structured data
            for script in soup.find_all("script", type="application/ld+json"):
                try:
                    data = json.loads(script.string or "")
                    items = data if isinstance(data, list) else [data]
                    for item in items:
                        if item.get("@type") == "ItemList":
                            for el in item.get("itemListElement", []):
                                book = el.get("item", {})
                                title = book.get("name", "").strip()
                                author = ""
                                for a in book.get("author", []):
                                    author = a.get("name", "").strip()
                                    break
                                if title:
                                    books.append({
                                        "title": title,
                                        "author": author,
                                        "genre": genre,
                                        "source": "NY Times Bestsellers",
                                        "list": list_name,
                                    })
                except (json.JSONDecodeError, AttributeError):
                    pass
            # Fallback: scrape visible headings
            if not any(b["source"] == "NY Times Bestsellers" for b in books):
                for h3 in soup.select("h3.css-5pe77f, h3[class*='book-title']"):
                    title = h3.get_text(strip=True)
                    if title:
                        books.append({
                            "title": title,
                            "author": "",
                            "genre": genre,
                            "source": "NY Times Bestsellers",
                            "list": list_name,
                        })
        except requests.RequestException as e:
            print(f"  [warn] NY Times {list_name}: {e}")
        time.sleep(0.5)
    return books


def fetch_goodreads_choice_awards(year: int = 2024) -> list[dict]:
    """Goodreads Choice Awards winners & nominees."""
    books = []
    url = f"https://www.goodreads.com/choiceawards/best-books-{year}"
    try:
        resp = SESSION.get(url, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for item in soup.select("div.category__winnerImageContainer, div.resultShown"):
            title_el = item.select_one("img[alt]")
            if title_el:
                title = title_el.get("alt", "").strip()
                if title:
                    books.append({
                        "title": title,
                        "author": "",
                        "source": "Goodreads Choice Awards",
                        "list": f"best-books-{year}",
                    })
    except requests.RequestException as e:
        print(f"  [warn] Goodreads Choice Awards: {e}")
    return books


def fetch_goodreads_listopia(list_url: str, list_name: str) -> list[dict]:
    """Generic Goodreads Listopia scraper."""
    books = []
    try:
        resp = SESSION.get(list_url, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for item in soup.select("td[width='100%']"):
            title_el = item.select_one("a.bookTitle span[itemprop='name']")
            author_el = item.select_one("a.authorName span[itemprop='name']")
            if title_el:
                books.append({
                    "title": title_el.get_text(strip=True),
                    "author": author_el.get_text(strip=True) if author_el else "",
                    "source": "Goodreads Listopia",
                    "list": list_name,
                })
    except requests.RequestException as e:
        print(f"  [warn] Goodreads Listopia ({list_name}): {e}")
    return books


def fetch_amazon_bestsellers() -> list[dict]:
    """Amazon Best Sellers in Books."""
    books = []
    urls = [
        ("https://www.amazon.com/Best-Sellers-Books/zgbs/books/", "All Books"),
        ("https://www.amazon.com/Best-Sellers-Books-Fiction/zgbs/books/3/", "Fiction"),
        ("https://www.amazon.com/Best-Sellers-Books-Nonfiction/zgbs/books/4/", "Nonfiction"),
    ]
    for url, list_name in urls:
        try:
            resp = SESSION.get(url, timeout=15)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")
            for item in soup.select("div.zg-item-immersion, span.zg-text-center-align"):
                title_el = item.select_one("div.p13n-sc-truncated, span.a-size-small.a-color-base")
                if title_el:
                    title = title_el.get_text(strip=True)
                    if title and len(title) > 2:
                        books.append({
                            "title": title,
                            "author": "",
                            "source": "Amazon Best Sellers",
                            "list": list_name,
                        })
        except requests.RequestException as e:
            print(f"  [warn] Amazon Best Sellers ({list_name}): {e}")
        time.sleep(0.5)
    return books


def fetch_publishers_weekly() -> list[dict]:
    """Publishers Weekly Bestseller Lists."""
    books = []
    url = "https://www.publishersweekly.com/pw/nielsen/bestsellers.html"
    try:
        resp = SESSION.get(url, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for row in soup.select("table.bestsellers tr, div.bestseller-item"):
            cells = row.find_all("td")
            if len(cells) >= 2:
                title = cells[1].get_text(strip=True)
                author = cells[2].get_text(strip=True) if len(cells) > 2 else ""
                if title:
                    books.append({
                        "title": title,
                        "author": author,
                        "source": "Publishers Weekly",
                        "list": "bestsellers",
                    })
    except requests.RequestException as e:
        print(f"  [warn] Publishers Weekly: {e}")
    return books


def fetch_time_100_best_novels() -> list[dict]:
    """TIME Magazine's 100 Best Novels."""
    books = []
    url = "https://time.com/collection/all-time-100-novels/"
    try:
        resp = SESSION.get(url, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for item in soup.select("div.taxonomy-tout, article.tout"):
            title_el = item.select_one("h3, h2, .tout__headline")
            if title_el:
                title = title_el.get_text(strip=True)
                if title:
                    books.append({
                        "title": title,
                        "author": "",
                        "source": "TIME 100 Best Novels",
                        "list": "100-best-novels",
                    })
    except requests.RequestException as e:
        print(f"  [warn] TIME 100 Best Novels: {e}")
    return books


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def normalize_title(title: str) -> str:
    """Lowercase, strip punctuation for dedup matching."""
    title = title.lower()
    title = re.sub(r"[^a-z0-9\s]", "", title)
    title = re.sub(r"\s+", " ", title).strip()
    # Strip common subtitle separators
    title = re.split(r"\s*:\s*|\s*-\s*a novel\s*$", title)[0].strip()
    return title


def aggregate(raw_books: list[dict]) -> list[dict]:
    """
    Merge duplicate titles across sources.
    Returns list sorted by mention_count desc, then title asc.
    """
    merged: dict[str, dict] = {}

    for book in raw_books:
        key = normalize_title(book["title"])
        if not key:
            continue
        if key not in merged:
            merged[key] = {
                "title": book["title"],
                "author": book.get("author", ""),
                "mention_count": 0,
                "sources": [],
                "lists": [],
            }
        entry = merged[key]
        entry["mention_count"] += 1
        src = book.get("source", "")
        lst = book.get("list", "")
        if src and src not in entry["sources"]:
            entry["sources"].append(src)
        if lst and lst not in entry["lists"]:
            entry["lists"].append(lst)
        # Prefer non-empty author
        if not entry["author"] and book.get("author"):
            entry["author"] = book["author"]

    results = sorted(
        merged.values(),
        key=lambda b: (-b["mention_count"], b["title"].lower()),
    )
    return results


# ---------------------------------------------------------------------------
# Output formatters
# ---------------------------------------------------------------------------

def format_markdown(books: list[dict], title: str = "Best Books Research") -> str:
    today = datetime.now().strftime("%B %d, %Y")
    lines = [
        f"# {title}",
        f"_Generated: {today}_",
        "",
        f"**Total unique titles found:** {len(books)}",
        "",
        "---",
        "",
        "| # | Title | Author | Mentions | Sources |",
        "|---|-------|--------|----------|---------|",
    ]
    for i, book in enumerate(books, 1):
        title_cell = book["title"]
        author_cell = book["author"] or "—"
        mention_cell = str(book["mention_count"])
        sources_cell = ", ".join(book["sources"]) if book["sources"] else "—"
        lines.append(
            f"| {i} | {title_cell} | {author_cell} | {mention_cell} | {sources_cell} |"
        )

    lines += [
        "",
        "---",
        "",
        "## Books Mentioned Multiple Times",
        "",
    ]
    multi = [b for b in books if b["mention_count"] > 1]
    if multi:
        for book in multi:
            lines.append(
                f"- **{book['title']}** ({book.get('author') or 'unknown author'}) "
                f"— mentioned **{book['mention_count']}x** across: "
                f"{', '.join(book['sources'])}"
            )
    else:
        lines.append("_No books appeared on multiple lists in this run._")

    return "\n".join(lines)


def format_json(books: list[dict]) -> str:
    return json.dumps(books, indent=2)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Research best books across Goodreads, NY Times, Amazon, etc."
    )
    parser.add_argument(
        "--output", "-o",
        default="books.md",
        help="Output file path (default: books.md)",
    )
    parser.add_argument(
        "--format", "-f",
        choices=["markdown", "json"],
        default="markdown",
        help="Output format (default: markdown)",
    )
    parser.add_argument(
        "--year", "-y",
        type=int,
        default=2024,
        help="Year for Goodreads Choice Awards (default: 2024)",
    )
    parser.add_argument(
        "--sources",
        nargs="+",
        choices=["nytimes", "goodreads", "amazon", "pw", "time"],
        default=["nytimes", "goodreads", "amazon", "pw", "time"],
        help="Which sources to query",
    )
    args = parser.parse_args()

    all_books: list[dict] = []

    source_map = {
        "nytimes": ("NY Times Bestsellers", fetch_nytimes_bestsellers),
        "goodreads": ("Goodreads", lambda: (
            fetch_goodreads_choice_awards(args.year) +
            fetch_goodreads_listopia(
                "https://www.goodreads.com/list/show/1.Best_Books_Ever",
                "best-books-ever",
            ) +
            fetch_goodreads_listopia(
                "https://www.goodreads.com/list/show/6.Best_Books_of_the_Decade_2010_s",
                "best-books-2010s",
            )
        )),
        "amazon": ("Amazon Best Sellers", fetch_amazon_bestsellers),
        "pw": ("Publishers Weekly", fetch_publishers_weekly),
        "time": ("TIME 100 Best Novels", fetch_time_100_best_novels),
    }

    for key in args.sources:
        label, fetcher = source_map[key]
        print(f"Fetching {label}...")
        results = fetcher()
        print(f"  → {len(results)} entries")
        all_books.extend(results)

    print(f"\nAggregating {len(all_books)} raw entries...")
    aggregated = aggregate(all_books)
    print(f"  → {len(aggregated)} unique titles")

    if args.format == "json":
        output = format_json(aggregated)
    else:
        output = format_markdown(aggregated)

    with open(args.output, "w", encoding="utf-8") as f:
        f.write(output)

    print(f"\nSaved to: {args.output}")

    # Quick summary to stdout
    print("\nTop 10 most-mentioned books:")
    for i, book in enumerate(aggregated[:10], 1):
        author = f" by {book['author']}" if book["author"] else ""
        mentions = f" ({book['mention_count']}x)" if book["mention_count"] > 1 else ""
        print(f"  {i:2}. {book['title']}{author}{mentions}")


if __name__ == "__main__":
    main()
