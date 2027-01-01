# adultdetector

Detects **only exact matches** (`confidence == "EXACT"`) between studio URLs and 3rd-party URLs, and saves the results to `exact_matches.json` in the exact `voedatabase.json` format.

## Output format (`exact_matches.json`)

```json
[
{
  "slno": 1, "voe_title": "1", "voe_link": "",
  "studio_url": "https://...",
  "studio_thumbnail": "https://...", "download_url": "https://...",
  "studio_title": "...",
  "models": ["..."], "studio_subsite": "...",
  "runtime": "43:00", "file_size": "", "max_resolution": "",
  "match_rates": {"models": "28.0/35.0", "upload_date": "30.0/30.0", "duration": "30.0/30.0", "title": "24.4/30.0", "thumbnail": "25.0/25.0", "total_score": 154.38, "confidence": "EXACT"},
  "studio_upload_date": "Nov 10, 2026", "voe_upload_date": ""
}
]
```

## Usage

```bash
pip install -r requirements.txt
python detect_exact_matches.py --studio naughtyamerica --max-urls 30 --output exact_matches.json
```

Or run the **Exact Match Detector (voedatabase.json Format)** workflow from GitHub Actions.
