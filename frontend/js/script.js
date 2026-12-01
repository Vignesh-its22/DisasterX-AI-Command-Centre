
/* =====================================================
   AGRITWIN AR
   AGRICULTURAL FIELD MANAGEMENT
   AND SOIL DATA COLLECTION
   ===================================================== */

// Global message function used by dashboard buttons
function showMessage(message) {
    alert(message);
}


// Start application after HTML loads
document.addEventListener("DOMContentLoaded", function () {

    console.log("AgriTwin AR Application Started");


    /* =====================================================
       1. COMMON FUNCTIONS
       ===================================================== */

    function escapeHTML(value) {
        return String(value).replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]);
    }

    function loadStorage(key) {
        try {
            const data = JSON.parse(localStorage.getItem(key) || "[]");
            return Array.isArray(data) ? data : [];
        } catch (error) {
            console.error("Storage loading error:", error);
            return [];
        }
    }

    const apiBase = window.location.origin.startsWith("http")
        ? window.location.origin
        : `http://${window.location.hostname || "127.0.0.1"}:8000`;
    const serverFieldIds = new Set(loadStorage("agritwinServerFieldIds").map(Number));
    const serverSampleIds = new Set(loadStorage("agritwinServerSampleIds").map(Number));
    const pendingFieldIds = new Set(loadStorage("agritwinPendingFieldIds").map(String));
    const pendingSampleIds = new Set(loadStorage("agritwinPendingSampleIds").map(String));
    const fieldSyncPromises = new Map();
    const sampleSyncPromises = new Map();
    let dataSyncRetryTimer = null;

    async function fetchWithTimeout(url, options = {}) {
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 15000);
        try {
            return await fetch(url, { ...options, signal: controller.signal });
        } finally {
            clearTimeout(timeout);
        }
    }

    async function apiRequest(path, options = {}) {
        const response = await fetchWithTimeout(`${apiBase}${path}`, {
            ...options,
            headers: { "Content-Type": "application/json", ...(options.headers || {}) }
        });
        const body = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(body.detail ? JSON.stringify(body.detail) : `Request failed (${response.status})`);
        return body;
    }

    function fieldApiPayload(field, id = null) {
        return {
            ...(id ? { id } : {}), name: field.name, village: field.village, area: Number(field.area),
            soil_type: field.soilType, crop: field.crop,
            latitude: field.latitude === "" ? null : String(field.latitude),
            longitude: field.longitude === "" ? null : String(field.longitude)
        };
    }

    function sampleApiPayload(sample, fieldId = sample.fieldId) {
        return {
            sample_id: sample.sampleId, field_id: Number(fieldId), field_name: sample.fieldName,
            date: sample.date, depth: Number(sample.depth), source: sample.source, ph: Number(sample.ph),
            nitrogen: Number(sample.nitrogen), nitrogen_unit: sample.nitrogenUnit,
            phosphorus: Number(sample.phosphorus), phosphorus_unit: sample.phosphorusUnit,
            potassium: Number(sample.potassium), potassium_unit: sample.potassiumUnit,
            moisture: Number(sample.moisture), organic_carbon: Number(sample.organicCarbon),
            ec: Number(sample.ec), temperature: Number(sample.temperature)
        };
    }

    async function syncFieldWithDatabase(field) {
        const key = String(field.id);
        if (fieldSyncPromises.has(key)) return fieldSyncPromises.get(key);
        const promise = performFieldDatabaseSync(field).finally(() => fieldSyncPromises.delete(key));
        fieldSyncPromises.set(key, promise);
        return promise;
    }

    async function performFieldDatabaseSync(field) {
        try {
            let remoteId = serverFieldIds.has(Number(field.id)) ? Number(field.id) : null;
            if (!remoteId) {
                const response = await fetchWithTimeout(`${apiBase}/api/fields`);
                if (response.ok) {
                    const remoteFields = await response.json();
                    const match = remoteFields.find(item => item.name.trim().toLowerCase() === field.name.trim().toLowerCase()
                        && String(item.village || "").trim().toLowerCase() === String(field.village || "").trim().toLowerCase());
                    if (match) remoteId = Number(match.id);
                }
            }
            const result = await apiRequest("/api/fields", {
                method: "POST", body: JSON.stringify(fieldApiPayload(field, remoteId))
            });
            const oldId = field.id;
            field.id = Number(result.id);
            pendingFieldIds.delete(String(oldId));
            pendingFieldIds.delete(String(field.id));
            localStorage.setItem("agritwinPendingFieldIds", JSON.stringify([...pendingFieldIds]));
            if (oldId !== field.id) {
                fields = fields.map(item => item === field || String(item.id) === String(oldId) ? { ...item, id: field.id } : item);
                soilSamples = soilSamples.map(sample => String(sample.fieldId) === String(oldId) ? { ...sample, fieldId: field.id } : sample);
                localStorage.setItem("agritwinFields", JSON.stringify(fields));
                localStorage.setItem("agritwinSoilSamples", JSON.stringify(soilSamples));
            }
            serverFieldIds.add(field.id);
            localStorage.setItem("agritwinServerFieldIds", JSON.stringify([...serverFieldIds]));
            saveFields();
            const message = document.getElementById("fieldMessage");
            if (message) message.textContent = "Field saved to the database.";
            soilSamples.filter(sample => String(sample.fieldId) === String(field.id)
                && !serverSampleIds.has(Number(sample.id)))
                .forEach(sample => { void syncSampleWithDatabase(sample); });
            return true;
        } catch (error) {
            pendingFieldIds.add(String(field.id));
            localStorage.setItem("agritwinPendingFieldIds", JSON.stringify([...pendingFieldIds]));
            const message = document.getElementById("fieldMessage");
            if (message) message.textContent = `Saved on this device. Retrying database sync (${error.message}).`;
            const retryId = String(field.id);
            setTimeout(() => {
                const latest = fields.find(item => String(item.id) === retryId);
                if (latest) void syncFieldWithDatabase(latest);
            }, 15000);
            return false;
        }
    }

    async function syncSampleWithDatabase(sample) {
        const key = String(sample.sampleId);
        if (sampleSyncPromises.has(key)) return sampleSyncPromises.get(key);
        const promise = performSampleDatabaseSync(sample).finally(() => sampleSyncPromises.delete(key));
        sampleSyncPromises.set(key, promise);
        return promise;
    }

    async function performSampleDatabaseSync(sample) {
        try {
            const result = await apiRequest("/api/samples", {
                method: "POST", body: JSON.stringify(sampleApiPayload(sample))
            });
            const oldId = sample.id;
            sample.id = Number(result.id);
            sample.sampleId = result.sample_id || sample.sampleId;
            pendingSampleIds.delete(String(sample.sampleId));
            localStorage.setItem("agritwinPendingSampleIds", JSON.stringify([...pendingSampleIds]));
            serverSampleIds.add(sample.id);
            localStorage.setItem("agritwinServerSampleIds", JSON.stringify([...serverSampleIds]));
            if (oldId !== sample.id) {
                localStorage.setItem("agritwinSoilSamples", JSON.stringify(soilSamples));
                saveSoilSamples();
                populateAISamples();
                populateARFieldSelector();
            }
            const message = document.getElementById("soilMessage");
            if (message) message.textContent = `Soil sample ${sample.sampleId} saved to the database.`;
            return true;
        } catch (error) {
            pendingSampleIds.add(String(sample.sampleId));
            localStorage.setItem("agritwinPendingSampleIds", JSON.stringify([...pendingSampleIds]));
            const message = document.getElementById("soilMessage");
            if (message) message.textContent = `Saved on this device. Retrying database sync (${error.message}).`;
            const sampleKey = String(sample.sampleId);
            setTimeout(() => {
                const latest = soilSamples.find(item => String(item.sampleId) === sampleKey);
                if (latest && !serverSampleIds.has(Number(latest.id))) void syncSampleWithDatabase(latest);
            }, 15000);
            return false;
        }
    }

    async function loadDataFromDatabase() {
        try {
            const [fieldResponse, sampleResponse] = await Promise.all([
                fetchWithTimeout(`${apiBase}/api/fields`), fetchWithTimeout(`${apiBase}/api/samples`)
            ]);
            if (!fieldResponse.ok || !sampleResponse.ok) throw new Error("The database could not be read.");
            let savedFields = await fieldResponse.json();
            let savedSamples = await sampleResponse.json();
            savedFields = Array.isArray(savedFields) ? savedFields : [];
            savedSamples = Array.isArray(savedSamples) ? savedSamples : [];

            const fieldIdMap = new Map();
            for (const localField of fields) {
                const match = savedFields.find(item => String(item.id) === String(localField.id))
                    || savedFields.find(item => item.name.trim().toLowerCase() === String(localField.name).trim().toLowerCase()
                    && String(item.village || "").trim().toLowerCase() === String(localField.village || "").trim().toLowerCase());
                if (match) {
                    fieldIdMap.set(String(localField.id), Number(match.id));
                    if (pendingFieldIds.has(String(localField.id))) {
                        await apiRequest("/api/fields", {
                            method: "POST", body: JSON.stringify(fieldApiPayload(localField, Number(match.id)))
                        });
                        pendingFieldIds.delete(String(localField.id));
                    }
                    continue;
                }
                const created = await apiRequest("/api/fields", { method: "POST", body: JSON.stringify(fieldApiPayload(localField)) });
                fieldIdMap.set(String(localField.id), Number(created.id));
                pendingFieldIds.delete(String(localField.id));
                savedFields.push({ ...localField, id: Number(created.id) });
            }
            for (const localSample of soilSamples) {
                const duplicate = savedSamples.some(item => item.sampleId && item.sampleId === localSample.sampleId);
                if (duplicate) {
                    pendingSampleIds.delete(String(localSample.sampleId));
                    continue;
                }
                const mappedFieldId = fieldIdMap.get(String(localSample.fieldId))
                    || Number(savedFields.find(item => item.name === localSample.fieldName)?.id);
                if (!mappedFieldId) continue;
                const created = await apiRequest("/api/samples", {
                    method: "POST", body: JSON.stringify(sampleApiPayload(localSample, mappedFieldId))
                });
                localSample.id = Number(created.id);
                localSample.fieldId = mappedFieldId;
                localSample.sampleId = created.sample_id || localSample.sampleId;
                pendingSampleIds.delete(String(localSample.sampleId));
            }

            const [finalFieldsResponse, finalSamplesResponse] = await Promise.all([
                fetchWithTimeout(`${apiBase}/api/fields`), fetchWithTimeout(`${apiBase}/api/samples`)
            ]);
            if (!finalFieldsResponse.ok || !finalSamplesResponse.ok) throw new Error("Could not refresh database records.");
            fields = await finalFieldsResponse.json();
            soilSamples = await finalSamplesResponse.json();
            serverFieldIds.clear();
            serverSampleIds.clear();
            fields.forEach(item => serverFieldIds.add(Number(item.id)));
            soilSamples.forEach(item => serverSampleIds.add(Number(item.id)));
            localStorage.setItem("agritwinServerFieldIds", JSON.stringify([...serverFieldIds]));
            localStorage.setItem("agritwinServerSampleIds", JSON.stringify([...serverSampleIds]));
            localStorage.setItem("agritwinFields", JSON.stringify(fields));
            localStorage.setItem("agritwinSoilSamples", JSON.stringify(soilSamples));
            localStorage.setItem("agritwinPendingFieldIds", JSON.stringify([...pendingFieldIds]));
            localStorage.setItem("agritwinPendingSampleIds", JSON.stringify([...pendingSampleIds]));
            displayFields();
            displaySoilSamples();
            populateAISamples();
            populateMapFieldDropdown();
            updateReportSummary();
            updateAnalyticsCharts();
            if (gisMap) renderMapFeatures("all");
            if (arTargetField) {
                populateARFieldSelector();
            }
            if (dataSyncRetryTimer) clearTimeout(dataSyncRetryTimer);
            dataSyncRetryTimer = null;
        } catch (error) {
            console.info("Using locally saved AgriTwin data while the API is unavailable.", error);
            if (!dataSyncRetryTimer) {
                dataSyncRetryTimer = setTimeout(() => {
                    dataSyncRetryTimer = null;
                    loadDataFromDatabase();
                }, 15000);
            }
        }
    }


    /* =====================================================
       2. AGRICULTURAL FIELD MANAGEMENT
       ===================================================== */

    let fields = loadStorage("agritwinFields");

    let editingFieldId = null;

    const fieldForm = document.getElementById("fieldForm");

    const fieldTableBody =
        document.getElementById("fieldTableBody");


    // Save agricultural fields
    function saveFields() {

        localStorage.setItem(
            "agritwinFields",
            JSON.stringify(fields)
        );

        displayFields();
        populateMapFieldDropdown();
        updateReportSummary();
        updateAnalyticsCharts();
        if (gisMap) renderMapFeatures("all");
        if (typeof populateARFieldSelector === "function") populateARFieldSelector();
    }


    // Display agricultural fields
    function displayFields() {

        if (!fieldTableBody) return;

        fieldTableBody.innerHTML = "";

        fields.forEach(field => {

            const row = document.createElement("tr");

            const location =
                field.latitude && field.longitude
                    ? `${escapeHTML(field.latitude)}, ${escapeHTML(field.longitude)}`
                    : "Not provided";

            row.innerHTML = `
                <td>${escapeHTML(field.name)}</td>

                <td>${escapeHTML(field.village)}</td>

                <td>${Number(field.area).toFixed(2)} acres</td>

                <td>${escapeHTML(field.soilType)}</td>

                <td>${escapeHTML(field.crop)}</td>

                <td>${location}</td>

                <td>
                    <button
                        type="button"
                        class="edit-button"
                        data-action="edit"
                        data-id="${field.id}">
                        Edit
                    </button>

                    <button
                        type="button"
                        class="delete-button"
                        data-action="delete"
                        data-id="${field.id}">
                        Delete
                    </button>
                </td>
            `;

            fieldTableBody.appendChild(row);
        });


        // Update dashboard field count
        const fieldCount =
            document.getElementById("fieldCount");

        const fieldTotal =
            document.getElementById("fieldTotal");

        if (fieldCount) {
            fieldCount.textContent = fields.length;
        }

        if (fieldTotal) {
            fieldTotal.textContent =
                fields.length +
                (fields.length === 1 ? " Field" : " Fields");
        }


        // Update soil sample field dropdown
        populateSampleFields();
    }


    // Register or update agricultural field
    if (fieldForm) {

        fieldForm.addEventListener("submit", function (event) {

            event.preventDefault();

            const field = {

                id: editingFieldId !== null
                    ? editingFieldId
                    : Date.now(),

                name: document.getElementById("fieldName").value.trim(),

                village: document.getElementById("village").value.trim(),

                area: Number(document.getElementById("area").value),

                soilType: document.getElementById("soilType").value,

                crop: document.getElementById("crop").value,

                latitude: document.getElementById("latitude").value.trim(),

                longitude: document.getElementById("longitude").value.trim()
            };


            // Validate field details
            if (
                !field.name ||
                !field.village ||
                !Number.isFinite(field.area) ||
                field.area <= 0 ||
                !field.soilType ||
                !field.crop
            ) {
                alert("Please enter all required field details.");
                return;
            }

            if (
                (field.latitude !== "" &&
                    (!Number.isFinite(Number(field.latitude)) ||
                     Number(field.latitude) < -90 ||
                     Number(field.latitude) > 90)) ||
                (field.longitude !== "" &&
                    (!Number.isFinite(Number(field.longitude)) ||
                     Number(field.longitude) < -180 ||
                     Number(field.longitude) > 180))
            ) {
                alert("Please enter valid GPS coordinates.");
                return;
            }


            if (editingFieldId !== null) {

                fields = fields.map(item =>
                    item.id === editingFieldId ? field : item
                );

                editingFieldId = null;

                document.getElementById("fieldMessage").textContent =
                    "Agricultural field updated successfully!";

            } else {

                fields.push(field);

                document.getElementById("fieldMessage").textContent =
                    "Agricultural field registered successfully!";
            }


            saveFields();
            void syncFieldWithDatabase(field);

            fieldForm.reset();

            document.getElementById("saveFieldButton").textContent =
                "+ Register Field";
        });


        // Reset edit mode when Clear Form is used
        fieldForm.addEventListener("reset", function () {

            editingFieldId = null;

            const saveButton =
                document.getElementById("saveFieldButton");

            if (saveButton) {
                saveButton.textContent = "+ Register Field";
            }
        });
    }


    // Edit and delete agricultural fields
    if (fieldTableBody) {

        fieldTableBody.addEventListener("click", async function (event) {

            const button = event.target.closest("button");

            if (!button) return;

            const id = Number(button.dataset.id);

            const action = button.dataset.action;

            const field = fields.find(item => item.id === id);

            if (!field) return;


            if (action === "edit") {

                editingFieldId = id;

                document.getElementById("fieldName").value =
                    field.name;

                document.getElementById("village").value =
                    field.village;

                document.getElementById("area").value =
                    field.area;

                document.getElementById("soilType").value =
                    field.soilType;

                document.getElementById("crop").value =
                    field.crop;

                document.getElementById("latitude").value =
                    field.latitude || "";

                document.getElementById("longitude").value =
                    field.longitude || "";

                document.getElementById("saveFieldButton").textContent =
                    "Update Field";

                document.getElementById("fields").scrollIntoView({
                    behavior: "smooth"
                });

            }


            else if (action === "delete") {

                if (confirm("Are you sure you want to delete this field?")) {

                    if (serverFieldIds.has(Number(id))) {
                        try {
                            await apiRequest(`/api/fields/${id}`, { method: "DELETE" });
                        } catch (error) {
                            document.getElementById("fieldMessage").textContent = `Field was not deleted because database sync failed: ${error.message}`;
                            return;
                        }
                    }

                    const removedSamples = soilSamples.filter(sample => Number(sample.fieldId) === id);
                    fields = fields.filter(item => item.id !== id);
                    soilSamples = soilSamples.filter(sample => Number(sample.fieldId) !== id);
                    serverFieldIds.delete(Number(id));
                    pendingFieldIds.delete(String(id));
                    removedSamples.forEach(sample => serverSampleIds.delete(Number(sample.id)));
                    removedSamples.forEach(sample => pendingSampleIds.delete(String(sample.sampleId)));
                    localStorage.setItem("agritwinServerFieldIds", JSON.stringify([...serverFieldIds]));
                    localStorage.setItem("agritwinServerSampleIds", JSON.stringify([...serverSampleIds]));
                    localStorage.setItem("agritwinPendingFieldIds", JSON.stringify([...pendingFieldIds]));
                    localStorage.setItem("agritwinPendingSampleIds", JSON.stringify([...pendingSampleIds]));

                    saveFields();
                    saveSoilSamples();
                    populateAISamples();

                    document.getElementById("fieldMessage").textContent =
                        "Agricultural field deleted successfully!";
                }
            }

        });
    }



    /* =====================================================
       3. SOIL DATA COLLECTION
       ===================================================== */

    let soilSamples = loadStorage("agritwinSoilSamples");

    const soilForm = document.getElementById("soilForm");

    const soilTableBody =
        document.getElementById("soilTableBody");


    // Populate agricultural field dropdown
    function populateSampleFields() {

        const select =
            document.getElementById("sampleField");

        if (!select) return;

        const previousValue = select.value;

        select.innerHTML =
            '<option value="">Select Registered Field</option>';

        fields.forEach(field => {

            const option = document.createElement("option");

            option.value = String(field.id);

            option.textContent =
                field.name + " - " + field.village;

            select.appendChild(option);
        });

        if (
            fields.some(field =>
                String(field.id) === previousValue
            )
        ) {
            select.value = previousValue;
        }
    }


    // Save soil sample records
    function saveSoilSamples() {

        localStorage.setItem(
            "agritwinSoilSamples",
            JSON.stringify(soilSamples)
        );

        displaySoilSamples();
        updateReportSummary();
        updateAnalyticsCharts();
        if (gisMap) renderMapFeatures("all");
        populateAISamples();
        if (typeof populateARFieldSelector === "function") populateARFieldSelector();
    }


    // Display soil samples
    function displaySoilSamples() {

        if (!soilTableBody) return;

        soilTableBody.innerHTML = "";

        soilSamples.forEach(sample => {

            const row = document.createElement("tr");

            row.innerHTML = `

                <td>${escapeHTML(sample.sampleId)}</td>

                <td>${escapeHTML(sample.fieldName)}</td>

                <td>${escapeHTML(sample.date)}</td>

                <td>${sample.ph.toFixed(2)}</td>

                <td>
                    ${sample.nitrogen}
                    ${escapeHTML(sample.nitrogenUnit)}
                </td>

                <td>
                    ${sample.phosphorus}
                    ${escapeHTML(sample.phosphorusUnit)}
                </td>

                <td>
                    ${sample.potassium}
                    ${escapeHTML(sample.potassiumUnit)}
                </td>

                <td>${sample.moisture}%</td>

                <td>${sample.organicCarbon}%</td>

                <td>${sample.ec} dS/m</td>

                <td>${sample.temperature} °C</td>

                <td>${escapeHTML(sample.source)}</td>

                <td>
                    <button
                        type="button"
                        class="delete-button"
                        data-soil-delete="${sample.id}">
                        Delete
                    </button>
                </td>

            `;

            soilTableBody.appendChild(row);
        });


        // Update dashboard soil sample count
        const sampleCount =
            document.getElementById("sampleCount");

        const sampleTotal =
            document.getElementById("sampleTotal");

        if (sampleCount) {
            sampleCount.textContent = soilSamples.length;
        }

        if (sampleTotal) {

            sampleTotal.textContent =
                soilSamples.length +
                (soilSamples.length === 1 ? " Sample" : " Samples");
        }
    }



    /* =====================================================
       4. REGISTER SOIL SAMPLE
       ===================================================== */

    if (soilForm) {

        soilForm.addEventListener("submit", async function (event) {

            event.preventDefault();


            const fieldId = Number(
                document.getElementById("sampleField").value
            );

            const selectedField = fields.find(
                field => field.id === fieldId
            );


            if (!selectedField) {

                alert(
                    "Please register and select an agricultural field first."
                );

                return;
            }


            const sample = {

                id: Date.now(),

                sampleId: "ATS-" + Date.now(),

                fieldId: fieldId,

                fieldName: selectedField.name,

                date: document.getElementById("sampleDate").value,

                depth: Number(
                    document.getElementById("sampleDepth").value
                ),

                source: document.getElementById("sampleSource").value,

                ph: Number(
                    document.getElementById("soilPH").value
                ),

                nitrogen: Number(
                    document.getElementById("nitrogen").value
                ),

                nitrogenUnit:
                    document.getElementById("nitrogenUnit").value,

                phosphorus: Number(
                    document.getElementById("phosphorus").value
                ),

                phosphorusUnit:
                    document.getElementById("phosphorusUnit").value,

                potassium: Number(
                    document.getElementById("potassium").value
                ),

                potassiumUnit:
                    document.getElementById("potassiumUnit").value,

                moisture: Number(
                    document.getElementById("moisture").value
                ),

                organicCarbon: Number(
                    document.getElementById("organicCarbon").value
                ),

                ec: Number(
                    document.getElementById("ec").value
                ),

                temperature: Number(
                    document.getElementById("temperature").value
                )
            };


            // Validate numerical measurements
            const numericValues = [

                sample.depth,
                sample.ph,
                sample.nitrogen,
                sample.phosphorus,
                sample.potassium,
                sample.moisture,
                sample.organicCarbon,
                sample.ec,
                sample.temperature
            ];


            if (
                !sample.date ||
                !sample.source ||
                numericValues.some(value => !Number.isFinite(value)) ||
                sample.depth <= 0 ||
                sample.ph < 0 ||
                sample.ph > 14 ||
                sample.nitrogen < 0 ||
                sample.phosphorus < 0 ||
                sample.potassium < 0 ||
                sample.moisture < 0 ||
                sample.moisture > 100 ||
                sample.organicCarbon < 0 ||
                sample.organicCarbon > 100 ||
                sample.ec < 0
            ) {

                alert("Please enter valid soil sample measurements.");

                return;
            }


            // Add sample
            soilSamples.push(sample);

            saveSoilSamples();

            soilForm.reset();

            document.getElementById("soilMessage").textContent =
                `Soil sample ${sample.sampleId} saved on this device.`;

            const fieldSaved = serverFieldIds.has(Number(selectedField.id))
                || await syncFieldWithDatabase(selectedField);
            if (fieldSaved) {
                const sampleToSync = soilSamples.find(item => item.sampleId === sample.sampleId) || sample;
                sampleToSync.fieldId = Number(selectedField.id);
                await syncSampleWithDatabase(sampleToSync);
            } else {
                document.getElementById("soilMessage").textContent =
                    `Soil sample ${sample.sampleId} is saved locally. It will sync after its field reaches the database.`;
            }

        });
    }



    /* =====================================================
       5. DELETE SOIL SAMPLE
       ===================================================== */

    if (soilTableBody) {

        soilTableBody.addEventListener("click", async function (event) {

            const button =
                event.target.closest("[data-soil-delete]");

            if (!button) return;

            const id = Number(button.dataset.soilDelete);

            if (
                confirm("Are you sure you want to delete this soil sample?")
            ) {

                if (serverSampleIds.has(id)) {
                    try {
                        await apiRequest(`/api/samples/${id}`, { method: "DELETE" });
                    } catch (error) {
                        document.getElementById("soilMessage").textContent = `Sample was not deleted because database sync failed: ${error.message}`;
                        return;
                    }
                }

                const deletedSample = soilSamples.find(sample => Number(sample.id) === id);
                soilSamples = soilSamples.filter(
                    sample => sample.id !== id
                );
                serverSampleIds.delete(id);
                pendingSampleIds.delete(String(deletedSample?.sampleId || ""));
                localStorage.setItem("agritwinServerSampleIds", JSON.stringify([...serverSampleIds]));
                localStorage.setItem("agritwinPendingSampleIds", JSON.stringify([...pendingSampleIds]));

                saveSoilSamples();

                document.getElementById("soilMessage").textContent =
                    "Soil sample deleted successfully!";
            }

        });
    }


