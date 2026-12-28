# Usage Guide

## Parameters

The `Scraper` class accepts the following parameters:

- `category` (str): The arXiv category code (e.g., `'cs'`, `'math'`, `'cond-mat'`, `'stat'`, etc.). Supports both base categories and subcategories in multiple formats:
  - Base categories: `'cs'`, `'math'`, `'stat'`, etc.
  - Subcategories with dot notation: `'cs.AI'`, `'cs.SE'`, etc.
  - Subcategories with colon notation: `'cs:AI'`, `'stat:ML'`, etc.
  - Physics legacy format: `'physics:cond-mat'`, `'physics:astro-ph'`, etc.

- `date_from` (str, optional): Starting date in format `'YYYY-MM-DD'`. Defaults to the first day of the current month.

- `date_until` (str, optional): End date in format `'YYYY-MM-DD'`. Defaults to today's date.

- `t` (int, optional): Waiting time in seconds between retries on HTTP 503 errors. Default: `30`.

- `timeout` (int, optional): Maximum time in seconds for the entire scraping operation. Default: `300`.

- `filters` (dict, optional): Dictionary to filter results. Keys can be: `'title'`, `'abstract'`, `'authors'`, `'categories'`, or `'affiliation'`. Values are lists of words to match (case-insensitive substring match). Default: `None` (no filtering).

- `filter_mode` (str, optional): How `filters` are combined. One of:
  - `'any'` *(default)*: Match if any word in any key matches (logical OR).
  - `'all'`: Match if every word in every key matches (logical AND).
  - `'all_keys'`: Match if every key has at least one matching word (OR within each key, AND across keys).

- `filter_func` (callable, optional): Custom predicate taking a record dict and returning `bool`. When both `filters` and `filter_func` are provided, they are combined with logical AND (`filter_func` only runs on records that pass `filters`).

- `lowercase` (bool, optional): Lowercase extracted text fields (`title`, `abstract`, `authors`, `affiliation`, `categories`, `doi`). Default: `True` (for backwards compatibility). Pass `False` to preserve original casing.

- `raise_on_error` (bool, optional): Raise exceptions (including non-`noRecordsMatch` OAI-PMH `<error>` responses and XML parse failures) instead of logging and returning partial results. Default: `False`.

- `user_agent` (str, optional): Custom `User-Agent` header sent on OAI-PMH requests. Default: `'arxivscraper (+https://github.com/Mahdisadjadi/arxivscraper)'`.

## Output

The `scrape()` method returns a list of dictionaries. For large date ranges, use `iter_records()` or the existing `iter_scrape()` to consume one record at a time. Each dictionary represents a paper with the following fields:

- `id`: arXiv ID
- `title`: Paper title
- `abstract`: Paper abstract
- `categories`: arXiv categories
- `authors`: List of author names
- `affiliation`: List of author affiliations
- `doi`: Digital Object Identifier
- `created`: Creation date
- `updated`: Last updated date
- `url`: URL to the paper on arXiv

Example with pandas DataFrame:

```python
import pandas as pd

output = scraper.scrape()
df = pd.DataFrame(output)
```

## Streaming records

```python
from arxivscraper import Scraper

def progress(processed, estimated_total):
    print(f"Read {processed} of {estimated_total or '?'} records")

scraper = Scraper(category="stat")
for paper in scraper.iter_records(progress_callback=progress, deduplicate=True):
    print(paper["id"], paper["title"])
```

The scraper downloads and parses one XML page at a time. It converts records
to dictionaries and applies filters as you request them. Stopping early skips
the rest of the page and any later requests.

Both options are per iteration. `deduplicate=True` stores the IDs seen so
far and keeps the first matching record per nonempty ID. By default the
scraper keeps duplicates and does not store IDs.

The optional callback runs after each completed page.
Progress counts server records, including deleted entries, duplicates and
records excluded by filters. The server's [OAI-PMH estimate](https://www.openarchives.org/OAI/openarchivesprotocol.html#FlowControl)
is `None` until a valid `completeListSize` arrives and may change between pages.
Exceptions from your callback propagate to the caller.

## Filtering Results

To filter results based on specific criteria, pass a `filters` dictionary. By default (`filter_mode='any'`), filters use logical OR, so records matching any of the specified words in a filter key will be included:

```python
import arxivscraper

scraper = arxivscraper.Scraper(
    category='stat',
    date_from='2017-08-01',
    date_until='2017-08-10',
    filters={
        'categories': ['stat.ml'],
        'abstract': ['learning'],
    },
)
output = scraper.scrape()
```

This will return papers in the Statistics category where either the category includes `'stat.ml'` OR the abstract contains `'learning'`.

### Filter Modes

Use `filter_mode` to control how multiple filter keys and keywords are combined:

```python
# Match papers in stat.ml OR cs.lg whose abstract mentions 'learning' OR 'bayesian'
scraper = arxivscraper.Scraper(
    category='stat',
    date_from='2017-08-01',
    date_until='2017-08-10',
    filters={
        'categories': ['stat.ml', 'cs.lg'],
        'abstract': ['learning', 'bayesian'],
    },
    filter_mode='all_keys',
)

# Match papers whose abstract contains BOTH 'language model' AND 'pre-training'
scraper = arxivscraper.Scraper(
    category='cs',
    date_from='2024-01-01',
    date_until='2024-01-07',
    filters={'abstract': ['language model', 'pre-training']},
    filter_mode='all',
)
```

### Custom Filter Function

For more complex logic, pass `filter_func`. When combined with `filters`, both must pass (logical AND):

```python
import arxivscraper


def filter_func(record):
    abstract = record['abstract']
    has_lm = any(k in abstract for k in ['language model', 'llm', 'nlp'])
    has_pretrain = any(k in abstract for k in ['pre-training', 'pretraining', 'pretrained'])
    return has_lm and has_pretrain


scraper = arxivscraper.Scraper(
    category='cs',
    date_from='2024-01-01',
    date_until='2024-01-07',
    filters={'categories': ['cs.AI', 'cs.LG', 'cs.CL']},
    filter_func=filter_func,
)
output = scraper.scrape()
```

## Command-Line Interface

Installing the package exposes an `arxivscraper` command that streams results as JSONL (default) or CSV:

```bash
# Stream JSONL to stdout
arxivscraper --category cond-mat.soft --date_from 2025-01-01 --date_until 2025-01-05

# Write CSV with preserved casing and strict error handling
arxivscraper \
  --category cs.LG \
  --date_from 2025-01-01 \
  --date_until 2025-01-05 \
  --filters '{"abstract": ["diffusion"]}' \
  --filter-mode all_keys \
  --preserve-case \
  --raise-on-error \
  --output papers.csv
```
