[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.889853.svg)](https://doi.org/10.5281/zenodo.889853)
![](https://github.com/mahdisadjadi/arxivscraper/workflows/CI/badge.svg)
![](https://github.com/mahdisadjadi/arxivscraper/workflows/Publish%20to%20PyPi/badge.svg)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

# arXivScraper

A lightweight, zero-dependency Python scraper to retrieve paper metadata from arXiv.org by category and date range.

## Install

```bash
pip install arxivscraper
```

To upgrade or install from source:

```bash
pip install arxivscraper --upgrade
# or
pip install .
```

## Quickstart

```python
import arxivscraper
import pandas as pd

scraper = arxivscraper.Scraper(
    category='cond-mat',
    date_from='2017-05-27',
    date_until='2017-06-07',
)
output = scraper.scrape()
df = pd.DataFrame(output)
```

## Documentation

- **[Usage guide](https://github.com/Mahdisadjadi/arxivscraper/blob/main/docs/usage.md)** — `Scraper` parameters, output fields, filtering (`filters`, `filter_mode`, `filter_func`), and pandas examples.
- **[arXiv categories](https://github.com/Mahdisadjadi/arxivscraper/blob/main/docs/categories.md)** — top-level category codes and links to the full subcategory lists.

## Used in

`arxivscraper` has been used in peer-reviewed research, journalism, datasets, and open-source tools, including:

- **[Image2Struct](https://doi.org/10.52202/079017-3653)** (*NeurIPS 2024*, Stanford CRFM) — vendors a modified copy of `arxivscraper` in [`stanford-crfm/image2struct`](https://github.com/stanford-crfm/image2struct) to fetch arXiv sources for benchmarking vision-language models.
- **[Science journalism & computational news discovery](https://doi.org/10.1145/3637419)** (*ACM CSCW / PACM HCI 2024*) — cites `arxivscraper`.
- **[MIT Technology Review](https://www.technologyreview.com/s/612768/we-analyzed-16625-papers-to-figure-out-where-ai-is-headed-next/)** — *"We analyzed 16,625 papers to figure out where AI is headed next"* ([`karenhao/techreview_arxiv_scrape`](https://github.com/karenhao/techreview_arxiv_scrape)).
- Listed in [`awesome-web-scraping`](https://github.com/lorien/awesome-web-scraping) and [`awesome-arxiv`](https://github.com/artnitolog/awesome-arxiv).

See the **[full list](https://github.com/Mahdisadjadi/arxivscraper/blob/main/docs/used-in.md)**. Using `arxivscraper` in a paper or project? Please consider citing it or opening a PR to add it there!

## How to cite

If `arxivscraper` was useful in your work or research, please consider citing it (see also [`CITATION.cff`](https://github.com/Mahdisadjadi/arxivscraper/blob/main/CITATION.cff)):

```bibtex
@misc{msadjadi,
  author       = {Mahdi Sadjadi},
  title        = {arxivscraper},
  year         = 2017,
  doi          = {10.5281/zenodo.889853},
  url          = {https://doi.org/10.5281/zenodo.889853}
}
```

## Contributing

Ideas, bug reports, and pull requests are welcome on [GitHub](https://github.com/Mahdisadjadi/arxivscraper).

## Author & License

Created by **Mahdi Sadjadi**, 2017 ([mahdisadjadi.com](http://mahdisadjadi.com) · [@mahdisadjadi](http://twitter.com/MahdiSadjadi)).  
Released under the [MIT License](https://github.com/Mahdisadjadi/arxivscraper/blob/main/LICENSE).

## Star History

[![Star History Chart](https://api.star-history.com/svg?repos=Mahdisadjadi/arxivscraper&type=Date)](https://www.star-history.com/#Mahdisadjadi/arxivscraper&Date)