/* =====================================================
   6. AI SOIL PREDICTION - FASTAPI INTEGRATION
   ===================================================== */

const aiSampleSelect = document.getElementById("aiSampleSelect");

const runSoilAnalysisButton =
    document.getElementById("runSoilAnalysis");

const aiAnalysisMessage =
    document.getElementById("aiAnalysisMessage");

const aiAnalysisResult =
    document.getElementById("aiAnalysisResult");
const storedAnalysisCount = Number(localStorage.getItem("agritwinAnalysisCount") || 0);
let soilAnalysisRunCount = Number.isFinite(storedAnalysisCount) ? Math.max(0, Math.floor(storedAnalysisCount)) : 0;
const analysisCountElement = document.getElementById("predictionCount");
if (analysisCountElement) analysisCountElement.textContent = String(soilAnalysisRunCount);


// Load registered soil samples into dropdown
function populateAISamples() {

    if (!aiSampleSelect) return;

    aiSampleSelect.innerHTML =
        '<option value="">Select Soil Sample</option>';

    soilSamples.forEach(sample => {

        const option = document.createElement("option");

        option.value = String(sample.id);

        option.textContent =
            sample.sampleId + " - " + sample.fieldName;

        aiSampleSelect.appendChild(option);
    });
}


// Display analysis results
function displayAIResults(data) {

    const information =
        document.getElementById("aiSampleInformation");

    const measurements =
        document.getElementById("aiSoilMeasurements");

    const explanation =
        document.getElementById("aiAnalysisExplanation");

    const info = data.sample_information;
    const soil = data.soil_analysis;

    information.innerHTML = `
        <div class="prediction-item">
            <strong>Sample ID</strong>
            <p>${escapeHTML(info.sample_id)}</p>
        </div>

        <div class="prediction-item">
            <strong>Agricultural Field</strong>
            <p>${escapeHTML(info.field_name)}</p>
        </div>

        <div class="prediction-item">
            <strong>Crop</strong>
            <p>${escapeHTML(info.crop)}</p>
        </div>

        <div class="prediction-item">
            <strong>Soil Type</strong>
            <p>${escapeHTML(info.soil_type)}</p>
        </div>
    `;

    measurements.innerHTML = `
        <h3>Measured Soil Properties</h3>

        <div class="prediction-item">
            <strong>Soil pH</strong>
            <p>${soil.pH.value} - ${escapeHTML(soil.pH.status)}</p>
        </div>

        <div class="prediction-item">
            <strong>Nitrogen</strong>
            <p>${soil.nitrogen.value} ${escapeHTML(soil.nitrogen.unit)}</p>
        </div>

        <div class="prediction-item">
            <strong>Phosphorus</strong>
            <p>${soil.phosphorus.value} ${escapeHTML(soil.phosphorus.unit)}</p>
        </div>

        <div class="prediction-item">
            <strong>Potassium</strong>
            <p>${soil.potassium.value} ${escapeHTML(soil.potassium.unit)}</p>
        </div>

        <div class="prediction-item">
            <strong>Soil Moisture</strong>
            <p>${soil.moisture.value}%</p>
        </div>

        <div class="prediction-item">
            <strong>Organic Carbon</strong>
            <p>${soil.organic_carbon.value}%</p>
        </div>

        <div class="prediction-item">
            <strong>Electrical Conductivity</strong>
            <p>${soil.electrical_conductivity.value} ${escapeHTML(soil.electrical_conductivity.unit)}</p>
        </div>

        <div class="prediction-item">
            <strong>Temperature</strong>
            <p>${soil.temperature.value} °C</p>
        </div>

        <div class="prediction-item">
            <strong>Sample Depth</strong>
            <p>${soil.sample_depth.value} cm</p>
        </div>
    `;

    explanation.innerHTML = `
        <h3>Analysis Information</h3>

        <div class="prediction-item">
            <p>${escapeHTML(data.message)}</p>
        </div>

        <p>
            <strong>Analysis method:</strong>
            ${escapeHTML(data.analysis_method || "Rule-based soil diagnostics")}
        </p>
    `;

    aiAnalysisResult.style.display = "block";
}


