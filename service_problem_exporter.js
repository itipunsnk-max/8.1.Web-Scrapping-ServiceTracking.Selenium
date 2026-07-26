/*
 * Run this file as a Chrome DevTools Snippet while logged in to
 * https://tracking.pttplc.com/oilpm/Services/OILPMServicesDetails?... .
 * It performs GET requests only and downloads service_problem_dropdowns_full.json.
 */
(async () => {
  const CONFIG = { delayMs: 500, timeoutMs: 30_000, retries: 2 };
  const cache = new Map();
  let requestCount = 0;

  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  const text = value => value == null ? "" : String(value).trim();
  const endpointKey = (endpoint, params) => {
    const url = new URL(endpoint, location.origin);
    Object.entries(params).sort(([a], [b]) => a.localeCompare(b))
      .forEach(([key, value]) => url.searchParams.set(key, value));
    return url.pathname + url.search;
  };

  async function getJson(endpoint, params = {}) {
    const key = endpointKey(endpoint, params);
    if (cache.has(key)) return cache.get(key);

    for (let attempt = 0; attempt <= CONFIG.retries; attempt += 1) {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), CONFIG.timeoutMs);
      try {
        await pause(CONFIG.delayMs);
        requestCount += 1;
        console.log(`[${requestCount}] ${key}`);
        const response = await fetch(key, {
          method: "GET",
          credentials: "same-origin",
          headers: { Accept: "application/json" },
          signal: controller.signal
        });
        const body = await response.text();
        if (!response.ok) throw new Error(`HTTP ${response.status}: ${body.slice(0, 300)}`);
        const data = JSON.parse(body);
        if (!Array.isArray(data)) throw new Error(`Expected JSON array: ${body.slice(0, 300)}`);
        cache.set(key, data);
        return data;
      } catch (error) {
        if (attempt === CONFIG.retries) throw new Error(`${key} failed: ${error.message}`);
        const waitMs = Math.min(2 ** (attempt + 1) * 1000, 15_000);
        console.warn(`Retry ${attempt + 1}/${CONFIG.retries} in ${waitMs / 1000}s`, error);
        await pause(waitMs);
      } finally {
        clearTimeout(timeout);
      }
    }
    throw new Error("Unreachable");
  }

  async function getSiteId() {
    const displayed = document.querySelector("#SITE_ID")?.value;
    if (displayed) return displayed;

    const createLink = document.querySelector('a[href*="/ServiceProblems/Create?SERVICE_ID="]');
    if (!createLink) throw new Error("Open a Service Details page that has the + button in รายการแจ้งซ่อม.");

    const formHtml = await (await fetch(createLink.href, { credentials: "same-origin" })).text();
    const form = new DOMParser().parseFromString(formHtml, "text/html");
    const siteId = form.querySelector("#SITE_ID")?.value;
    if (!siteId) throw new Error("Could not read SITE_ID from the Service Problem form.");
    return siteId;
  }

  async function crawl(siteId) {
    const functionalLocations = await getJson("/oilpm/Services/GetFunctionalLoc", {
      q: "O-SS", site_id: siteId
    });
    const problemTypes = await getJson("/oilpm/Services/GetPROBLEM_TYPE", { q: "xxnl" });

    const functionalLocationRows = [];
    for (const functionalLocation of functionalLocations) {
      const code = text(functionalLocation.TPLNR);
      functionalLocationRows.push({
        functional_location: functionalLocation,
        equipment: code ? await getJson("/oilpm/Services/GetEquipment", { q: code }) : []
      });
    }

    const problemTypeRows = [];
    for (const problemType of problemTypes) {
      const typeCode = text(problemType.PROBLEM_TYPE);
      const objectParts = typeCode
        ? await getJson("/oilpm/Services/GetPROBLEM_RESOLVE", { q: typeCode })
        : [];
      const objectPartRows = [];
      for (const objectPart of objectParts) {
        const damageKey = text(objectPart.DAMAGE);
        objectPartRows.push({
          object_part: objectPart,
          damage_key: damageKey,
          damage_and_cause_and_activity_options: damageKey
            ? await getJson("/oilpm/Services/GetPROBLEM_RESOLVE", { q: damageKey }) : [],
          damage_details: damageKey
            ? await getJson("/oilpm/Services/GetPROBLEM_DETAIL", { q: damageKey }) : [],
          cause_details: damageKey
            ? await getJson("/oilpm/Services/GetPROBLEM_CAUSE", { q: damageKey }) : [],
          activity_details: damageKey
            ? await getJson("/oilpm/Services/GetPROBLEM_RESOLVE_DETAILS", { q: damageKey }) : []
        });
      }
      problemTypeRows.push({ problem_type: problemType, object_parts: objectPartRows });
    }

    return { site_id: siteId, functional_locations: functionalLocationRows, problem_types: problemTypes,
      problem_type_dependencies: problemTypeRows };
  }

  try {
    const siteId = await getSiteId();
    console.log(`Starting full export for SITE_ID=${siteId}`);
    const output = {
      exported_at_utc: new Date().toISOString(),
      service_url: location.href,
      data: await crawl(siteId)
    };
    const blob = new Blob([JSON.stringify(output, null, 2)], { type: "application/json" });
    const download = document.createElement("a");
    download.href = URL.createObjectURL(blob);
    download.download = "service_problem_dropdowns_full.json";
    download.click();
    URL.revokeObjectURL(download.href);
    console.log(`Complete: ${requestCount} API requests. Download started.`);
  } catch (error) {
    console.error("Export stopped. No form was submitted.", error);
  }
})();
