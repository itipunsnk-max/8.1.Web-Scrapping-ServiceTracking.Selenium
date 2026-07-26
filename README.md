# Service Problem dropdown exporter

`scrape_service_problem_dropdowns.py` exports every raw JSON list reachable from the Service Problem dialog. It follows the API dependency order rather than attempting to scrape only the visible dropdown options.

For a Thai walkthrough of the program, every API/data dependency, and Mermaid diagrams, see [PROGRAM_GUIDE_TH.md](PROGRAM_GUIDE_TH.md).

## Run

### Recommended: run directly in logged-in Chrome (no Python required)

1. Open the Service Details page in Chrome and log in.
2. Press `F12` → **Sources** → **Snippets** → **New snippet**.
3. Copy all content from `service_problem_exporter.js`, paste it into the snippet, and press `Ctrl+Enter`.

It downloads `service_problem_dropdowns_full.json`. It does not type into or change the form dropdowns.

### Python version

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe .\scrape_service_problem_dropdowns.py
```

This project includes its own Python environment in `.venv`; use the commands
above so it works even when `python` is not installed in the system PATH.

Chrome opens at the service page. Log in normally, return to the terminal, and press Enter. The exporter performs only authenticated `GET` calls and writes `service_problem_dropdowns_full.json`.

It does not type into, clear, select, or submit the on-screen dropdowns. Every new request has a 20-second timeout, two retries, a 0.2-second delay, and a cache file beside the output. If a request fails or you stop the script with `Ctrl+C`, simply run the same command again; completed requests are reused.

For a slower, less intensive crawl:

```powershell
.\.venv\Scripts\python.exe .\scrape_service_problem_dropdowns.py --delay 0.5 --timeout 30
```

For an existing Chrome launched with remote debugging, attach without opening another login window:

```powershell
.\.venv\Scripts\python.exe .\scrape_service_problem_dropdowns.py --attach 127.0.0.1:9222
```

The output preserves API field names and IDs, including `PROBLEM_TYPE`, `PROBLEM_RESOLVE_ID`, `DAMAGE`, `PROB_DETAIL_ID`, `PROB_CAUSE_ID`, and `PROB_RESOLVE_DETAIL_ID` where supplied by the server.