// Send selected soil sample to Python FastAPI
if (runSoilAnalysisButton) {

    runSoilAnalysisButton.addEventListener("click", async function () {

        const selectedId = Number(aiSampleSelect.value);

        const sample = soilSamples.find(
            item => item.id === selectedId
        );

        if (!sample) {

            aiAnalysisMessage.textContent =
                "Please select a registered soil sample.";

            aiAnalysisResult.style.display = "none";

            return;
        }

        const selectedField = fields.find(
            field => field.id === sample.fieldId
        );

        if (!selectedField) {

            aiAnalysisMessage.textContent =
                "The agricultural field associated with this sample was not found.";

            return;
        }

        // Check required sample values
        const requiredValues = [
            sample.ph,
            sample.nitrogen,
            sample.phosphorus,
            sample.potassium,
            sample.moisture,
            sample.organicCarbon,
            sample.ec,
            sample.temperature,
            sample.depth
        ];

        if (
            requiredValues.some(value =>
                value === undefined ||
                value === null ||
                value === "" ||
                !Number.isFinite(Number(value))
            )
        ) {

            aiAnalysisMessage.textContent =
                "This sample is missing one or more required measurements.";

            return;
        }

        const requestData = {

            field_name: sample.fieldName,

            sample_id: sample.sampleId,

            crop: selectedField.crop,

            soil_type: selectedField.soilType,

            ph: Number(sample.ph),

            nitrogen: Number(sample.nitrogen),

            phosphorus: Number(sample.phosphorus),

            potassium: Number(sample.potassium),

            moisture: Number(sample.moisture),

            organic_carbon: Number(sample.organicCarbon),

            ec: Number(sample.ec),

            temperature: Number(sample.temperature),

            sample_depth: Number(sample.depth),

            nitrogen_unit: sample.nitrogenUnit,
            phosphorus_unit: sample.phosphorusUnit,
            potassium_unit: sample.potassiumUnit,

            ec_unit: "dS/m"
        };


        aiAnalysisMessage.textContent =
            "Connecting to AgriTwin Python AI service...";

        aiAnalysisResult.style.display = "none";

        runSoilAnalysisButton.disabled = true;

        runSoilAnalysisButton.textContent = "Analysing...";


        try {

            const response = await fetchWithTimeout(
                `${apiBase}/soil/analyze`,
                {
                    method: "POST",

                    headers: {
                        "Content-Type": "application/json"
                    },

                    body: JSON.stringify(requestData)
                }
            );

            const data = await response.json();

            if (!response.ok) {

                throw new Error(
                    data.detail
                        ? JSON.stringify(data.detail)
                        : "AI analysis request failed."
                );
            }

            displayAIResults(data);
            soilAnalysisRunCount += 1;
            localStorage.setItem("agritwinAnalysisCount", String(soilAnalysisRunCount));
            if (analysisCountElement) analysisCountElement.textContent = String(soilAnalysisRunCount);

            aiAnalysisMessage.textContent =
                "Soil sample diagnostics completed.";

        }

        catch (error) {

            console.error("AI API Error:", error);

            aiAnalysisMessage.textContent =
                "Unable to connect to the AI service. Check whether the Python server is running. Details: " +
                error.message;

        }

        finally {

            runSoilAnalysisButton.disabled = false;

            runSoilAnalysisButton.textContent =
                "Analyse Soil Sample →";
        }

    });

}

