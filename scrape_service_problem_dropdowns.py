"""Export every value exposed by the Service Problem dependent dropdown APIs.

The program only makes authenticated GET requests from inside a Chrome session.
It never submits the Service Problem form and never calls a POST endpoint.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from selenium import webdriver
from selenium.common.exceptions import JavascriptException, WebDriverException
from selenium.webdriver.support.ui import WebDriverWait


DEFAULT_SERVICE_URL = (
    "https://tracking.pttplc.com/oilpm/Services/"
    "OILPMServicesDetails?SERVICE_NO=OILPM260718055"
)


class ApiReader:
    """Calls same-origin JSON endpoints through the currently logged-in page."""

    def __init__(
        self,
        driver: webdriver.Chrome,
        *,
        delay_seconds: float,
        timeout_seconds: int,
        retries: int,
        cache_path: Path,
        resume: bool,
    ) -> None:
        self.driver = driver
        self.delay_seconds = delay_seconds
        self.timeout_seconds = timeout_seconds
        self.retries = retries
        self.cache_path = cache_path
        self._requests_since_checkpoint = 0
        self._cache: dict[str, list[dict[str, Any]]] = {}
        if resume and cache_path.exists():
            self._cache = json.loads(cache_path.read_text(encoding="utf-8"))
            print(f"Resuming from {len(self._cache)} cached API responses.")

    def _cache_key(self, endpoint: str, params: dict[str, str]) -> str:
        return f"{endpoint}?{urlencode(sorted(params.items()))}"

    def save_checkpoint(self) -> None:
        temporary_path = self.cache_path.with_suffix(self.cache_path.suffix + ".tmp")
        temporary_path.write_text(json.dumps(self._cache, ensure_ascii=False), encoding="utf-8")
        temporary_path.replace(self.cache_path)

    def _read_once(self, endpoint: str, params: dict[str, str]) -> list[dict[str, Any]]:
        script = """
            const done = arguments[arguments.length - 1];
            const endpoint = arguments[0];
            const params = arguments[1];
            const timeoutMs = arguments[2];
            const controller = new AbortController();
            const timer = setTimeout(() => controller.abort(), timeoutMs);
            let completed = false;
            const finish = value => {
              if (!completed) {
                completed = true;
                clearTimeout(timer);
                done(value);
              }
            };
            const url = new URL(endpoint, window.location.origin);
            for (const [key, value] of Object.entries(params)) {
              url.searchParams.set(key, value);
            }
            fetch(url.toString(), {
              method: 'GET',
              credentials: 'same-origin',
              headers: { 'Accept': 'application/json' },
              signal: controller.signal
            })
              .then(async response => {
                const body = await response.text();
                if (!response.ok) {
                  throw new Error(`HTTP ${response.status}: ${body.slice(0, 500)}`);
                }
                try {
                  finish({ ok: true, data: JSON.parse(body) });
                } catch (_) {
                  finish({ ok: false, error: `Expected JSON but received: ${body.slice(0, 500)}` });
                }
              })
              .catch(error => finish({ ok: false, error: String(error) }));
        """
        result = self.driver.execute_async_script(
            script, endpoint, params, self.timeout_seconds * 1000
        )
        if not isinstance(result, dict) or not result.get("ok"):
            message = result.get("error") if isinstance(result, dict) else repr(result)
            raise RuntimeError(f"GET {endpoint} failed: {message}")
        data = result["data"]
        if not isinstance(data, list):
            raise RuntimeError(f"GET {endpoint} returned {type(data).__name__}, not a list")
        return data

    def get(self, endpoint: str, **params: str) -> list[dict[str, Any]]:
        request_params = {key: str(value) for key, value in params.items()}
        cache_key = self._cache_key(endpoint, request_params)
        if cache_key in self._cache:
            return self._cache[cache_key]

        for attempt in range(1, self.retries + 2):
            try:
                if self.delay_seconds:
                    time.sleep(self.delay_seconds)
                print(f"[{len(self._cache) + 1}] {cache_key}")
                data = self._read_once(endpoint, request_params)
                self._cache[cache_key] = data
                self._requests_since_checkpoint += 1
                if self._requests_since_checkpoint >= 10:
                    self.save_checkpoint()
                    self._requests_since_checkpoint = 0
                return data
            except (JavascriptException, RuntimeError, WebDriverException) as error:
                if attempt > self.retries:
                    self.save_checkpoint()
                    raise RuntimeError(f"Request failed after {attempt} attempts: {cache_key}") from error
                wait_seconds = min(2**attempt, 15)
                print(f"  retry {attempt}/{self.retries} after {wait_seconds}s: {error}", file=sys.stderr)
                time.sleep(wait_seconds)
        raise AssertionError("unreachable")


def text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def read_site_id(driver: webdriver.Chrome, supplied_site_id: str | None) -> str:
    if supplied_site_id:
        return supplied_site_id
    site_id = driver.execute_script("return document.querySelector('#SITE_ID')?.value || '';")
    if not site_id:
        raise RuntimeError("Unable to find #SITE_ID. Open a Service detail page or pass --site-id.")
    return text(site_id)


def crawl(reader: ApiReader, site_id: str) -> dict[str, Any]:
    functional_locations = reader.get("/oilpm/Services/GetFunctionalLoc", q="O-SS", site_id=site_id)
    result: dict[str, Any] = {
        "site_id": site_id,
        "functional_locations": [],
        "problem_types": reader.get("/oilpm/Services/GetPROBLEM_TYPE", q="xxnl"),
    }

    for functional_location in functional_locations:
        functional_code = text(functional_location.get("TPLNR"))
        result["functional_locations"].append(
            {
                "functional_location": functional_location,
                "equipment": (
                    reader.get("/oilpm/Services/GetEquipment", q=functional_code)
                    if functional_code
                    else []
                ),
            }
        )

    # Each problem type produces Object Part items.  Their DAMAGE field is the
    # key required by the remaining dependent dropdowns.
    result["problem_type_dependencies"] = []
    for problem_type in result["problem_types"]:
        problem_type_code = text(problem_type.get("PROBLEM_TYPE"))
        object_parts = (
            reader.get("/oilpm/Services/GetPROBLEM_RESOLVE", q=problem_type_code)
            if problem_type_code
            else []
        )
        object_part_rows = []
        for object_part in object_parts:
            damage_key = text(object_part.get("DAMAGE"))
            # The form uses this same API for Object Part, Damage, Cause Code,
            # and Activity.  Keep its raw response once under each source key.
            resolves = (
                reader.get("/oilpm/Services/GetPROBLEM_RESOLVE", q=damage_key)
                if damage_key
                else []
            )
            object_part_rows.append(
                {
                    "object_part": object_part,
                    "damage_key": damage_key,
                    "damage_and_cause_and_activity_options": resolves,
                    "damage_details": (
                        reader.get("/oilpm/Services/GetPROBLEM_DETAIL", q=damage_key)
                        if damage_key
                        else []
                    ),
                    "cause_details": (
                        reader.get("/oilpm/Services/GetPROBLEM_CAUSE", q=damage_key)
                        if damage_key
                        else []
                    ),
                    "activity_details": (
                        reader.get("/oilpm/Services/GetPROBLEM_RESOLVE_DETAILS", q=damage_key)
                        if damage_key
                        else []
                    ),
                }
            )
        result["problem_type_dependencies"].append(
            {
                "problem_type": problem_type,
                "object_parts": object_part_rows,
            }
        )
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--service-url", default=DEFAULT_SERVICE_URL)
    parser.add_argument("--site-id", help="Use this when the opened page does not contain #SITE_ID.")
    parser.add_argument(
        "--output",
        default="service_problem_dropdowns_full.json",
        type=Path,
        help="JSON output path (default: service_problem_dropdowns_full.json)",
    )
    parser.add_argument(
        "--attach",
        metavar="HOST:PORT",
        help="Attach to a Chrome instance started with --remote-debugging-port, e.g. 127.0.0.1:9222.",
    )
    parser.add_argument("--delay", type=float, default=0.2, help="Seconds between new API requests.")
    parser.add_argument("--timeout", type=int, default=20, help="Timeout per API request in seconds.")
    parser.add_argument("--retries", type=int, default=2, help="Retries after a failed API request.")
    parser.add_argument(
        "--no-resume", action="store_true", help="Ignore an existing cache file and start over."
    )
    return parser.parse_args()


def start_browser(attach_address: str | None) -> webdriver.Chrome:
    options = webdriver.ChromeOptions()
    if attach_address:
        options.add_experimental_option("debuggerAddress", attach_address)
    return webdriver.Chrome(options=options)


def main() -> int:
    args = parse_args()
    try:
        driver = start_browser(args.attach)
    except WebDriverException as error:
        print(f"Unable to start Chrome: {error}", file=sys.stderr)
        return 2

    try:
        if not args.attach:
            driver.get(args.service_url)
            print("Log in to the PTT service page in the Chrome window, then press Enter here.")
            input()
        else:
            print("Using the attached Chrome session. Ensure it is logged in and on the service page.")

        driver.set_script_timeout(args.timeout + 5)
        WebDriverWait(driver, 30).until(
            lambda active_driver: active_driver.execute_script("return document.readyState") == "complete"
        )
        site_id = read_site_id(driver, args.site_id)
        print(f"Crawling all dependent dropdown APIs for SITE_ID={site_id} ...")
        cache_path = args.output.with_suffix(args.output.suffix + ".cache.json")
        reader = ApiReader(
            driver,
            delay_seconds=max(args.delay, 0),
            timeout_seconds=max(args.timeout, 1),
            retries=max(args.retries, 0),
            cache_path=cache_path,
            resume=not args.no_resume,
        )
        payload = {
            "exported_at_utc": datetime.now(timezone.utc).isoformat(),
            "service_url": driver.current_url,
            "data": crawl(reader, site_id),
        }
        args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        reader.save_checkpoint()
        print(f"Saved: {args.output.resolve()}")
        return 0
    except KeyboardInterrupt:
        print("Stopped safely. Re-run the same command to resume from its cache.", file=sys.stderr)
        return 130
    except (JavascriptException, RuntimeError, WebDriverException) as error:
        print(f"Export failed: {error}", file=sys.stderr)
        return 1
    finally:
        if not args.attach:
            driver.quit()


if __name__ == "__main__":
    raise SystemExit(main())
