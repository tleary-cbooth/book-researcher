# book-research

Research best books across major lists (Goodreads, NY Times, Amazon, etc.) and generate a ranked list with mention counts.

## Usage

```
/book-research [--output books.md] [--format markdown|json] [--year 2024] [--sources nytimes goodreads amazon pw time]
```

## What it does

1. Queries multiple bestseller/best-book sources:
   - **NY Times Bestsellers** (fiction, nonfiction, combined print+e-book, paperback, how-to)
   - **Goodreads Choice Awards** (configurable year) + Listopia (Best Books Ever, Best of 2010s)
   - **Amazon Best Sellers** (all books, fiction, nonfiction)
   - **Publishers Weekly** bestsellers
   - **TIME Magazine** 100 Best Novels

2. Normalizes and deduplicates titles across sources

3. Outputs a ranked list sorted by **mention count** (how many times a book appears across lists), then alphabetically

4. Highlights books appearing on multiple lists

## Output columns

| Column | Description |
|--------|-------------|
| Title | Book title |
| Author | Author name (when available) |
| Mentions | How many times this book appeared across all sources/lists |
| Sources | Which sources mentioned this book |

## Running the script

```bash
# Install dependencies
pip install requests beautifulsoup4

# Basic run — outputs books.md
python book_researcher.py

# JSON output
python book_researcher.py --format json --output books.json

# Only query NY Times and Goodreads
python book_researcher.py --sources nytimes goodreads

# Goodreads Choice Awards for a specific year
python book_researcher.py --year 2023
```

## Notes

- All sources are scraped live; results reflect the current state of each list
- Some sources (Amazon, NY Times) may block scrapers intermittently — the script will warn and continue
- Mention count > 1 means the book appeared on multiple distinct lists/sources