function parseMIRCSVLine(line) {
    const values = [];
    let value = "";
    let quoted = false;
    for (let index = 0; index < line.length; index += 1) {
        const character = line[index];
        if (character === '"' && quoted && line[index + 1] === '"') {
            value += '"';
            index += 1;
        } else if (character === '"') {
            quoted = !quoted;
        } else if (character === "," && !quoted) {
            values.push(value.trim());
            value = "";
        } else {
            value += character;
        }
    }
    if (quoted) throw new Error("The CSV contains an unclosed quoted value.");
    values.push(value.trim());
    return values;
}

const runMIRPredictionButton = document.getElementById("runMirPrediction");
if (runMIRPredictionButton) runMIRPredictionButton.addEventListener("click", async function () {
    const fileInput = document.getElementById("mirSpectrumInput");
    const message = document.getElementById("mirPredictionMessage");
    const resultPanel = document.getElementById("mirPredictionResult");
    const file = fileInput.files && fileInput.files[0];
    if (!file) {
        message.textContent = "Choose a one-row MIR spectrum CSV first.";
        resultPanel.style.display = "none";
        return;
    }
    if (file.size > 5 * 1024 * 1024) {
        message.textContent = "Choose a CSV file smaller than 5 MB.";
        return;
    }

    runMIRPredictionButton.disabled = true;
    runMIRPredictionButton.textContent = "Predicting...";
    message.textContent = "Checking spectrum columns and running the MIR model...";
    resultPanel.style.display = "none";
    try {
        const rows = (await file.text()).replace(/^\uFEFF/, "").trim().split(/\r?\n/).filter(Boolean);
        if (rows.length !== 2) throw new Error("Use a CSV with one header row and exactly one spectrum row.");
        const featureNames = parseMIRCSVLine(rows[0]);
        const featureValues = parseMIRCSVLine(rows[1]);
        if (!featureNames.length || featureNames.length !== featureValues.length) {
            throw new Error("Spectrum header and values must have the same number of columns.");
        }
        const selectedSample = soilSamples.find(item => String(item.id) === String(aiSampleSelect.value));
        const response = await fetchWithTimeout(`${apiBase}/soil/predict/organic-carbon`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ feature_names: featureNames, feature_values: featureValues, sample_id: selectedSample?.sampleId || null })
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail ? JSON.stringify(data.detail) : "The MIR prediction request failed.");
        const comparison = selectedSample
            ? `<p>Recorded laboratory value for ${escapeHTML(selectedSample.sampleId)}: ${escapeHTML(selectedSample.organicCarbon)}%</p>`
            : "";
        resultPanel.innerHTML = `<strong>Predicted organic carbon: ${escapeHTML(data.predicted_organic_carbon_percent)}%</strong><p>Model: ${escapeHTML(data.model_name)} · ${escapeHTML(data.input_feature_count)} wavelength features</p>${comparison}<p>Held-out model R²: ${escapeHTML(data.test_metrics.r2)} · RMSE: ${escapeHTML(data.test_metrics.rmse)}</p>`;
        resultPanel.style.display = "block";
        message.textContent = data.message;
    } catch (error) {
        message.textContent = error.message;
    } finally {
        runMIRPredictionButton.disabled = false;
        runMIRPredictionButton.textContent = "Predict Organic Carbon";
    }
});


