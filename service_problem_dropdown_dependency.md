# Service Problem dropdown dependency

The form uses jQuery UI autocomplete. It retrieves every list on demand; it is not a Java application and the choices are not present in the initial HTML.

For the inspected work order, use this dependency order:

1. `SITE_ID` → `GET /oilpm/Services/GetFunctionalLoc?q=O-SS&site_id={SITE_ID}`
2. `FUNCTIONAL_LOC` → `GET /oilpm/Services/GetEquipment?q={FUNCTIONAL_LOC}`
3. Object Part type → `GET /oilpm/Services/GetPROBLEM_TYPE?q=xxnl`
4. Object Part item → `GET /oilpm/Services/GetPROBLEM_RESOLVE?q={PROBLEM_TYPE}`
5. Damage category → `GET /oilpm/Services/GetPROBLEM_RESOLVE?q={OBJECT_PART_ITEM}`
6. Damage detail → `GET /oilpm/Services/GetPROBLEM_DETAIL?q={DAMAGE}`
7. Cause Code → `GET /oilpm/Services/GetPROBLEM_RESOLVE?q={OBJECT_PART_ITEM}`
8. Cause detail → `GET /oilpm/Services/GetPROBLEM_CAUSE?q={DAMAGE}`
9. Activity → `GET /oilpm/Services/GetPROBLEM_RESOLVE?q={OBJECT_PART_ITEM}`
10. Activity detail → `GET /oilpm/Services/GetPROBLEM_RESOLVE_DETAILS?q={DAMAGE}`

The API requests require an authenticated browser session. Do not scrape this form by reading initial HTML alone; follow the dependency chain and retain both display text and hidden ID/key fields returned by every selection.
