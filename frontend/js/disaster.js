(() => {
  "use strict";

  const form = document.getElementById("incident-form");
  const runButton = document.getElementById("assess-button");
  const note = document.getElementById("form-note");
  const connectionStatus = document.getElementById("connection-status");
  const exportButton = document.getElementById("export-button");
  const exportCsvButton = document.getElementById("export-csv-button");
  const list = document.getElementById("observation-list");
  const agentGrid = document.getElementById("agent-grid");
  const agentStatus = document.getElementById("agent-status");
  let currentAssessment = null;
  let mapView = { centerLat: 13.0827, centerLon: 80.2707, zoom: 1 };
  let selectedObservation = null;
  let localMapFeatures = [];
  let selectedAssetId = null;
  let currentMapResult = null;
  const assetList = document.getElementById("asset-list");
  const uploadForm = document.getElementById("upload-form");
  const artifactLinks = document.getElementById("artifact-links");
  const plannerForm = document.getElementById("response-plan-form");
  const planLayerSelect = document.getElementById("plan-layers");
  const incidentLayerSelect = document.getElementById("incident-layers");
  const planResults = document.getElementById("response-plan-results");
  const savedPlans = document.getElementById("saved-response-plans");

  const storedTheme = localStorage.getItem("disasterx-theme");
  if (storedTheme === "light") document.documentElement.dataset.theme = "light";
  const themeButton = document.getElementById("theme-toggle");
  themeButton.textContent = document.documentElement.dataset.theme === "light" ? "Dark theme" : "Light theme";
  themeButton.addEventListener("click", () => {
    const light = document.documentElement.dataset.theme !== "light";
    document.documentElement.dataset.theme = light ? "light" : "dark";
    localStorage.setItem("disasterx-theme", light ? "light" : "dark");
    themeButton.textContent = light ? "Dark theme" : "Light theme";
  });

  function updateClock() {
    document.getElementById("clock").textContent = new Intl.DateTimeFormat("en-GB", {
      hour: "2-digit", minute: "2-digit", timeZone: "UTC", timeZoneName: "short"
    }).format(new Date());
  }
  updateClock();
  window.setInterval(updateClock, 30000);

  async function connectToApi() {
    try {
      const response = await fetch("/health", { cache: "no-store", headers: { Accept: "application/json" } });
      const health = await response.json();
      if (!response.ok || health.service !== "DisasterX AI API") throw new Error("This page is connected to an older or different API.");
      const auth = await fetch("/auth/status", { cache: "no-store" }).then((r) => r.json());
      if (auth.authentication_required && !auth.authenticated) { window.location.replace("/login"); return; }
      const logout = document.getElementById("logout-button");
      if (auth.authentication_required) logout.hidden = false;
      logout.addEventListener("click", async () => { await fetch("/auth/logout", { method: "POST" }); window.location.replace("/login"); });
      connectionStatus.textContent = `LOCAL API · ${health.version}`;
      connectionStatus.classList.remove("offline");
      runButton.disabled = false;
      note.textContent = "Local API connected. The sample workflow uses transparent rules and synthetic evidence.";
      await Promise.all([refreshAssets(), refreshModelStatus()]);
    } catch (error) {
      connectionStatus.textContent = "API OFFLINE";
      connectionStatus.classList.add("offline");
      runButton.disabled = true;
      note.textContent = "Cannot reach the current API. Start the project with run_agritwin.bat, then reload this page.";
    }
  }
  connectToApi();

  async function refreshModelStatus() {
    try {
      const data = await fetch("/api/disaster/model-status", { cache: "no-store" }).then((r) => r.json());
      const badge = document.getElementById("model-status");
      badge.textContent = data.available ? "LOCAL MODEL READY" : data.status.replaceAll("_", " ");
      badge.title = data.detail;
      document.getElementById("kpi-evidence-note").textContent = data.available ? "Local ONNX inference configured" : data.detail;
    } catch { document.getElementById("model-status").textContent = "MODEL STATUS UNKNOWN"; }
  }

  function updateDetectionBreakdown(observations, agents, provenance) {
    const labelOf = (item) => String(item.class || "").toLowerCase();
    const count = (labels) => observations.filter((item) => labels.includes(labelOf(item))).length;
    const waiting = provenance === "WAITING";
    document.getElementById("count-people").textContent = waiting ? "—" : count(["person", "people", "human"]);
    document.getElementById("count-vehicles").textContent = waiting ? "—" : count(["vehicle", "car", "truck", "bus", "motorcycle"]);
    document.getElementById("count-buildings").textContent = waiting ? "—" : count(["building", "house", "building_damage"]);
    document.getElementById("count-damage").textContent = waiting ? "—" : observations.filter((item) => Boolean(item.damage_class)).length;
    document.getElementById("count-area").textContent = "Unavailable";
    document.getElementById("count-agents").textContent = waiting ? "—" : agents.filter((agent) => agent.status !== "ERROR").length;
    document.getElementById("kpi-evidence").textContent = provenance;
    if (provenance !== "WAITING") document.getElementById("kpi-evidence-note").textContent = provenance === "DEMO" ? "Synthetic training scenario" : "Completed local model inference";
  }

  const wait = (ms) => new Promise((resolve) => window.setTimeout(resolve, ms));
  const safeText = (value) => String(value ?? "");
  const apiErrorMessage = (payload, fallback) => {
    const detail = payload && payload.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const messages = detail.map((item) => typeof item?.msg === "string" ? item.msg : "").filter(Boolean);
      if (messages.length) return messages.join("; ");
    }
    return fallback;
  };
  async function refreshAssets() {
    const response = await fetch("/api/disaster/assets", { cache: "no-store" });
    if (!response.ok) throw new Error("Could not load evidence queue.");
    const data = await response.json();
    const assets = data.assets || [];
    updatePlanLayerOptions(assets);
    document.getElementById("asset-count").textContent = `${assets.length} item${assets.length === 1 ? "" : "s"}`;
    assetList.replaceChildren();
    if (!assets.length) { assetList.innerHTML = '<div class="empty-state">Uploaded assets and real processing status appear here.</div>'; return; }
    assets.forEach((asset) => {
      const row = document.createElement("article"); row.className = "asset-row";
      const info = document.createElement("div"); info.className = "asset-info";
      const title = document.createElement("b"); title.textContent = asset.display_name;
      const meta = document.createElement("small"); meta.textContent = `${asset.asset_kind.replaceAll("_", " ")} · ${(asset.size_bytes / 1048576).toFixed(2)} MB · ${new Date(asset.created_at).toLocaleString()}`;
      const status = document.createElement("span"); status.className = `status-pill asset-${asset.status.toLowerCase()}`; status.textContent = asset.status.replaceAll("_", " ");
      info.append(title, meta); row.append(info, status);
      if (asset.result?.message) { const message = document.createElement("small"); message.className = "asset-message"; message.textContent = asset.result.message; row.append(message); }
      const actions = document.createElement("div"); actions.className = "asset-actions";
      if (asset.asset_kind.includes("image")) { const preview = document.createElement("a"); preview.href = `/api/disaster/assets/${asset.asset_id}/source`; preview.target = "_blank"; preview.rel = "noopener"; preview.textContent = "Preview"; actions.append(preview); }
      if (asset.asset_kind === "geospatial_layer") { const layer = document.createElement("button"); layer.type = "button"; layer.textContent = "Show on map"; layer.addEventListener("click", async () => { try { const response = await fetch(`/api/disaster/assets/${asset.asset_id}/geojson`, { cache: "no-store" }); const geojson = await response.json(); if (!response.ok) throw new Error(geojson.detail || "Could not load GeoJSON layer."); displayGeoJSON(geojson, asset.display_name); } catch (error) { document.getElementById("map-data-status").textContent = error.message; } }); actions.append(layer); }
      if (asset.result?.assessment) { const view = document.createElement("button"); view.type = "button"; view.textContent = "View analysis"; view.addEventListener("click", () => selectAsset(asset)); actions.append(view); }
      if (asset.status === "IMPORTED") { const imported = document.createElement("span"); imported.textContent = "Validated GIS data"; actions.append(imported); }
      const remove = document.createElement("button"); remove.type = "button"; remove.textContent = "Delete"; remove.setAttribute("aria-label", `Delete ${asset.display_name}`); remove.addEventListener("click", async () => { if (!window.confirm(`Delete ${asset.display_name} and its outputs?`)) return; await fetch(`/api/disaster/assets/${asset.asset_id}`, { method: "DELETE" }); if (selectedAssetId === asset.asset_id) clearArtifacts(); await refreshAssets(); }); actions.append(remove);
      row.append(actions); assetList.append(row);
    });
    const completed = assets.filter((a) => a.status === "COMPLETE" && a.result?.inference_performed);
    const detections = completed.reduce((n, a) => n + (a.result.detection_count || 0), 0);
    document.getElementById("kpi-observations").textContent = completed.length ? detections : "—";
    document.getElementById("kpi-critical").textContent = completed.length ? completed.reduce((n, a) => n + (a.result.assessment?.report?.critical_count || 0), 0) : "—";
    document.getElementById("kpi-teams").textContent = "—";
    document.getElementById("kpi-evidence").textContent = completed.length ? "ANALYZED" : assets.length ? "RECEIVED" : "WAITING";
    document.getElementById("kpi-evidence-note").textContent = completed.length ? `${completed.length} item(s) completed local inference` : assets.length ? "No completed model inference yet" : "No evidence has been processed";
    const allObservations = completed.flatMap((asset) => asset.result.assessment?.observations || []);
    const latestAgents = completed.at(-1)?.result.assessment?.agents || [];
    updateDetectionBreakdown(allObservations, latestAgents, completed.length ? "ANALYZED" : "WAITING");
  }

  function updatePlanLayerOptions(assets) {
    const layers = assets.filter((asset) => asset.asset_kind === "geospatial_layer" && asset.status === "IMPORTED");
    [planLayerSelect, incidentLayerSelect].forEach((select) => {
      const selected = new Set(Array.from(select.selectedOptions, (option) => option.value));
      select.replaceChildren();
      layers.forEach((asset) => {
        const option = document.createElement("option"); option.value = asset.asset_id;
        option.textContent = `${asset.display_name} · ${(asset.size_bytes / 1048576).toFixed(2)} MB`;
        option.selected = selected.has(asset.asset_id); select.append(option);
      });
      select.disabled = !layers.length;
    });
  }

  function clearArtifacts() { selectedAssetId = null; currentMapResult = null; renderMap(); artifactLinks.replaceChildren(Object.assign(document.createElement("span"), { className: "empty-state", textContent: "No processed evidence selected." })); document.getElementById("plan-response-button").disabled = true; savedPlans.replaceChildren(); planResults.replaceChildren(Object.assign(document.createElement("div"), { className: "empty-state", textContent: "No response plan has been calculated." })); }
  function selectAsset(asset) {
    selectedAssetId = asset.asset_id;
    document.getElementById("plan-response-button").disabled = false;
    document.getElementById("plan-note").textContent = `Planning input: ${asset.display_name}. Select any imported GIS layers and available resources.`;
    planResults.replaceChildren(Object.assign(document.createElement("div"), { className: "empty-state", textContent: "No response plan has been calculated for this evidence." }));
    loadSavedPlans(asset.asset_id);
    const assessment = asset.result.assessment;
    renderAgents(assessment.agents);
    const normalized = { ...assessment, assignments: assessment.assignments.map((a) => ({ ...a, observation_id: a.detection_id })), resource_summary: { teams_unassigned: assessment.resources_remaining?.teams ?? 0 }, incident_location: null, name: asset.display_name,
      observations: assessment.observations.map((o) => ({ ...o, note: `${o.class} · confidence ${(o.confidence * 100).toFixed(1)}% · ${o.georeference_status || "location unavailable"}` })) };
    renderObservations(normalized);
    const hasLocation = normalized.observations.some((o) => Number.isFinite(o.latitude) && Number.isFinite(o.longitude));
    renderMap(normalized);
    if (!hasLocation) document.getElementById("map-status").textContent = "Detections are not mapped because valid camera/GNSS pose metadata is unavailable.";
    artifactLinks.replaceChildren();
    const names = [asset.asset_kind === "uav_video" ? "annotated.mp4" : "annotated.jpg", "detections.json", "detections.csv", "detections.geojson", "report.json"];
    names.forEach((name) => {
      const link = document.createElement("a"); link.className = "secondary download-link"; link.href = `/api/disaster/assets/${asset.asset_id}/artifacts/${name}`; link.textContent = `↓ ${name}`;
      link.addEventListener("click", async (event) => { event.preventDefault(); const response = await fetch(link.href); if (!response.ok) { link.textContent = `${name} unavailable`; return; } const blob = await response.blob(); const url = URL.createObjectURL(blob); const a = document.createElement("a"); a.href = url; a.download = `${asset.asset_id}-${name}`; a.click(); window.setTimeout(() => URL.revokeObjectURL(url), 1000); });
      artifactLinks.append(link);
    });
  }

  async function loadSavedPlans(assetId) {
    savedPlans.replaceChildren();
    try {
      const response = await fetch(`/api/disaster/assets/${assetId}/response-plans`, { cache: "no-store" });
      if (!response.ok) return;
      const data = await response.json();
      if (!data.plans.length) return;
      const label = document.createElement("small"); label.className = "saved-plan-label"; label.textContent = "SAVED RESPONSE PLANS"; savedPlans.append(label);
      data.plans.forEach((plan) => {
        const button = document.createElement("button"); button.type = "button"; button.className = "saved-plan-button";
        button.textContent = `${new Date(plan.created_at).toLocaleString()} · ${plan.plan_id.slice(0, 8)}`;
        button.addEventListener("click", async () => {
          const result = await fetch(`/api/disaster/assets/${assetId}/response-plans/${plan.plan_id}`, { cache: "no-store" });
          const content = await result.json(); if (result.ok) renderResponsePlan(content);
        });
        savedPlans.append(button);
      });
    } catch { savedPlans.textContent = "Saved plan history is unavailable."; }
  }

  function renderResponsePlan(plan) {
    const workflow = plan.workflow;
    renderAgents(workflow.agents);
    const summary = document.createElement("div"); summary.className = "plan-summary";
    summary.textContent = `${plan.facility_count} facility points · ${plan.road_segment_count} road segments · ${plan.blocked_or_restricted_road_count} marked blocked/restricted · ${workflow.assignments.length} recommendations`;
    const list = document.createElement("div"); list.className = "plan-recommendations";
    const observationById = new Map(workflow.observations.map((item) => [item.id, item]));
    workflow.assignments.forEach((assignment) => {
      const observation = observationById.get(assignment.detection_id) || {};
      const row = document.createElement("article"); row.className = "plan-recommendation";
      const head = document.createElement("div"); head.className = "plan-recommendation-head";
      const badge = document.createElement("span"); badge.className = `priority ${assignment.priority || "LOW"}`; badge.textContent = assignment.priority || "REVIEW";
      const title = document.createElement("b"); title.textContent = `${observation.class || "Observation"} · ${assignment.detection_id || "unknown ID"}`;
      head.append(badge, title);
      const action = document.createElement("p"); action.textContent = assignment.action;
      const reason = document.createElement("small"); reason.textContent = `Score ${observation.priority_score ?? "n/a"}/100 · ${(observation.priority_reasons || []).join("; ") || "No additional score factors"}`;
      const access = document.createElement("small"); access.className = "plan-access-note"; access.textContent = assignment.road_layer_supplied ? "Road layer supplied; route safety still unverified." : "No road layer supplied; route/access unknown.";
      row.append(head, action, reason, access); list.append(row);
    });
    if (!workflow.assignments.length) list.append(Object.assign(document.createElement("div"), { className: "empty-state", textContent: "No detections were available for response recommendations." }));
    const geoAgent = workflow.agents.find((agent) => agent.name === "Geospatial Intelligence Agent");
    if (geoAgent?.nearest_facilities?.length) {
      const nearest = document.createElement("p"); nearest.className = "form-note";
      nearest.textContent = `Nearest supplied facility for ${geoAgent.nearest_facilities[0].detection_id}: ${geoAgent.nearest_facilities[0].distance_m} m (${geoAgent.nearest_facilities[0].facility_id}). Coordinates and layer provenance require field verification.`;
      list.prepend(nearest);
    }
    const warnings = document.createElement("ul"); warnings.className = "plan-warnings";
    plan.warnings.forEach((warning) => warnings.append(Object.assign(document.createElement("li"), { textContent: warning })));
    const exportButton = document.createElement("button"); exportButton.type = "button"; exportButton.className = "secondary"; exportButton.textContent = "↓ Download plan JSON";
    exportButton.addEventListener("click", () => {
      const blob = new Blob([JSON.stringify(plan, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob); const link = document.createElement("a"); link.href = url; link.download = `${plan.plan_id}-response-plan.json`; link.click(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    });
    planResults.replaceChildren(summary, list, warnings, exportButton);
  }

  plannerForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!selectedAssetId) return;
    const button = document.getElementById("plan-response-button");
    const status = document.getElementById("plan-note");
    button.disabled = true; status.textContent = "Combining detections, GIS layers and resource counts…";
    try {
      const selectedLayers = Array.from(planLayerSelect.selectedOptions, (option) => option.value);
      const response = await fetch(`/api/disaster/assets/${selectedAssetId}/response-plans`, {
        method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ geojson_asset_ids: selectedLayers, available_teams: Number(document.getElementById("plan-teams").value), available_vehicles: Number(document.getElementById("plan-vehicles").value) })
      });
      const plan = await response.json(); if (!response.ok) throw new Error(apiErrorMessage(plan, "Response plan could not be generated."));
      renderResponsePlan(plan); status.textContent = `Plan ${plan.plan_id.slice(0, 8)} saved. Human confirmation is required for every action.`;
      loadSavedPlans(selectedAssetId);
    } catch (error) { status.textContent = `Planning failed: ${error.message}`; }
    finally { button.disabled = !selectedAssetId; }
  });

  uploadForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const file = document.getElementById("upload-file").files[0];
    if (!file) return;
    const sourceType = document.getElementById("upload-source").value;
    let metadata;
    try { metadata = JSON.parse(document.getElementById("capture-metadata").value || "{}"); if (!metadata || Array.isArray(metadata) || typeof metadata !== "object") throw new Error(); }
    catch { document.getElementById("upload-note").textContent = "Capture metadata must be a JSON object."; return; }
    const button = document.getElementById("upload-button"); button.disabled = true;
    const status = document.getElementById("upload-note"); status.textContent = "Validating and securely storing evidence…";
    try {
      const url = `/api/disaster/assets?filename=${encodeURIComponent(file.name)}&source_type=${encodeURIComponent(sourceType)}`;
      const response = await fetch(url, { method: "POST", headers: { "Content-Type": "application/octet-stream", "X-Capture-Metadata": JSON.stringify(metadata) }, body: file });
      const record = await response.json(); if (!response.ok) throw new Error(apiErrorMessage(record, "Upload failed."));
      status.textContent = `${record.display_name} stored. Checking processing status…`;
      for (let attempt = 0; attempt < 50 && record.status === "QUEUED"; attempt++) {
        await wait(1200);
        const latest = await fetch(record.poll_url, { cache: "no-store" }).then((r) => r.json());
        Object.assign(record, latest);
        if (record.status !== "QUEUED" && record.status !== "PROCESSING") break;
      }
      status.textContent = `${record.status.replaceAll("_", " ")}${record.result?.message ? ` · ${record.result.message}` : record.error_code ? ` · ${record.error_code}` : ""}`;
      await refreshAssets();
      if (record.result?.assessment) selectAsset(record);
    } catch (error) { status.textContent = `Upload failed: ${error.message}`; }
    finally { button.disabled = false; }
  });
  document.getElementById("refresh-assets").addEventListener("click", () => refreshAssets().catch((e) => { document.getElementById("asset-count").textContent = e.message; }));

  const svg = (tag, attrs = {}, text = "") => {
    const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs).forEach(([key, value]) => element.setAttribute(key, String(value)));
    if (text) element.textContent = text;
    return element;
  };

  function renderMap(result = null) {
    const wrap = document.getElementById("incident-map");
    const explicitlyUpdated = Boolean(result);
    if (result) currentMapResult = result;
    result = result || currentMapResult;
    if (result) {
      const firstLocated = result.observations.find((item) => Number.isFinite(item.latitude) && Number.isFinite(item.longitude));
      const center = result.incident_location || firstLocated;
      if (explicitlyUpdated && center) { mapView.centerLat = center.latitude; mapView.centerLon = center.longitude; }
      selectedObservation = null;
    }
    const width = 900;
    const height = 500;
    const halfRangeMetres = 2500 / mapView.zoom;
    const latitudeScale = 111320;
    const longitudeScale = 111320 * Math.cos(mapView.centerLat * Math.PI / 180);
    const point = (lat, lon) => ({
      x: width / 2 + ((lon - mapView.centerLon) * longitudeScale / halfRangeMetres) * width / 2,
      y: height / 2 - ((lat - mapView.centerLat) * latitudeScale / halfRangeMetres) * height / 2
    });
    const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "group", "aria-label": localMapFeatures.length ? "Local GeoJSON features with incident observations" : "Illustrative local tactical map with synthetic observations" });
    root.append(svg("rect", { x: 0, y: 0, width, height, fill: "#0a1925" }));
    const grid = svg("g", { stroke: "#173043", "stroke-width": 1, opacity: .7 });
    for (let x = 40; x < width; x += 50) grid.append(svg("path", { d: `M ${x} 0 V ${height}` }));
    for (let y = 30; y < height; y += 50) grid.append(svg("path", { d: `M 0 ${y} H ${width}` }));
    root.append(grid);

    if (!localMapFeatures.length) {
      // Synthetic context only; never present this street grid as geographic data.
      root.append(svg("path", { d: "M 585 500 C 560 420 640 360 618 280 C 592 190 700 155 670 0 L 900 0 L 900 500 Z", fill: "#102c3d", opacity: .9 }));
      root.append(svg("path", { d: "M 0 432 C 195 402 295 445 415 405 C 510 374 555 408 640 375", fill: "none", stroke: "#236079", "stroke-width": 22, opacity: .52 }));
      const roads = svg("g", { fill: "none", stroke: "#294354", "stroke-width": 13, "stroke-linecap": "round", opacity: .85 });
      ["M -20 92 C 210 122 355 72 535 108 S 765 120 930 90", "M -10 215 C 175 195 294 238 445 215 S 700 195 920 230", "M -10 340 C 175 360 305 320 445 340 S 715 375 920 335", "M 170 -10 C 150 145 200 267 175 510", "M 398 -10 C 425 120 370 255 405 510", "M 760 -10 C 730 120 790 248 748 510"].forEach((d) => roads.append(svg("path", { d })));
      root.append(roads);
      const roadLines = svg("g", { fill: "none", stroke: "#456172", "stroke-width": 1.5, "stroke-dasharray": "9 9", opacity: .9 });
      ["M -20 92 C 210 122 355 72 535 108 S 765 120 930 90", "M -10 215 C 175 195 294 238 445 215 S 700 195 920 230", "M -10 340 C 175 360 305 320 445 340 S 715 375 920 335", "M 170 -10 C 150 145 200 267 175 510", "M 398 -10 C 425 120 370 255 405 510", "M 760 -10 C 730 120 790 248 748 510"].forEach((d) => roadLines.append(svg("path", { d })));
      root.append(roadLines);
      root.append(svg("path", { d: "M 394 262 C 402 286 403 305 400 326", fill: "none", stroke: "#ffbd67", "stroke-width": 8, "stroke-dasharray": "5 7", "stroke-linecap": "round" }));
      root.append(svg("text", { x: 415, y: 302, fill: "#ffcf8b", "font-size": 10 }, "DEMO FLOOD ACCESS CHECK"));
      const references = svg("g", {});
      [[274, 150, "DEMO CLINIC", "+"], [615, 325, "DEMO RELIEF HUB", "R"]].forEach(([x, y, label, glyph]) => {
        references.append(svg("circle", { cx: x, cy: y, r: 12, fill: "#123a37", stroke: "#66e0bd", "stroke-width": 2 }));
        references.append(svg("text", { x, y: y + 4, fill: "#aaf1d9", "font-size": 12, "font-weight": 700, "text-anchor": "middle" }, glyph));
        references.append(svg("text", { x: x + 17, y: y + 4, fill: "#9ec7bc", "font-size": 9, "font-weight": 700, "letter-spacing": 1 }, label));
      });
      root.append(references);
    }

    const projectSequence = (coordinates) => coordinates.map(([lon, lat]) => {
      const p = point(lat, lon);
      return `${p.x.toFixed(1)},${p.y.toFixed(1)}`;
    });
    const localLayer = svg("g", { "data-layer": "local-geojson" });
    const drawGeometry = (geometry) => {
      if (geometry.type === "Point") {
        const [lon, lat] = geometry.coordinates;
        const p = point(lat, lon);
        localLayer.append(svg("circle", { cx: p.x, cy: p.y, r: 5, fill: "#d5e4a4", stroke: "#17251c", "stroke-width": 2, "data-local-feature": "point" }));
      } else if (geometry.type === "MultiPoint") {
        geometry.coordinates.forEach(([lon, lat]) => {
          const p = point(lat, lon);
          localLayer.append(svg("circle", { cx: p.x, cy: p.y, r: 4, fill: "#d5e4a4", stroke: "#17251c", "stroke-width": 2, "data-local-feature": "point" }));
        });
      } else {
        let sequences = [];
        let polygon = false;
        if (geometry.type === "LineString") sequences = [geometry.coordinates];
        if (geometry.type === "MultiLineString") sequences = geometry.coordinates;
        if (geometry.type === "Polygon") { sequences = geometry.coordinates; polygon = true; }
        if (geometry.type === "MultiPolygon") { sequences = geometry.coordinates.flat(); polygon = true; }
        sequences.forEach((coordinates) => {
          if (coordinates.length < 2) return;
          const d = `M ${projectSequence(coordinates).join(" L ")}${polygon ? " Z" : ""}`;
          localLayer.append(svg("path", {
            d,
            fill: polygon ? "#d5e4a4" : "none",
            "fill-opacity": polygon ? .12 : 0,
            stroke: polygon ? "#b7cc81" : "#a7c4ce",
            "stroke-width": polygon ? 1.5 : 3,
            "stroke-linecap": "round",
            "stroke-linejoin": "round",
            "vector-effect": "non-scaling-stroke"
          }));
        });
      }
    };
    localMapFeatures.forEach((feature) => drawGeometry(feature.geometry));
    root.append(localLayer);

    if (result) {
      if (result.incident_location) {
        const incidentPoint = point(result.incident_location.latitude, result.incident_location.longitude);
        root.append(svg("circle", { cx: incidentPoint.x, cy: incidentPoint.y, r: 18, fill: "none", stroke: "#66e0bd", "stroke-width": 1.5, "stroke-dasharray": "4 5", opacity: .9 }));
        root.append(svg("circle", { cx: incidentPoint.x, cy: incidentPoint.y, r: 3, fill: "#66e0bd" }));
      }
      result.observations.filter((item) => Number.isFinite(item.latitude) && Number.isFinite(item.longitude)).forEach((item, index) => {
        const p = point(item.latitude, item.longitude);
        const colors = { CRITICAL: "#ff6678", HIGH: "#ffbd67", MODERATE: "#6dacf8" };
        const group = svg("g", { class: "map-observation", tabindex: 0, role: "button", "aria-label": `${item.priority} ${item.class.replaceAll("_", " ")} observation ${item.id}` });
        group.append(svg("circle", { cx: p.x, cy: p.y, r: 15, fill: colors[item.priority], opacity: .18 }));
        group.append(svg("circle", { cx: p.x, cy: p.y, r: 8, fill: colors[item.priority], stroke: "#f2f7fa", "stroke-width": 2 }));
        group.append(svg("text", { x: p.x + 13, y: p.y - 10, fill: "#e5edf3", "font-size": 10, "font-weight": 700 }, String(index + 1).padStart(2, "0")));
        const choose = () => {
          selectedObservation = item;
          renderMap();
          const status = document.getElementById("map-status");
          status.textContent = `${item.priority} · ${item.class.replaceAll("_", " ")} · ${item.latitude.toFixed(5)}, ${item.longitude.toFixed(5)} · ${item.note}`;
        };
        group.addEventListener("click", choose);
        group.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); choose(); } });
        root.append(group);
      });
    }

    root.append(svg("text", { x: 18, y: 24, fill: "#83a2b5", "font-size": 9, "letter-spacing": 1.4 }, localMapFeatures.length ? "LOCAL GEOJSON · DISPLAY ONLY · VERIFY DATA SOURCE" : "OFFLINE TACTICAL SCHEMATIC · NOT TO NAVIGATION SCALE"));
    root.append(svg("text", { x: 18, y: height - 15, fill: "#748da0", "font-size": 9 }, `LAT ${mapView.centerLat.toFixed(4)}  /  LON ${mapView.centerLon.toFixed(4)}  ·  ${Math.round(halfRangeMetres * 2)} m view`));
    const visibleMetres = halfRangeMetres * 2;
    const scaleMetres = [50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000].find((value) => width * value / visibleMetres >= 70) || 100000;
    const scaleLength = width * scaleMetres / visibleMetres;
    const scaleLabel = scaleMetres >= 1000 ? `${scaleMetres / 1000} km` : `${scaleMetres} m`;
    root.append(svg("path", { d: `M ${width - 25 - scaleLength} ${height - 24} h ${scaleLength}`, stroke: "#cad8e1", "stroke-width": 2 }));
    root.append(svg("text", { x: width - 25 - scaleLength, y: height - 31, fill: "#cad8e1", "font-size": 9 }, `${scaleLabel} (approx.)`));

    const controls = document.createElement("div");
    controls.className = "map-controls";
    [["+", "Zoom in"], ["−", "Zoom out"], ["⌂", "Reset map"]].forEach(([label, title], index) => {
      const button = document.createElement("button"); button.type = "button"; button.textContent = label; button.title = title; button.setAttribute("aria-label", title);
      button.addEventListener("click", () => {
        mapView.zoom = index === 0 ? Math.min(3, mapView.zoom + .5) : index === 1 ? Math.max(.03, mapView.zoom - .5) : 1;
        renderMap();
      });
      controls.append(button);
    });
    wrap.replaceChildren(root, controls);
    if (localMapFeatures.length) {
      document.getElementById("map-disclaimer").textContent = "Local GeoJSON overlay · imported features only";
    } else {
      document.getElementById("map-disclaimer").textContent = "Illustrative street grid · no live basemap";
    }
    if (selectedObservation) {
      const item = selectedObservation;
      document.getElementById("map-status").textContent = `${item.priority} · ${item.class.replaceAll("_", " ")} · ${item.latitude.toFixed(5)}, ${item.longitude.toFixed(5)} · ${item.note}`;
    }
  }

  function renderAgents(agents) {
    agentStatus.textContent = "ASSESSMENT COMPLETE";
    agentStatus.style.color = "#66e0bd";
    agentGrid.replaceChildren();
    agents.forEach((agent, index) => {
      const card = document.createElement("article");
      card.className = "agent-card done";
      const number = document.createElement("span"); number.textContent = String(index + 1).padStart(2, "0");
      const name = document.createElement("b"); name.textContent = agent.name;
      const status = document.createElement("small"); status.textContent = `${agent.status} · ${agent.finding}`;
      card.append(number, name, status);
      agentGrid.append(card);
    });
  }

  function renderObservations(result) {
    list.replaceChildren();
    const actions = new Map(result.assignments.map((item) => [item.observation_id, item.action]));
    result.observations.forEach((item) => {
      const card = document.createElement("article"); card.className = "observation";
      const priority = document.createElement("div");
      const badge = document.createElement("span"); badge.className = `priority ${item.priority}`; badge.textContent = item.priority;
      const score = document.createElement("small"); score.className = "score"; score.textContent = `SCORE ${item.priority_score}/100`;
      priority.append(badge, score);
      const details = document.createElement("div"); details.className = "obs-main";
      const title = document.createElement("b"); title.textContent = item.class.replaceAll("_", " ");
      const evidence = document.createElement("p"); evidence.textContent = item.note;
      const coords = document.createElement("p"); coords.className = "coords"; coords.textContent = Number.isFinite(item.latitude) && Number.isFinite(item.longitude) ? `${item.latitude.toFixed(5)}, ${item.longitude.toFixed(5)} · ${item.id}` : `Location unavailable · ${item.id}`;
      details.append(title, evidence, coords);
      const action = document.createElement("div"); action.className = "obs-action";
      const label = document.createElement("small"); label.textContent = "SUGGESTED ACTION · CONFIRM FIRST";
      const text = document.createElement("p"); text.textContent = actions.get(item.id) || "Queue for dispatcher review.";
      action.append(label, text);
      card.append(priority, details, action); list.append(card);
    });
    document.getElementById("kpi-observations").textContent = result.observations.length;
    document.getElementById("kpi-critical").textContent = result.observations.filter((o) => o.priority === "CRITICAL").length;
    document.getElementById("kpi-teams").textContent = result.resource_summary.teams_unassigned;
    document.getElementById("map-title").textContent = result.name;
    updateDetectionBreakdown(result.observations, result.agents, result.evidence_mode === "SYNTHETIC_DEMO" ? "DEMO" : "ANALYZED");
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    runButton.disabled = true;
    runButton.textContent = "Assessing synthetic scenario…";
    note.textContent = "Coordinating image, damage, spatial, priority and response agents…";
    try {
      const response = await fetch("/api/disaster/assess", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({
          name: document.getElementById("incident-name").value.trim(),
          hazard: document.getElementById("hazard").value,
          latitude: Number(document.getElementById("latitude").value),
          longitude: Number(document.getElementById("longitude").value),
          available_teams: Number(document.getElementById("teams").value),
          available_vehicles: Number(document.getElementById("vehicles").value),
          geojson_asset_ids: Array.from(incidentLayerSelect.selectedOptions, (option) => option.value)
        })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "The assessment could not be completed.");
      currentAssessment = data;
      renderAgents(data.agents);
      renderObservations(data);
      renderMap(data);
      exportButton.disabled = false;
      exportCsvButton.disabled = false;
      note.textContent = `${data.incident_id} ready. ${data.disclaimer}`;
    } catch (error) {
      note.textContent = `Assessment failed: ${error.message}`;
    } finally {
      runButton.disabled = false;
      runButton.textContent = "▶ Run multi-agent assessment";
    }
  });

  exportButton.addEventListener("click", () => {
    if (!currentAssessment) return;
    const file = new Blob([JSON.stringify(currentAssessment.geojson, null, 2)], { type: "application/geo+json" });
    const url = URL.createObjectURL(file);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${currentAssessment.incident_id.toLowerCase()}-observations.geojson`;
    document.body.append(anchor); anchor.click(); anchor.remove();
    URL.revokeObjectURL(url);
  });

  exportCsvButton.addEventListener("click", () => {
    if (!currentAssessment) return;
    const columns = ["observation_id", "class", "confidence", "priority", "priority_score", "damage", "access", "latitude", "longitude", "source_asset", "frame_index", "frame_timestamp", "bbox_x_min", "bbox_y_min", "bbox_x_max", "bbox_y_max", "image_width", "image_height", "note"];
    const csvCell = (value) => {
      const text = String(value ?? "");
      const protectedText = /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
      return `"${protectedText.replaceAll('"', '""')}"`;
    };
    const rows = currentAssessment.observations.map((item) => {
      const box = item.bounding_box_px;
      return [item.id, item.class, item.confidence, item.priority, item.priority_score, item.damage, item.access, item.latitude, item.longitude, item.source_asset, item.frame_index, item.frame_timestamp, box.x_min, box.y_min, box.x_max, box.y_max, box.image_width, box.image_height, item.note];
    });
    const csv = [columns, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n");
    const file = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(file);
    const anchor = document.createElement("a"); anchor.href = url;
    anchor.download = `${currentAssessment.incident_id.toLowerCase()}-observations.csv`;
    document.body.append(anchor); anchor.click(); anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  });

  const localMapFile = document.getElementById("local-map-file");
  const mapDataStatus = document.getElementById("map-data-status");
  const clearMapData = document.getElementById("clear-map-data");
  function displayGeoJSON(documentData, label) {
    if (documentData.type !== "FeatureCollection" || !Array.isArray(documentData.features) || documentData.features.length > 1000) throw new Error("Choose a GeoJSON FeatureCollection with at most 1,000 features.");
    const crsName = documentData.crs && documentData.crs.properties && documentData.crs.properties.name;
    if (crsName && !/4326|crs84|wgs84/i.test(crsName)) throw new Error("Export GeoJSON coordinates as WGS84 longitude/latitude (EPSG:4326).");
    const validTypes = new Set(["Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"]);
    let positions = 0;
    const accepted = documentData.features.filter((feature) => {
      if (!feature || !feature.geometry || !validTypes.has(feature.geometry.type)) return false;
      const previousPositionCount = positions;
      const inspect = (node) => {
        if (!Array.isArray(node)) throw new Error("Invalid coordinate array in GeoJSON.");
        if (node.length >= 2 && typeof node[0] === "number" && typeof node[1] === "number") {
          positions += 1;
          if (!Number.isFinite(node[0]) || !Number.isFinite(node[1]) || Math.abs(node[0]) > 180 || Math.abs(node[1]) > 90) throw new Error("GeoJSON contains invalid longitude or latitude.");
          return;
        }
        node.forEach(inspect);
      };
      inspect(feature.geometry.coordinates);
      return positions > previousPositionCount;
    });
    if (positions > 50000) throw new Error("GeoJSON exceeds the 50,000 coordinate limit.");
    if (!accepted.length) throw new Error("No supported point, line or polygon features were found.");
    localMapFeatures = accepted;
    const allPoints = [];
    const collect = (node) => {
      if (Array.isArray(node) && typeof node[0] === "number" && typeof node[1] === "number") allPoints.push(node);
      else if (Array.isArray(node)) node.forEach(collect);
    };
    accepted.forEach((feature) => collect(feature.geometry.coordinates));
    const centerLon = allPoints.reduce((sum, c) => sum + c[0], 0) / allPoints.length;
    const centerLat = allPoints.reduce((sum, c) => sum + c[1], 0) / allPoints.length;
    const lonScale = 111320 * Math.cos(centerLat * Math.PI / 180);
    const maxOffset = Math.max(500, ...allPoints.map(([lon, lat]) => Math.hypot((lon - centerLon) * lonScale, (lat - centerLat) * 111320)));
    mapView.centerLon = centerLon; mapView.centerLat = centerLat;
    mapView.zoom = Math.max(.03, Math.min(3, 2100 / (maxOffset * 1.2)));
    selectedObservation = null; renderMap();
    mapDataStatus.textContent = `Loaded ${accepted.length.toLocaleString()} features from ${label}.`;
    clearMapData.hidden = false;
  }
  localMapFile.addEventListener("change", async () => {
    const file = localMapFile.files && localMapFile.files[0];
    if (!file) return;
    if (file.size > 5 * 1024 * 1024) {
      mapDataStatus.textContent = "File exceeds the 5 MB local limit.";
      localMapFile.value = "";
      return;
    }
    try {
      displayGeoJSON(JSON.parse(await file.text()), file.name);
    } catch (error) {
      mapDataStatus.textContent = error instanceof SyntaxError ? "That file is not valid JSON." : error.message;
    }
    localMapFile.value = "";
  });
  clearMapData.addEventListener("click", () => {
    localMapFeatures = [];
    mapView.zoom = 1;
    selectedObservation = null;
    mapDataStatus.textContent = "Optional · up to 5 MB · stays in this browser";
    clearMapData.hidden = true;
    renderMap(currentMapResult);
  });

  renderMap();
})();
