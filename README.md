# Company Link Finder

A desktop tool that finds company social links (especially LinkedIn) starting from a company website/domain and exports results to CSV.

## Features
- Input: a company website/domain
- Extracts social links (when available):
  - LinkedIn, Instagram, Facebook, X/Twitter, YouTube
- Export results to CSV (choose save location in the UI)

## Requirements
- Python **3.10+**
- `requests`
- `beautifulsoup4`

## Install
```bash
pip install -r requirements.txt
```

## Run
```bash
python company_link_finder.py
```

## Output
CSV export path is chosen via the Save dialog.

## Build (optional: PyInstaller)
```bash
pyinstaller CompanyLinkFinder.spec
```

## License
MIT