// Populate the AI sample dropdown
populateAISamples();


    /* =====================================================
       6. FIELD MAP AND REPORTS
       ===================================================== */

    let gisMap = null, mapFeatures = null, currentTileLayer = null, showFertilityZones = true;
    let radarChartInstance = null, barChartInstance = null;

    function getSampleForField(fieldId) {
        const matches = soilSamples.filter(sample => String(sample.fieldId) === String(fieldId));
        return matches.length ? matches[matches.length - 1] : null;
    }

    function getFertilityScore(sample) {
        if (!sample) return 0;
        const ph = Math.max(0, 100 - Math.abs((Number(sample.ph) || 7) - 6.5) * 18);
        const n = Math.min(100, (Number(sample.nitrogen) || 0) / 2.2);
        const p = Math.min(100, (Number(sample.phosphorus) || 0) * 3.2);
        const k = Math.min(100, (Number(sample.potassium) || 0) / 2.4);
        const oc = Math.min(100, (Number(sample.organicCarbon) || 0) * 100);
        return Math.round(ph * 0.2 + n * 0.25 + p * 0.2 + k * 0.2 + oc * 0.15);
    }

    function populateMapFieldDropdown() {
        const select = document.getElementById("mapFieldSelect");
        if (!select) return;
        const selected = select.value || "all";
        select.innerHTML = '<option value="all">All Registered Fields</option>' + fields.map(field =>
            `<option value="${escapeHTML(field.id)}">${escapeHTML(field.name)}</option>`
        ).join("");
        if ([...select.options].some(option => option.value === selected)) select.value = selected;
    }

    function initGisMap() {
        const mapElement = document.getElementById("gisMap");
        if (!mapElement || typeof L === "undefined") return;
        gisMap = L.map(mapElement, { zoomControl: true }).setView([11.4, 79.69], 12);
        const layers = {
            satellite: L.tileLayer("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", { attribution: "Tiles © Esri" }),
            osm: L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OpenStreetMap" }),
            terrain: L.tileLayer("https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png", { attribution: "© OpenTopoMap" })
        };
        currentTileLayer = layers.satellite;
        currentTileLayer.addTo(gisMap);
        mapFeatures = L.layerGroup().addTo(gisMap);
        populateMapFieldDropdown();
        renderMapFeatures("all");
        const fieldSelect = document.getElementById("mapFieldSelect");
        const layerSelect = document.getElementById("mapLayerSelect");
        if (fieldSelect) fieldSelect.addEventListener("change", () => renderMapFeatures(fieldSelect.value));
        if (layerSelect) layerSelect.addEventListener("change", function () {
            if (currentTileLayer) gisMap.removeLayer(currentTileLayer);
            currentTileLayer = layers[this.value] || layers.satellite;
            currentTileLayer.addTo(gisMap);
        });
        const fitButton = document.getElementById("btnFitMap");
        if (fitButton) fitButton.addEventListener("click", () => renderMapFeatures(fieldSelect ? fieldSelect.value : "all", true));
        const zoneButton = document.getElementById("btnToggleZones");
        if (zoneButton) zoneButton.addEventListener("click", function () {
            showFertilityZones = !showFertilityZones;
            this.textContent = `🌈 Fertility Zones: ${showFertilityZones ? "ON" : "OFF"}`;
            this.classList.toggle("active-toggle", showFertilityZones);
            renderMapFeatures(fieldSelect ? fieldSelect.value : "all");
        });
        const markerButton = document.getElementById("btnAddMarker");
        if (markerButton) markerButton.addEventListener("click", function () {
            const point = gisMap.getCenter();
            L.marker(point).addTo(mapFeatures).bindPopup(`Field test point<br>${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}`).openPopup();
        });
        window.setTimeout(() => gisMap.invalidateSize(), 250);
    }

    function renderMapFeatures(filter, fit) {
        if (!gisMap || !mapFeatures) return;
        mapFeatures.clearLayers();
        const visible = fields.filter(field => (filter === "all" || String(field.id) === String(filter))
            && Number.isFinite(Number(field.latitude)) && Number.isFinite(Number(field.longitude))
            && field.latitude !== "" && field.longitude !== "");
        const points = [];
        visible.forEach(field => {
            const latlng = [Number(field.latitude), Number(field.longitude)];
            points.push(latlng);
            L.marker(latlng).addTo(mapFeatures).bindPopup(`<strong>${escapeHTML(field.name)}</strong><br>${escapeHTML(field.village || "")}`);
            if (showFertilityZones) {
                const sample = getSampleForField(field.id);
                if (sample) {
                    const score = getFertilityScore(sample);
                    const color = score >= 80 ? "#2e7d32" : score >= 60 ? "#f9a825" : "#c62828";
                    L.circle(latlng, { radius: 55, color, fillColor: color, fillOpacity: 0.3, weight: 1 }).addTo(mapFeatures)
                        .bindPopup(`${escapeHTML(field.name)} fertility score: ${score}/100`);
                }
            }
        });
        if (fit && points.length) gisMap.fitBounds(points, { padding: [30, 30], maxZoom: 16 });
    }

    function updateReportSummary() {
        const set = (id, value) => { const element = document.getElementById(id); if (element) element.textContent = value; };
        set("repTotalFields", fields.length);
        set("repTotalSamples", soilSamples.length);
        if (!soilSamples.length) { set("repAvgPH", "--"); set("repAvgFertility", "--"); return; }
        const meanPH = soilSamples.reduce((sum, item) => sum + (Number(item.ph) || 0), 0) / soilSamples.length;
        const meanSFI = soilSamples.reduce((sum, item) => sum + getFertilityScore(item), 0) / soilSamples.length;
        set("repAvgPH", `${meanPH.toFixed(2)} pH`);
        set("repAvgFertility", `${meanSFI.toFixed(0)} / 100`);
    }

    function initAnalyticsCharts() {
        if (typeof Chart === "undefined") return;
        const radarCanvas = document.getElementById("radarChartCanvas");
        const barCanvas = document.getElementById("barChartCanvas");
        if (radarCanvas) {
            radarChartInstance = new Chart(radarCanvas, {
                type: "radar",
                data: { labels: ["N", "P", "K", "Organic Carbon", "pH"], datasets: [{ label: "Latest soil sample", data: [0, 0, 0, 0, 0], backgroundColor: "rgba(46,125,50,.18)", borderColor: "#2e7d32", pointBackgroundColor: "#2e7d32" }] },
                options: { responsive: true, maintainAspectRatio: false, scales: { r: { min: 0, max: 100, ticks: { stepSize: 20 } } } }
            });
        }
        if (barCanvas) {
            barChartInstance = new Chart(barCanvas, {
                type: "bar",
                data: { labels: [], datasets: [{ label: "Fertility Index", data: [], backgroundColor: "#4b9a5d", borderRadius: 5 }] },
                options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, max: 100 } }, plugins: { legend: { display: false } } }
            });
        }
        updateAnalyticsCharts();
    }

    function updateAnalyticsCharts() {
        if (radarChartInstance && soilSamples.length) {
            const sample = soilSamples[soilSamples.length - 1];
            const normalize = (value, max) => Math.min(100, Math.max(0, Number(value || 0) / max * 100));
            radarChartInstance.data.datasets[0].data = [normalize(sample.nitrogen, 220), normalize(sample.phosphorus, 32), normalize(sample.potassium, 240), normalize(sample.organicCarbon, 1), Math.max(0, 100 - Math.abs((Number(sample.ph) || 7) - 6.5) * 18)];
            radarChartInstance.update();
        }
        if (barChartInstance) {
            barChartInstance.data.labels = fields.map(field => field.name);
            barChartInstance.data.datasets[0].data = fields.map(field => getFertilityScore(getSampleForField(field.id)));
            barChartInstance.update();
        }
    }

    const printCardButton = document.getElementById("btnPrintHealthCard");
    if (printCardButton) printCardButton.addEventListener("click", function () {
        const existing = document.querySelector(".print-health-card");
        if (existing) existing.remove();
        const card = document.createElement("article");
        card.className = "print-health-card";
        const sample = soilSamples[soilSamples.length - 1];
        const field = sample && fields.find(item => String(item.id) === String(sample.fieldId));
        card.innerHTML = `<h1>AgriTwin Soil Health Card</h1><p>Field: ${escapeHTML((field && field.name) || "Not selected")}</p><p>Tested samples: ${soilSamples.length}</p><p>Average pH: ${document.getElementById("repAvgPH").textContent}</p><p>Mean fertility index: ${document.getElementById("repAvgFertility").textContent}</p>${sample ? `<hr><h2>Latest soil sample</h2><p>pH: ${escapeHTML(sample.ph)}</p><p>N: ${escapeHTML(sample.nitrogen)} mg/kg · P: ${escapeHTML(sample.phosphorus)} mg/kg · K: ${escapeHTML(sample.potassium)} mg/kg</p><p>Moisture: ${escapeHTML(sample.moisture)}% · Organic carbon: ${escapeHTML(sample.organicCarbon)}%</p>` : "<p>No soil sample has been recorded.</p>"}`;
        document.body.appendChild(card);
        window.print();
        window.setTimeout(() => card.remove(), 500);
    });


    /* =====================================================
       7. INTERACTIVE SOIL CUTAWAY
       ===================================================== */

    let threeScene, threeCamera, threeRenderer, threeControls;
    let soilBlockGroup, topsoilMesh, rootzoneMesh, subsoilMesh, grassMesh, bedrockMesh;
    let rootSystemGroup, moistureDropGroup;
    let isAutoRotating = true;
    let isMoistureMode = false;
    let activeLayerFilter = "all";

    function initThreeJsViewer() {
        const container = document.getElementById("threeContainer");
        if (!container || typeof THREE === "undefined") return;
        const width = container.clientWidth || 900;
        const height = container.clientHeight || 540;
        threeScene = new THREE.Scene();
        threeScene.background = new THREE.Color(0x17241c);
        threeScene.fog = new THREE.FogExp2(0x17241c, 0.006);
        threeCamera = new THREE.PerspectiveCamera(38, width / height, 0.1, 1000);
        threeCamera.position.set(10, 6, 11);
        threeRenderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
        threeRenderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        threeRenderer.setSize(width, height);
        threeRenderer.shadowMap.enabled = true;
        if ("outputEncoding" in threeRenderer && THREE.sRGBEncoding) threeRenderer.outputEncoding = THREE.sRGBEncoding;
        container.insertBefore(threeRenderer.domElement, container.firstChild);

        if (THREE.OrbitControls) {
            threeControls = new THREE.OrbitControls(threeCamera, threeRenderer.domElement);
            threeControls.enableDamping = true;
            threeControls.dampingFactor = 0.06;
            threeControls.maxPolarAngle = Math.PI / 2 - 0.04;
            threeControls.target.set(0, -0.1, 0);
        }
        threeScene.add(new THREE.HemisphereLight(0xe8f3e5, 0x584631, 1.2));
        const sun = new THREE.DirectionalLight(0xffe3b8, 1.6);
        sun.position.set(12, 20, 14);
        sun.castShadow = true;
        threeScene.add(sun);
        threeScene.add(new THREE.DirectionalLight(0xb4d5de, 0.45));

        soilBlockGroup = new THREE.Group();
        threeScene.add(soilBlockGroup);
        buildSoilDiorama();

        const rotateButton = document.getElementById("btnToggleRotate");
        const moistureButton = document.getElementById("btnToggleMoisture");
        const resetButton = document.getElementById("btnReset3DCamera");
        const layerButtons = document.querySelectorAll(".filter-pill[data-layer]");
        if (rotateButton) rotateButton.addEventListener("click", function () {
            isAutoRotating = !isAutoRotating;
            this.textContent = `🔄 Auto-Rotate: ${isAutoRotating ? "ON" : "OFF"}`;
            this.classList.toggle("active-toggle", isAutoRotating);
        });
        if (moistureButton) moistureButton.addEventListener("click", function () {
            isMoistureMode = !isMoistureMode;
            this.textContent = `💧 Moisture: ${isMoistureMode ? "ON" : "OFF"}`;
            this.classList.toggle("active-toggle", isMoistureMode);
            updateStrataMaterials();
        });
        if (resetButton) resetButton.addEventListener("click", function () {
            threeCamera.position.set(10, 6, 11);
            if (threeControls) threeControls.target.set(0, -0.1, 0);
        });
        layerButtons.forEach(button => button.addEventListener("click", function () {
            layerButtons.forEach(item => item.classList.remove("active"));
            this.classList.add("active");
            activeLayerFilter = this.dataset.layer;
            filterStrataLayers(activeLayerFilter);
        }));
        window.addEventListener("resize", function () {
            if (!threeRenderer || !threeCamera || !container.clientWidth) return;
            threeCamera.aspect = container.clientWidth / container.clientHeight;
            threeCamera.updateProjectionMatrix();
            threeRenderer.setSize(container.clientWidth, container.clientHeight);
        });
        (function render() {
            requestAnimationFrame(render);
            if (isAutoRotating) soilBlockGroup.rotation.y += 0.0025;
            if (threeControls) threeControls.update();
            threeRenderer.render(threeScene, threeCamera);
        })();
    }

    function buildSoilDiorama() {
        const width = 8.4, depth = 5.6, front = 2.84;
        function soilTexture(base, fleck) {
            const canvas = document.createElement("canvas");
            canvas.width = canvas.height = 256;
            const ctx = canvas.getContext("2d");
            ctx.fillStyle = base; ctx.fillRect(0, 0, 256, 256);
            for (let i = 0; i < 650; i += 1) {
                const alpha = Math.round((0.08 + Math.random() * 0.18) * 255).toString(16).padStart(2, "0");
                ctx.fillStyle = fleck + alpha;
                ctx.beginPath(); ctx.arc(Math.random() * 256, Math.random() * 256, 1 + Math.random() * 3, 0, Math.PI * 2); ctx.fill();
            }
            const texture = new THREE.CanvasTexture(canvas);
            texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
            texture.repeat.set(2, 1);
            return texture;
        }
        function layer(height, y, base, fleck, name) {
            const material = new THREE.MeshLambertMaterial({ map: soilTexture(base, fleck) });
            const mesh = new THREE.Mesh(new THREE.BoxGeometry(width, height, depth), material);
            mesh.position.y = y; mesh.name = name; mesh.castShadow = true; mesh.receiveShadow = true;
            soilBlockGroup.add(mesh);
            return mesh;
        }
        grassMesh = new THREE.Mesh(new THREE.BoxGeometry(width, 0.18, depth), new THREE.MeshLambertMaterial({ color: 0x477c39 }));
        grassMesh.position.y = 1.64; grassMesh.name = "grass"; soilBlockGroup.add(grassMesh);
        topsoilMesh = layer(0.84, 1.13, "#684631", "#c28d5c", "topsoil");
        rootzoneMesh = layer(0.84, 0.29, "#98704b", "#d3aa74", "rootzone");
        subsoilMesh = layer(1.68, -0.97, "#b08b60", "#e0c28c", "subsoil");
        bedrockMesh = new THREE.Mesh(new THREE.BoxGeometry(width, 0.32, depth), new THREE.MeshLambertMaterial({ color: 0x56544a }));
        bedrockMesh.position.y = -1.97; bedrockMesh.name = "bedrock"; soilBlockGroup.add(bedrockMesh);

        [["TOPSOIL  0-15 cm", 1.13, 0x77a85e, "topsoil"], ["ROOT ZONE  15-30 cm", 0.29, 0xd1a46a, "rootzone"], ["SUBSOIL  30-60 cm", -0.97, 0x82a8bd, "subsoil"]].forEach(([label, y, color, layerName]) => {
            const canvas = document.createElement("canvas"); canvas.width = 512; canvas.height = 112;
            const ctx = canvas.getContext("2d");
            ctx.fillStyle = "rgba(18,26,20,.9)"; ctx.fillRect(0, 0, 512, 112);
            ctx.fillStyle = `#${color.toString(16).padStart(6, "0")}`; ctx.fillRect(0, 0, 9, 112);
            ctx.fillStyle = "#fff"; ctx.font = "700 27px Arial"; ctx.textBaseline = "middle"; ctx.fillText(label, 28, 56);
            const texture = new THREE.CanvasTexture(canvas);
            const tag = new THREE.Mesh(new THREE.PlaneGeometry(2.8, 0.62), new THREE.MeshBasicMaterial({ map: texture, transparent: true, side: THREE.DoubleSide }));
            tag.position.set(width / 2 + 0.035, y, 0); tag.rotation.y = Math.PI / 2; tag.name = "horizonLabel"; tag.userData.layer = layerName;
            soilBlockGroup.add(tag);
        });

        const cropGroup = new THREE.Group(); cropGroup.name = "crop";
        [-1.55, 0, 1.55].forEach((z, row) => {
            for (let i = 0; i < 7; i += 1) {
                const x = -3.3 + i * 1.1, h = 0.62 + (i % 3) * 0.09;
                const green = [0x4f8b3e, 0x6b9d45, 0x88ad55][(i + row) % 3];
                const stalk = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.055, h, 7), new THREE.MeshLambertMaterial({ color: green }));
                stalk.position.set(x, 1.73 + h / 2, z); cropGroup.add(stalk);
                [-1, 1].forEach(side => {
                    const leaf = new THREE.Mesh(new THREE.ConeGeometry(0.075, 0.38, 5), new THREE.MeshLambertMaterial({ color: green }));
                    leaf.position.set(x + side * 0.11, 1.92 + h * 0.45, z); leaf.rotation.z = side * -0.72; cropGroup.add(leaf);
                });
            }
        });
        soilBlockGroup.add(cropGroup);

        rootSystemGroup = new THREE.Group(); rootSystemGroup.name = "rootSystem";
        const rootMaterial = new THREE.MeshBasicMaterial({ color: 0xe7c99a });
        function addRoot(start, end, radius) {
            const a = new THREE.Vector3(start[0], start[1], front + 0.035), b = new THREE.Vector3(end[0], end[1], front + 0.035);
            const delta = new THREE.Vector3().subVectors(b, a);
            const segment = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.62, radius, delta.length(), 6), rootMaterial);
            segment.position.copy(a).add(b).multiplyScalar(0.5); segment.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), delta.normalize());
            rootSystemGroup.add(segment);
        }
        [-2.6, 0, 2.6].forEach(x => {
            addRoot([x, 0.72], [x, 0.16], 0.075); addRoot([x, 0.16], [x - 0.28, -0.42], 0.05);
            addRoot([x, 0.16], [x + 0.31, -0.54], 0.05); addRoot([x - 0.28, -0.42], [x - 0.58, -0.72], 0.027);
            addRoot([x + 0.31, -0.54], [x + 0.52, -0.88], 0.027); addRoot([x, -0.02], [x + 0.02, -0.94], 0.035);
        });
        soilBlockGroup.add(rootSystemGroup);

        moistureDropGroup = new THREE.Group(); moistureDropGroup.name = "moistureDrops";
        [[-3.2, 0.72], [-1.5, 0.35], [0.2, -0.35], [1.7, -0.78], [3.1, -1.35]].forEach(([x, y], i) => {
            const bead = new THREE.Mesh(new THREE.SphereGeometry(0.09 + (i % 2) * 0.025, 12, 10), new THREE.MeshBasicMaterial({ color: i < 2 ? 0x75b9d1 : 0x3b91c7 }));
            bead.position.set(x, y, front + 0.08); moistureDropGroup.add(bead);
        });
        moistureDropGroup.visible = false; soilBlockGroup.add(moistureDropGroup);
    }

    function updateStrataMaterials() {
        const colors = isMoistureMode ? [0xb8783d, 0x68a879, 0x478bd0] : [0xffffff, 0xffffff, 0xffffff];
        [topsoilMesh, rootzoneMesh, subsoilMesh].forEach((mesh, index) => {
            if (mesh && mesh.material && mesh.material.color) mesh.material.color.setHex(colors[index]);
        });
        if (moistureDropGroup) moistureDropGroup.visible = isMoistureMode && activeLayerFilter === "all";
    }

    function filterStrataLayers(layer) {
        const hud = document.getElementById("threeHudLayer");
        const show = layer === "all" || layer === "topsoil";
        soilBlockGroup.children.forEach(object => {
            if (object.name === "crop") object.visible = show;
            if (object.name === "horizonLabel") object.visible = layer === "all" || object.userData.layer === layer;
        });
        rootSystemGroup.visible = layer === "all" || layer === "rootzone";
        if (moistureDropGroup) moistureDropGroup.visible = isMoistureMode && layer === "all";
        grassMesh.visible = layer === "all" || layer === "topsoil";
        topsoilMesh.visible = layer === "all" || layer === "topsoil";
        rootzoneMesh.visible = layer === "all" || layer === "rootzone";
        subsoilMesh.visible = layer === "all" || layer === "subsoil";
        bedrockMesh.visible = layer === "all" || layer === "subsoil";
        if (hud) hud.textContent = layer === "all" ? "Layer: All Horizons (Surface to 60cm)" : `Layer: ${layer} horizon`;
    }

    /* =====================================================
       8. PHOTO FIELD IDENTIFICATION AND SOIL OVERLAY
       ===================================================== */

    let isARActive = false, arHudTimer = null, arStream = null;
    let arHasSoilSample = false;
    const btnSimulateAR = document.getElementById("btnSimulateAR");
    const btnToggleARCamera = document.getElementById("btnToggleARCamera");
    const arViewport = document.getElementById("arViewport");
    const arDemoField = document.getElementById("arDemoField");
    const arVideo = document.getElementById("arVideo");
    const arStatusMsg = document.getElementById("arStatusMsg");
    const arRecognitionStatus = document.getElementById("arRecognitionStatus");
    const arTargetField = document.getElementById("arTargetField");
    const arPhotoInput = document.getElementById("arPhotoInput");
    const btnIdentifyARPhoto = document.getElementById("btnIdentifyARPhoto");
    const arDepthPanel = document.getElementById("arDepthPanel");
    const arFloatingCard = document.getElementById("arFloatingCard");
    const defaultDemoPhoto = arDemoField ? arDemoField.getAttribute("src") : "";
    let currentARPhotoURL = null;
    let selectedARPhotoReady = false;

    function updateArFloatingCard(data) {
        arHasSoilSample = true;
        const values = { arCardField: `Field: ${data.field || "Selected field"}`, arCardFertility: data.fertility || "Saved sample", arPH: data.ph, arN: data.n, arP: data.p, arK: data.k, arMoisture: data.moisture, arTemperature: data.temperature, arEC: data.ec, arOC: data.oc, arRecShort: data.crops ? `Recommended crop: ${data.crops}` : "Saved soil sample" };
        Object.entries(values).forEach(([id, value]) => {
            const element = document.getElementById(id);
            if (element && value !== undefined && value !== null) element.textContent = value;
        });
        if (isARActive && arRecognitionStatus && arRecognitionStatus.classList.contains("is-recognized")) setARFieldRecognition(true);
    }

    function updateARFieldCard() {
        if (!arTargetField) return;
        const field = fields.find(item => String(item.id) === arTargetField.value);
        if (!field) return;
        const label = document.getElementById("arFieldNameLabel");
        if (label) label.textContent = field.name.toUpperCase();
        const candidates = soilSamples.filter(item => String(item.fieldId) === String(field.id));
        const sample = candidates[candidates.length - 1];
        const coordinates = document.getElementById("arFieldCoordinates");
        const hasGps = field.latitude !== "" && field.longitude !== "" && field.latitude != null && field.longitude != null;
        if (coordinates) {
            const gpsText = hasGps ? `GPS: ${field.latitude}, ${field.longitude}` : "GPS coordinates are not saved";
            const sampleParts = sample ? [sample.sampleId, sample.date, sample.source].filter(Boolean) : [];
            const sampleText = sample ? `Record: ${sampleParts.join(" · ") || "saved sample"}` : "No saved soil sample";
            coordinates.textContent = `${gpsText} · ${sampleText}`;
        }
        if (!sample) {
            arHasSoilSample = false;
            const title = document.getElementById("arCardField");
            const badge = document.getElementById("arCardFertility");
            if (title) title.textContent = `Field: ${field.name}`;
            if (badge) badge.textContent = "No soil sample";
            if (isARActive && arRecognitionStatus.classList.contains("is-recognized")) setARFieldRecognition(true);
            return;
        }
        updateArFloatingCard({
            field: field.name, fertility: sample.fertilityClass || sample.fertility || "Saved sample", ph: sample.ph,
            n: `${sample.nitrogen} ${sample.nitrogenUnit || "mg/kg"}`,
            p: `${sample.phosphorus} ${sample.phosphorusUnit || "mg/kg"}`,
            k: `${sample.potassium} ${sample.potassiumUnit || "mg/kg"}`,
            moisture: `${sample.moisture}%`, temperature: `${sample.temperature} °C`, ec: `${sample.ec} ${sample.ecUnit || "dS/m"}`, oc: `${sample.organicCarbon}%`, crops: field.crop || ""
        });
    }

    function setARFieldRecognition(found) {
        const demo = arViewport.classList.contains("is-demo");
        const photoMode = arViewport.classList.contains("is-photo");
        const cameraMode = arViewport.classList.contains("is-camera");
        arViewport.classList.toggle("has-field-like-scene", found === true);
        if (arRecognitionStatus) {
            arRecognitionStatus.textContent = found === null ? "CHECKING FIELD" : found ? (demo ? "DEMO CROP-LIKE SCENE" : cameraMode ? "CROP-LIKE SCENE DETECTED" : "CROP-LIKE PHOTO DETECTED") : "FIELD NOT RECOGNIZED";
            if (found === true && photoMode) arRecognitionStatus.textContent = "CROP-LIKE PHOTO DETECTED";
            arRecognitionStatus.classList.toggle("is-recognized", found === true);
            arRecognitionStatus.classList.toggle("is-unrecognized", found === false);
        }
        if (arDepthPanel) arDepthPanel.style.display = found === true ? "" : "none";
        if (arFloatingCard) arFloatingCard.style.display = found === true && arHasSoilSample ? "" : "none";
        if (found === null) arStatusMsg.textContent = `Checking the ${cameraMode ? "live camera view" : "selected image"} for a crop-like scene...`;
        else if (!found) arStatusMsg.textContent = "Field not recognized in this photo. Choose a clear crop-field image and try again.";
        else if (!arHasSoilSample) arStatusMsg.textContent = `Crop-like ${cameraMode ? "camera scene" : "photo"} detected. No soil sample is saved for the selected field location.`;
        else arStatusMsg.textContent = demo ? "Demo crop photo detected. Showing the saved soil sample for the selected location." : `Crop-like ${cameraMode ? "camera scene" : "photo"} detected. Showing the selected field's saved soil sample; this check does not verify the exact plot.`;
    }

    function analyzeARPhoto(image) {
        const canvas = document.createElement("canvas");
        canvas.width = 72;
        canvas.height = 48;
        const context = canvas.getContext("2d", { willReadFrequently: true });
        const sourceWidth = image && (image.videoWidth || image.naturalWidth);
        const sourceHeight = image && (image.videoHeight || image.naturalHeight);
        if (!context || !sourceWidth || !sourceHeight) {
            setARFieldRecognition(false);
            return;
        }
        try {
            context.drawImage(image, 0, 0, canvas.width, canvas.height);
            const pixels = context.getImageData(0, 0, canvas.width, canvas.height).data;
            const greenByCell = new Array(24).fill(0);
            const totalByCell = new Array(24).fill(0);
            let greenPixels = 0;
            for (let y = 0; y < canvas.height; y += 1) {
                for (let x = 0; x < canvas.width; x += 1) {
                    const i = (y * canvas.width + x) * 4;
                    const red = pixels[i], green = pixels[i + 1], blue = pixels[i + 2];
                    const cell = Math.floor(y / 12) * 6 + Math.floor(x / 12);
                    totalByCell[cell] += 1;
                    if (green > 55 && green > red * 1.12 && green > blue * 1.08 && green - red > 12) {
                        greenPixels += 1;
                        greenByCell[cell] += 1;
                    }
                }
            }
            const spread = greenByCell.filter((count, i) => count / totalByCell[i] > 0.16).length;
            setARFieldRecognition(greenPixels / (canvas.width * canvas.height) >= 0.18 && spread >= 7);
        } catch (error) {
            console.warn("Photo inspection failed:", error);
            setARFieldRecognition(false);
            arStatusMsg.textContent = "This photo could not be inspected. Choose a standard JPG or PNG image.";
        }
    }

    function populateARFieldSelector() {
        if (!arTargetField) return;
        const previousSelection = arTargetField.value;
        arTargetField.innerHTML = fields.length
            ? fields.map(field => {
                const gps = field.latitude && field.longitude ? `${field.latitude}, ${field.longitude}` : "GPS not saved";
                return `<option value="${escapeHTML(field.id)}">${escapeHTML(field.name)} · ${escapeHTML(gps)}</option>`;
            }).join("")
            : '<option value="">No saved field locations</option>';
        if (fields.some(field => String(field.id) === previousSelection)) arTargetField.value = previousSelection;
        else if (fields.length) arTargetField.value = String(fields[0].id);
        arTargetField.onchange = updateARFieldCard;
        updateARFieldCard();
    }

    function initArModule() {
        if (!arViewport || !arPhotoInput || !btnIdentifyARPhoto) return;
        populateARFieldSelector();
        arDepthPanel.style.display = "none";
        arFloatingCard.style.display = "none";

        arPhotoInput.addEventListener("change", function () {
            const file = this.files && this.files[0];
            if (!file) return;
            if (!file.type.startsWith("image/")) {
                arStatusMsg.textContent = "Choose a JPG, PNG, or other image file.";
                this.value = "";
                return;
            }
            if (file.size > 15 * 1024 * 1024) {
                arStatusMsg.textContent = "Choose an image smaller than 15 MB.";
                this.value = "";
                return;
            }
            if (currentARPhotoURL) URL.revokeObjectURL(currentARPhotoURL);
            currentARPhotoURL = URL.createObjectURL(file);
            selectedARPhotoReady = false;
            displayARPhoto(currentARPhotoURL, false, false);
            arStatusMsg.textContent = "Photo loaded. Select its saved field location, then identify the photo.";
        });

        btnIdentifyARPhoto.addEventListener("click", function () {
            const liveCameraReady = Boolean(arStream && arVideo.videoWidth);
            const selectedPhotoReady = selectedARPhotoReady && arDemoField.naturalWidth;
            if (!liveCameraReady && !selectedPhotoReady) {
                arStatusMsg.textContent = "Choose a field photo first, or try the demo photo.";
                return;
            }
            if (!arTargetField.value) {
                arStatusMsg.textContent = "Select a saved field and GPS location before showing its soil data.";
                return;
            }
            setARFieldRecognition(null);
            analyzeARPhoto(liveCameraReady ? arVideo : arDemoField);
        });
        if (btnSimulateAR) btnSimulateAR.addEventListener("click", simulateARFeed);
        if (btnToggleARCamera) btnToggleARCamera.addEventListener("click", function () {
            if (arStream) stopARCamera();
            else startARCamera();
        });
    }

    async function startARCamera() {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.isSecureContext) {
            arStatusMsg.textContent = "Live camera needs HTTPS or localhost. Use photo upload, or open the project through its local server.";
            return;
        }
        try {
            arStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
            arVideo.srcObject = arStream;
            arVideo.style.display = "block";
            arDemoField.style.display = "none";
            arViewport.style.display = "block";
            arViewport.classList.remove("is-demo", "is-photo");
            arViewport.classList.add("is-camera");
            isARActive = true;
            selectedARPhotoReady = false;
            arDepthPanel.style.display = "none";
            arFloatingCard.style.display = "none";
            document.getElementById("arModeLabel").textContent = "LIVE CAMERA";
            btnToggleARCamera.textContent = "Stop Camera";
            btnIdentifyARPhoto.textContent = "Scan Current View & Show Data";
            arRecognitionStatus.textContent = "CAMERA READY";
            arRecognitionStatus.classList.remove("is-recognized", "is-unrecognized");
            arStatusMsg.textContent = "Live preview started. Select a saved field location, then identify the current view to show its saved sample.";
            startARHUD();
            await arVideo.play();
        } catch (error) {
            stopARCamera();
            arStatusMsg.textContent = error.name === "NotAllowedError"
                ? "Camera permission was denied. Allow camera access in the browser, or choose a field photo instead."
                : "The camera could not start. Check that a camera is connected and available, or choose a field photo.";
        }
    }

    function stopARCamera() {
        if (arStream) arStream.getTracks().forEach(track => track.stop());
        arStream = null;
        if (arVideo) {
            arVideo.pause();
            arVideo.srcObject = null;
            arVideo.style.display = "none";
        }
        if (btnToggleARCamera) btnToggleARCamera.textContent = "Use Live Camera";
        if (btnIdentifyARPhoto) btnIdentifyARPhoto.textContent = "Identify Photo & Show Data";
        if (arViewport) arViewport.classList.remove("is-camera");
        if (arViewport) arViewport.style.display = "none";
        isARActive = false;
        if (arHudTimer) clearInterval(arHudTimer);
        arHudTimer = null;
        if (arRecognitionStatus) {
            arRecognitionStatus.classList.remove("is-recognized", "is-unrecognized");
            arRecognitionStatus.textContent = "WAITING FOR VIEW";
        }
        if (arDepthPanel) arDepthPanel.style.display = "none";
        if (arFloatingCard) arFloatingCard.style.display = "none";
        if (arStatusMsg) arStatusMsg.textContent = "Live camera stopped. Upload a field photo or start the camera again.";
    }

    function displayARPhoto(source, isDemo, identifyOnLoad) {
        if (arStream) stopARCamera();
        arDemoField.onload = function () {
            selectedARPhotoReady = true;
            arDemoField.style.display = "block";
            if (identifyOnLoad) analyzeARPhoto(arDemoField);
        };
        arDemoField.onerror = function () {
            selectedARPhotoReady = false;
            setARFieldRecognition(false);
            arStatusMsg.textContent = "Photo could not be loaded. Choose another image file.";
        };
        arViewport.style.display = "block";
        arViewport.classList.toggle("is-demo", isDemo);
        arViewport.classList.toggle("is-photo", !isDemo);
        arDemoField.style.display = "block";
        arVideo.style.display = "none";
        isARActive = true;
        document.getElementById("arModeLabel").textContent = isDemo ? "DEMO PHOTO" : "FIELD PHOTO";
        startARHUD();
        if (arDemoField.src === source && arDemoField.complete && arDemoField.naturalWidth) {
            selectedARPhotoReady = true;
            if (identifyOnLoad) analyzeARPhoto(arDemoField);
        } else {
            arDemoField.src = source;
        }
    }

    function simulateARFeed() {
        if (!defaultDemoPhoto) return;
        selectedARPhotoReady = true;
        displayARPhoto(defaultDemoPhoto, true, true);
        arStatusMsg.textContent = "Analyzing the included demo field photo...";
    }
    function startARHUD() {
        if (arHudTimer) clearInterval(arHudTimer);
        const clock = document.getElementById("arTimeDisplay");
        function updateClock() { if (clock) clock.textContent = new Date().toLocaleTimeString([], { hour12: false }); }
        updateClock(); arHudTimer = setInterval(updateClock, 1000);
    }



    /* =====================================================
       6. INITIALIZE APPLICATION
       ===================================================== */

    displayFields();

    populateSampleFields();

    displaySoilSamples();
    initGisMap();
    updateReportSummary();
    initAnalyticsCharts();
    initThreeJsViewer();
    initArModule();
    window.addEventListener("pagehide", function () {
        if (dataSyncRetryTimer) clearTimeout(dataSyncRetryTimer);
        if (arStream) arStream.getTracks().forEach(track => track.stop());
        if (currentARPhotoURL) URL.revokeObjectURL(currentARPhotoURL);
    }, { once: true });
    loadDataFromDatabase();


    console.log("Agricultural Field Management: Ready");

    console.log("Soil Data Collection: Ready");

    console.log("AgriTwin AR initialized successfully.");

});
