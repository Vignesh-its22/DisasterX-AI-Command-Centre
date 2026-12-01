"""
AgriTwin AR — Realistic AR Field Scene Patch
Replaces the basic AR viewport with a full immersive agricultural field environment.
Run from anywhere: python patch_ar_realistic.py
"""
import re, sys, os

BASE = r"C:\Users\Vignesh\AgriTwin-AR\frontend"
HTML_PATH = os.path.join(BASE, "index.html")
CSS_PATH  = os.path.join(BASE, "css", "style.css")
JS_PATH   = os.path.join(BASE, "js", "script.js")

# ───────────────────────── 1. HTML ──────────────────────────────────────────
NEW_AR_HTML = '''<!-- AR VISUALIZATION -->
        <section class="section-heading" id="ar">
            <h2>Augmented Reality (AR) Soil Monitoring</h2>
            <p>Live holographic telemetry overlaid on a real-world agricultural field environment.</p>
        </section>

        <section class="panel ar-panel">
            <div class="panel-heading">
                <h2>Augmented Reality Field Viewfinder</h2>
                <span>WebAR Real-World Holographic Overlay</span>
            </div>

            <div class="ar-toolbar">
                <button type="button" class="primary-button" id="btnToggleARCamera">&#128247; Start AR Camera View</button>
                <button type="button" class="action-btn" id="btnARScreenshot" style="display:none;">&#128248; Capture AR Scan</button>
                <button type="button" class="action-btn" id="btnSimulateAR">&#10024; Demo AR Simulation</button>
            </div>

            <p id="arStatusMsg" class="field-message" style="margin-top:10px;">
                Click "Start AR Camera View" to access your camera and visualize real-time field data overlays.
            </p>

            <!-- AR Viewport Container -->
            <div id="arViewport" class="ar-viewport" style="display:none; position:relative; overflow:hidden; border-radius:16px; margin-top:15px;">

                <!-- Live Camera Video Feed -->
                <video id="arVideo" autoplay playsinline muted style="width:100%;height:100%;object-fit:cover;position:absolute;inset:0;z-index:1;"></video>

                <!-- Canvas-rendered agricultural field scene (simulation mode) -->
                <canvas id="arFieldCanvas" style="display:none;position:absolute;inset:0;width:100%;height:100%;z-index:1;"></canvas>

                <!-- Scan-line sweep overlay -->
                <div class="ar-scanline" id="arScanline"></div>

                <!-- Grid perspective overlay -->
                <div class="ar-grid-overlay"></div>

                <!-- Vignette / depth frame -->
                <div class="ar-vignette"></div>

                <!-- TOP BAR HUD -->
                <div class="ar-topbar">
                    <div class="ar-topbar-left">
                        <span class="ar-live-dot"></span>
                        <span class="ar-label-sm">AR ACTIVE</span>
                        <span class="ar-label-sm" id="arTimeDisplay">12:00:00</span>
                    </div>
                    <div class="ar-topbar-center">
                        <span class="ar-label-lg">&#127807; AgriTwin Field Scanner</span>
                    </div>
                    <div class="ar-topbar-right">
                        <span class="ar-label-sm" id="arWeatherDisplay">&#9728; 28&#176;C &bull; Clear</span>
                        <span class="ar-label-sm">&#127959; FIELD SCAN</span>
                    </div>
                </div>

                <!-- COMPASS HUD (top-right) -->
                <div class="ar-compass" id="arCompass">
                    <div class="ar-compass-ring">
                        <span class="ar-compass-n">N</span>
                        <span class="ar-compass-needle" id="arNeedle">&#9650;</span>
                    </div>
                    <span class="ar-label-sm" id="arHeading">HDG: 024&#176;</span>
                </div>

                <!-- SOIL DEPTH CROSS SECTION (left panel) -->
                <div class="ar-depth-panel" id="arDepthPanel">
                    <div class="ar-depth-title">SOIL PROFILE</div>
                    <div class="ar-depth-layer" style="background:rgba(101,167,80,0.4);">
                        <span>0-15 cm</span><span>Topsoil</span>
                        <div class="ar-depth-bar"><div class="ar-depth-fill" style="width:85%;background:#65a750;"></div></div>
                    </div>
                    <div class="ar-depth-layer" style="background:rgba(180,130,70,0.4);">
                        <span>15-30 cm</span><span>Root Zone</span>
                        <div class="ar-depth-bar"><div class="ar-depth-fill" style="width:72%;background:#b48246;"></div></div>
                    </div>
                    <div class="ar-depth-layer" style="background:rgba(120,90,60,0.4);">
                        <span>30-60 cm</span><span>Subsoil</span>
                        <div class="ar-depth-bar"><div class="ar-depth-fill" style="width:55%;background:#785a3c;"></div></div>
                    </div>
                    <div class="ar-depth-layer" style="background:rgba(70,50,40,0.4);">
                        <span>60+ cm</span><span>Bedrock</span>
                        <div class="ar-depth-bar"><div class="ar-depth-fill" style="width:30%;background:#46322a;"></div></div>
                    </div>
                </div>

                <!-- PROBE POINT PINS on the field (ground-anchored) -->
                <div class="ar-probe-wrap">
                    <div class="ar-probe" style="left:28%;top:62%;" data-label="Sample A">
                        <div class="ar-probe-ring"></div>
                        <div class="ar-probe-dot"></div>
                        <div class="ar-probe-line"></div>
                        <div class="ar-probe-tag">pH 6.8 &bull; N:180</div>
                    </div>
                    <div class="ar-probe" style="left:52%;top:70%;" data-label="Sample B">
                        <div class="ar-probe-ring"></div>
                        <div class="ar-probe-dot"></div>
                        <div class="ar-probe-line"></div>
                        <div class="ar-probe-tag">pH 7.1 &bull; N:142</div>
                    </div>
                    <div class="ar-probe" style="left:72%;top:65%;" data-label="Sample C">
                        <div class="ar-probe-ring"></div>
                        <div class="ar-probe-dot"></div>
                        <div class="ar-probe-line"></div>
                        <div class="ar-probe-tag">pH 6.5 &bull; N:210</div>
                    </div>
                </div>

                <!-- MAIN FLOATING TELEMETRY CARD -->
                <div class="ar-floating-card" id="arFloatingCard">
                    <div class="ar-card-header">
                        <span class="ar-pulse"></span>
                        <h4 id="arCardField">Field: North Plot A</h4>
                        <span class="ar-badge" id="arCardFertility">High Fertility</span>
                    </div>
                    <div class="ar-card-grid">
                        <div class="ar-stat"><small>Soil pH</small><strong id="arPH">6.8</strong></div>
                        <div class="ar-stat"><small>Nitrogen (N)</small><strong id="arN">180 mg/kg</strong></div>
                        <div class="ar-stat"><small>Phosphorus (P)</small><strong id="arP">24 mg/kg</strong></div>
                        <div class="ar-stat"><small>Potassium (K)</small><strong id="arK">210 mg/kg</strong></div>
                        <div class="ar-stat"><small>Moisture</small><strong id="arMoisture">34%</strong></div>
                        <div class="ar-stat"><small>Organic Carbon</small><strong id="arOC">0.78%</strong></div>
                    </div>
                    <div class="ar-card-footer">
                        <span id="arRecShort">Ideal for Paddy &amp; Wheat &bull; Soil pH Balanced</span>
                    </div>
                </div>

                <!-- SECONDARY MINI CARD (top-left field info) -->
                <div class="ar-mini-card" id="arMiniCard">
                    <div class="ar-mini-row"><span class="ar-mini-label">SFI Score</span><span class="ar-mini-val" id="arSFI">84 / 100</span></div>
                    <div class="ar-mini-row"><span class="ar-mini-label">Grade</span><span class="ar-mini-val" style="color:#65a750;">&#9679; A+</span></div>
                    <div class="ar-mini-row"><span class="ar-mini-label">EC</span><span class="ar-mini-val">0.42 dS/m</span></div>
                    <div class="ar-mini-row"><span class="ar-mini-label">Altitude</span><span class="ar-mini-val">48 m ASL</span></div>
                </div>

                <!-- SCAN PROGRESS BAR -->
                <div class="ar-scan-progress" id="arScanProgress">
                    <span class="ar-label-sm">SCANNING FIELD</span>
                    <div class="ar-progress-track"><div class="ar-progress-fill" id="arProgressFill"></div></div>
                    <span class="ar-label-sm" id="arProgressPct">0%</span>
                </div>

                <!-- GPS OVERLAY (bottom) -->
                <div class="ar-gps-overlay">
                    <span id="arGpsCoords">GPS: 11.4001&deg; N, 79.6901&deg; E &bull; Accuracy: &plusmn;2.4m</span>
                </div>

            </div>
        </section>

'''

# ───────────────────────── 2. CSS ───────────────────────────────────────────
NEW_AR_CSS = '''
/* ============================================================
   AR REALISTIC FIELD SCENE — Full Immersive Upgrade
   ============================================================ */

.ar-viewport {
    height: 540px;
    width: 100%;
    background: #000;
    border-radius: 16px;
    border: 2px solid rgba(101,167,80,0.4);
    box-shadow: 0 0 40px rgba(101,167,80,0.25), inset 0 0 60px rgba(0,0,0,0.5);
    font-family: 'Courier New', monospace;
}

/* ---- Scan-line sweep ---- */
.ar-scanline {
    position: absolute;
    top: -4px;
    left: 0;
    width: 100%;
    height: 4px;
    background: linear-gradient(90deg, transparent, rgba(101,220,80,0.9), transparent);
    box-shadow: 0 0 18px 4px rgba(101,220,80,0.5);
    z-index: 10;
    animation: arSweep 3s linear infinite;
    pointer-events: none;
}
@keyframes arSweep {
    0%   { top: 0;    opacity: 1; }
    85%  { opacity: 1; }
    100% { top: 100%; opacity: 0.2; }
}

/* ---- Perspective grid overlay ---- */
.ar-grid-overlay {
    position: absolute;
    inset: 0;
    z-index: 2;
    pointer-events: none;
    background-image:
        linear-gradient(rgba(101,220,80,0.08) 1px, transparent 1px),
        linear-gradient(90deg, rgba(101,220,80,0.08) 1px, transparent 1px);
    background-size: 48px 48px;
    background-position: center center;
    transform: perspective(600px) rotateX(20deg);
    transform-origin: bottom center;
}

/* ---- Vignette frame ---- */
.ar-vignette {
    position: absolute;
    inset: 0;
    z-index: 3;
    pointer-events: none;
    background: radial-gradient(ellipse at center,
        transparent 50%,
        rgba(0,0,0,0.65) 100%);
}

/* ---- Top HUD bar ---- */
.ar-topbar {
    position: absolute;
    top: 0; left: 0; right: 0;
    z-index: 20;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 18px;
    background: linear-gradient(180deg, rgba(0,20,8,0.85) 0%, transparent 100%);
    border-bottom: 1px solid rgba(101,220,80,0.2);
}
.ar-topbar-left, .ar-topbar-right { display: flex; align-items: center; gap: 12px; }
.ar-topbar-center { font-weight: 700; color: #9fffa0; font-size: 0.85rem; letter-spacing: 2px; text-transform: uppercase; }
.ar-label-sm { font-size: 0.72rem; color: rgba(160,255,160,0.8); letter-spacing: 1px; text-transform: uppercase; }
.ar-label-lg { font-size: 0.85rem; color: #9fffa0; letter-spacing: 2px; }

/* Live dot pulse */
.ar-live-dot {
    display: inline-block;
    width: 8px; height: 8px;
    border-radius: 50%;
    background: #4dff6e;
    box-shadow: 0 0 10px #4dff6e;
    animation: livePulse 1.4s ease-in-out infinite;
}
@keyframes livePulse {
    0%, 100% { opacity: 1; transform: scale(1); }
    50% { opacity: 0.4; transform: scale(0.7); }
}

/* ---- Compass ---- */
.ar-compass {
    position: absolute;
    top: 54px; right: 18px;
    z-index: 20;
    display: flex; flex-direction: column; align-items: center; gap: 4px;
    animation: arFadeIn 1s ease 0.5s both;
}
.ar-compass-ring {
    width: 52px; height: 52px;
    border-radius: 50%;
    border: 2px solid rgba(101,220,80,0.5);
    background: rgba(0,20,8,0.7);
    display: flex; align-items: center; justify-content: center;
    position: relative;
    box-shadow: 0 0 14px rgba(101,220,80,0.3);
}
.ar-compass-n {
    position: absolute; top: 4px;
    font-size: 0.65rem; font-weight: 700;
    color: #ff6565; letter-spacing: 1px;
}
.ar-compass-needle {
    font-size: 1.1rem; color: #ff6565;
    animation: compassSpin 8s linear infinite;
    display: inline-block;
}
@keyframes compassSpin {
    0%   { transform: rotate(0deg); }
    100% { transform: rotate(360deg); }
}

/* ---- Soil Depth Panel ---- */
.ar-depth-panel {
    position: absolute;
    left: 14px; top: 54px;
    z-index: 20;
    width: 150px;
    background: rgba(0,15,6,0.82);
    border: 1px solid rgba(101,220,80,0.3);
    border-radius: 10px;
    padding: 10px;
    backdrop-filter: blur(6px);
    animation: arFadeIn 0.8s ease 0.3s both;
}
.ar-depth-title {
    font-size: 0.65rem; letter-spacing: 2px;
    color: rgba(160,255,160,0.75);
    margin-bottom: 8px; text-align: center;
    text-transform: uppercase;
}
.ar-depth-layer {
    border-radius: 5px;
    padding: 5px 7px;
    margin-bottom: 5px;
    display: flex; flex-direction: column; gap: 3px;
}
.ar-depth-layer span:first-child { font-size: 0.6rem; color: rgba(200,255,200,0.6); }
.ar-depth-layer span:last-of-type { font-size: 0.7rem; color: #c8ffc8; font-weight: 600; }
.ar-depth-bar { background: rgba(255,255,255,0.1); border-radius: 3px; height: 4px; overflow: hidden; margin-top: 2px; }
.ar-depth-fill { height: 100%; border-radius: 3px; transition: width 1s ease; }

/* ---- Probe ground pins ---- */
.ar-probe-wrap { position: absolute; inset: 0; z-index: 15; pointer-events: none; }
.ar-probe {
    position: absolute;
    transform: translate(-50%, -50%);
    display: flex; flex-direction: column; align-items: center;
}
.ar-probe-ring {
    width: 36px; height: 36px;
    border-radius: 50%;
    border: 2px solid rgba(101,220,80,0.7);
    animation: probeRing 2s ease-out infinite;
    position: absolute; top: -18px; left: -18px;
}
@keyframes probeRing {
    0%   { transform: scale(1);   opacity: 0.9; }
    100% { transform: scale(2.8); opacity: 0; }
}
.ar-probe-dot {
    width: 10px; height: 10px;
    border-radius: 50%;
    background: #65da50;
    box-shadow: 0 0 10px #65da50;
    position: relative; z-index: 1;
}
.ar-probe-line {
    width: 2px; height: 40px;
    background: linear-gradient(180deg, rgba(101,220,80,0.8) 0%, transparent 100%);
    margin-top: 2px;
}
.ar-probe-tag {
    background: rgba(0,20,8,0.85);
    border: 1px solid rgba(101,220,80,0.4);
    border-radius: 5px;
    padding: 3px 7px;
    font-size: 0.62rem;
    color: #9fffa0;
    white-space: nowrap;
    letter-spacing: 0.5px;
    margin-top: 2px;
    animation: arFadeIn 1s ease both;
}
@keyframes arFadeIn {
    from { opacity: 0; transform: translateY(8px); }
    to   { opacity: 1; transform: translateY(0); }
}

/* ---- Main floating telemetry card ---- */
.ar-floating-card {
    position: absolute;
    bottom: 70px; right: 18px;
    z-index: 25;
    width: 240px;
    background: rgba(0,20,8,0.88);
    border: 1px solid rgba(101,220,80,0.5);
    border-radius: 12px;
    padding: 14px;
    backdrop-filter: blur(10px);
    box-shadow: 0 0 24px rgba(101,220,80,0.2), inset 0 0 20px rgba(101,220,80,0.05);
    animation: arFadeIn 1s ease 0.6s both;
}
.ar-card-header {
    display: flex; align-items: center; gap: 8px;
    margin-bottom: 10px; border-bottom: 1px solid rgba(101,220,80,0.2); padding-bottom: 8px;
}
.ar-card-header h4 { font-size: 0.8rem; color: #9fffa0; margin: 0; flex: 1; }
.ar-pulse {
    width: 10px; height: 10px; border-radius: 50%;
    background: #4dff6e; box-shadow: 0 0 8px #4dff6e;
    animation: livePulse 1.4s ease-in-out infinite; flex-shrink: 0;
}
.ar-badge {
    font-size: 0.6rem; padding: 2px 7px; border-radius: 20px;
    background: rgba(101,220,80,0.25); color: #9fffa0;
    border: 1px solid rgba(101,220,80,0.4); white-space: nowrap;
}
.ar-card-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 7px; }
.ar-stat {
    background: rgba(101,220,80,0.08);
    border: 1px solid rgba(101,220,80,0.15);
    border-radius: 7px; padding: 6px 8px;
    display: flex; flex-direction: column; gap: 2px;
}
.ar-stat small { font-size: 0.6rem; color: rgba(160,255,160,0.6); }
.ar-stat strong { font-size: 0.82rem; color: #c8ffc8; }
.ar-card-footer {
    margin-top: 10px; padding-top: 8px;
    border-top: 1px solid rgba(101,220,80,0.2);
    font-size: 0.65rem; color: rgba(160,255,160,0.7); text-align: center;
    letter-spacing: 0.5px;
}

/* ---- Mini card (top-left) ---- */
.ar-mini-card {
    position: absolute;
    top: 54px; left: 174px;
    z-index: 20;
    width: 130px;
    background: rgba(0,20,8,0.82);
    border: 1px solid rgba(101,220,80,0.3);
    border-radius: 10px;
    padding: 10px 10px;
    backdrop-filter: blur(6px);
    animation: arFadeIn 1s ease 0.4s both;
}
.ar-mini-row { display: flex; justify-content: space-between; align-items: center; margin-bottom: 5px; }
.ar-mini-label { font-size: 0.62rem; color: rgba(160,255,160,0.6); }
.ar-mini-val { font-size: 0.7rem; font-weight: 700; color: #9fffa0; }

/* ---- Scan progress ---- */
.ar-scan-progress {
    position: absolute;
    bottom: 48px; left: 50%;
    transform: translateX(-50%);
    z-index: 20;
    display: flex; align-items: center; gap: 10px;
    background: rgba(0,15,6,0.8);
    border: 1px solid rgba(101,220,80,0.3);
    border-radius: 20px;
    padding: 6px 16px;
}
.ar-progress-track {
    width: 120px; height: 4px;
    background: rgba(101,220,80,0.15);
    border-radius: 2px; overflow: hidden;
}
.ar-progress-fill {
    height: 100%; border-radius: 2px;
    background: linear-gradient(90deg, #4dff6e, #9fffa0);
    box-shadow: 0 0 8px #4dff6e;
    width: 0%;
    transition: width 0.4s ease;
}

/* ---- GPS overlay ---- */
.ar-gps-overlay {
    position: absolute;
    bottom: 14px; left: 50%;
    transform: translateX(-50%);
    z-index: 20;
    background: rgba(0,15,6,0.8);
    border: 1px solid rgba(101,220,80,0.25);
    border-radius: 20px;
    padding: 5px 16px;
    font-size: 0.65rem;
    color: rgba(160,255,160,0.75);
    letter-spacing: 0.5px;
    white-space: nowrap;
}

/* ---- Reticle (crosshair) ---- */
.ar-reticle {
    display: none;
}

'''

# ───────────────────────── 3. JS ────────────────────────────────────────────
# Replace simulateARFeed + add canvas field scene + GPS/scan animation
OLD_SIM = '''    function simulateARFeed() {
        arViewport.style.display = "block";
        arVideo.style.display = "none";
        arViewport.style.backgroundImage = "radial-gradient(circle at center, #1b3822 0%, #08140a 100%)";
        isARActive = true;
        btnToggleARCamera.textContent = "\\u23f9\\ufe0f Exit AR Simulation";
        btnToggleARCamera.classList.add("cancel-button");
        btnARScreenshot.style.display = "inline-block";
        arStatusMsg.textContent = "\\u2728 Field Simulation AR Active: Displaying holographic spatial telemetry card with simulated field sensors.";
    }'''

NEW_SIM = '''    function simulateARFeed() {
        arViewport.style.display = "block";
        arVideo.style.display = "none";
        isARActive = true;
        btnToggleARCamera.textContent = "\\u23f9\\ufe0f Exit AR Simulation";
        btnToggleARCamera.classList.add("cancel-button");
        btnARScreenshot.style.display = "inline-block";
        arStatusMsg.textContent = "\\u2728 AR Field Simulation Active: Immersive holographic overlay on virtual agricultural environment.";

        // === Draw realistic agricultural field on canvas ===
        const canvas = document.getElementById("arFieldCanvas");
        if (canvas) {
            canvas.style.display = "block";
            drawARField(canvas);
        }

        // === Start HUD animations ===
        startARHUD();
    }

    function drawARField(canvas) {
        const W = canvas.offsetWidth || 900;
        const H = canvas.offsetHeight || 540;
        canvas.width  = W;
        canvas.height = H;
        const ctx = canvas.getContext("2d");

        // Sky gradient (golden hour look)
        const sky = ctx.createLinearGradient(0, 0, 0, H * 0.45);
        sky.addColorStop(0,   "#1a3a5c");
        sky.addColorStop(0.4, "#2e6b8a");
        sky.addColorStop(1,   "#c97a3a");
        ctx.fillStyle = sky;
        ctx.fillRect(0, 0, W, H * 0.45);

        // Sun glow
        const sunX = W * 0.78, sunY = H * 0.18;
        const sun = ctx.createRadialGradient(sunX, sunY, 2, sunX, sunY, 90);
        sun.addColorStop(0,   "rgba(255,230,100,0.95)");
        sun.addColorStop(0.3, "rgba(255,180,60,0.4)");
        sun.addColorStop(1,   "rgba(255,180,60,0)");
        ctx.fillStyle = sun;
        ctx.beginPath(); ctx.arc(sunX, sunY, 90, 0, Math.PI*2); ctx.fill();
        ctx.fillStyle = "rgba(255,240,160,0.95)";
        ctx.beginPath(); ctx.arc(sunX, sunY, 18, 0, Math.PI*2); ctx.fill();

        // Clouds
        function cloud(cx, cy, r) {
            ctx.fillStyle = "rgba(255,255,255,0.18)";
            for (let i = 0; i < 5; i++) {
                ctx.beginPath();
                ctx.arc(cx + i*r*0.6 - r, cy + Math.sin(i)*r*0.3, r*(0.6+Math.random()*0.4), 0, Math.PI*2);
                ctx.fill();
            }
        }
        cloud(W*0.12, H*0.1, 22);
        cloud(W*0.35, H*0.08, 18);
        cloud(W*0.55, H*0.13, 16);

        // Horizon land
        const horizon = ctx.createLinearGradient(0, H*0.44, 0, H*0.56);
        horizon.addColorStop(0, "#7aab55");
        horizon.addColorStop(1, "#3d7a28");
        ctx.fillStyle = horizon;
        ctx.fillRect(0, H*0.44, W, H*0.12);

        // Far field rows (perspective, tiny)
        for (let r = 0; r < 10; r++) {
            const y = H*0.44 + r * (H*0.07/10);
            const alpha = 0.15 + r*0.04;
            ctx.strokeStyle = `rgba(30,80,20,${alpha})`;
            ctx.lineWidth = 1 + r*0.3;
            ctx.beginPath(); ctx.moveTo(0,y); ctx.lineTo(W,y); ctx.stroke();
        }

        // Foreground field — large crop rows in perspective
        const fieldGrad = ctx.createLinearGradient(0, H*0.56, 0, H);
        fieldGrad.addColorStop(0, "#3a7a28");
        fieldGrad.addColorStop(0.4, "#2d6020");
        fieldGrad.addColorStop(1, "#1a3d10");
        ctx.fillStyle = fieldGrad;
        ctx.fillRect(0, H*0.56, W, H*0.44);

        // Soil path in center
        const soilGrad = ctx.createLinearGradient(0, H*0.56, 0, H);
        soilGrad.addColorStop(0, "#7a5a30");
        soilGrad.addColorStop(1, "#4a3018");
        ctx.fillStyle = soilGrad;
        ctx.beginPath();
        ctx.moveTo(W*0.42, H*0.56);
        ctx.lineTo(W*0.58, H*0.56);
        ctx.lineTo(W*0.75, H);
        ctx.lineTo(W*0.25, H);
        ctx.fill();

        // Crop rows — green vertical ridges with perspective
        const rowCount = 18;
        for (let i = 0; i <= rowCount; i++) {
            const t = i / rowCount;
            const xTop = W * (0.05 + t * 0.9);
            const xBot = W * (-0.3 + t * 1.6);
            const rowGrad = ctx.createLinearGradient(0, H*0.56, 0, H);
            rowGrad.addColorStop(0, "rgba(60,130,40,0.7)");
            rowGrad.addColorStop(1, "rgba(30,80,20,0.9)");
            ctx.strokeStyle = rowGrad;
            ctx.lineWidth = 2 + t*4;
            ctx.beginPath();
            ctx.moveTo(xTop, H*0.56);
            ctx.lineTo(xBot, H);
            ctx.stroke();
        }

        // Rice / wheat plants along rows (small triangles)
        for (let r = 0; r < 25; r++) {
            const px = W * (0.05 + Math.random() * 0.9);
            const py = H * (0.6 + Math.random() * 0.38);
            const h  = 10 + Math.random() * 18;
            ctx.strokeStyle = `rgba(80,160,50,${0.5+Math.random()*0.4})`;
            ctx.lineWidth = 1.5;
            ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px - 5, py - h); ctx.stroke();
            ctx.beginPath(); ctx.moveTo(px, py); ctx.lineTo(px + 5, py - h); ctx.stroke();
            ctx.beginPath(); ctx.moveTo(px - 5, py-h); ctx.lineTo(px+5, py-h); ctx.stroke();
        }

        // Dust / light particles
        for (let p = 0; p < 30; p++) {
            const px = Math.random() * W;
            const py = H*0.5 + Math.random() * H*0.5;
            const r  = Math.random() * 2;
            ctx.fillStyle = `rgba(220,200,120,${Math.random()*0.25})`;
            ctx.beginPath(); ctx.arc(px, py, r, 0, Math.PI*2); ctx.fill();
        }

        // Light ray from sun
        ctx.save();
        ctx.globalAlpha = 0.07;
        const rayCount = 7;
        for (let i = 0; i < rayCount; i++) {
            ctx.fillStyle = "rgba(255,230,120,1)";
            const angle = -0.3 + i * 0.15;
            ctx.beginPath();
            ctx.moveTo(sunX, sunY);
            ctx.lineTo(sunX + Math.cos(angle) * W*1.5, sunY + Math.sin(angle) * H*2);
            ctx.lineTo(sunX + Math.cos(angle+0.06)*W*1.5, sunY + Math.sin(angle+0.06)*H*2);
            ctx.closePath();
            ctx.fill();
        }
        ctx.restore();
    }

    function startARHUD() {
        // Clock update
        function updateClock() {
            const el = document.getElementById("arTimeDisplay");
            if (el) {
                const n = new Date();
                el.textContent = n.toTimeString().split(" ")[0];
            }
        }
        updateClock();
        setInterval(updateClock, 1000);

        // GPS drift animation
        function driftGPS() {
            const el = document.getElementById("arGpsCoords");
            if (!el) return;
            const lat = (11.4001 + (Math.random()-0.5)*0.0005).toFixed(4);
            const lon = (79.6901 + (Math.random()-0.5)*0.0005).toFixed(4);
            const acc = (1.8 + Math.random()*1.2).toFixed(1);
            el.textContent = `GPS: ${lat}\\u00b0 N, ${lon}\\u00b0 E \\u2022 Accuracy: \\u00b1${acc}m`;
        }
        setInterval(driftGPS, 2500);

        // Compass heading drift
        function driftCompass() {
            const el = document.getElementById("arHeading");
            const needle = document.getElementById("arNeedle");
            if (!el) return;
            const hdg = Math.floor(20 + Math.random()*15);
            el.textContent = `HDG: ${hdg}\\u00b0`;
        }
        setInterval(driftCompass, 3000);

        // Scan progress animation
        let pct = 0;
        const fill = document.getElementById("arProgressFill");
        const pctEl = document.getElementById("arProgressPct");
        function scanProgress() {
            if (!fill || !isARActive) return;
            pct = (pct + 0.8) % 101;
            fill.style.width = pct + "%";
            if (pctEl) pctEl.textContent = Math.floor(pct) + "%";
        }
        setInterval(scanProgress, 80);

        // Weather cycle
        const weathers = [
            "\\u2600\\ufe0f 28\\u00b0C \\u2022 Clear",
            "\\u26c5 26\\u00b0C \\u2022 Partly Cloudy",
            "\\U0001F326 24\\u00b0C \\u2022 Light Wind",
            "\\u2600\\ufe0f 30\\u00b0C \\u2022 Hot & Dry"
        ];
        let wi = 0;
        setInterval(() => {
            const el = document.getElementById("arWeatherDisplay");
            if (el) { wi = (wi+1) % weathers.length; el.textContent = weathers[wi]; }
        }, 8000);
    }'''

# ─────────────────────── Patch Helper ───────────────────────────────────────
def patch_html(path, new_ar_html):
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    start_marker = "<!-- AR VISUALIZATION -->"
    end_marker   = "<!-- RECOMMENDATIONS"

    si = content.find(start_marker)
    ei = content.find(end_marker)
    if si == -1 or ei == -1:
        print(f"  [!] Markers not found in HTML (si={si}, ei={ei})")
        return False

    content = content[:si] + new_ar_html + content[ei:]
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print("  [OK] HTML AR section replaced.")
    return True


def patch_css(path, new_css):
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    # Remove any old .ar-viewport / .ar-floating-card / .ar-* blocks
    # We'll append our new CSS at the end (safest approach)
    # First remove old ar-viewport block if present
    old_markers = [
        ".ar-viewport {",
        ".ar-floating-card {",
        ".ar-reticle {",
        ".ar-gps-overlay {",
        ".ar-pulse {"
    ]
    # Simple approach: append at end, let cascade override
    if "AR REALISTIC FIELD SCENE" in content:
        # Already patched — replace
        si = content.find("/* ============================================================\n   AR REALISTIC FIELD SCENE")
        if si != -1:
            content = content[:si] + new_css
    else:
        content = content.rstrip() + "\n\n" + new_css

    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print("  [OK] CSS AR styles appended/updated.")
    return True


def patch_js(path, old_sim, new_sim):
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    # Try exact match first
    if old_sim in content:
        content = content.replace(old_sim, new_sim, 1)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print("  [OK] JS simulateARFeed replaced (exact match).")
        return True

    # Fallback: regex search for function body
    pattern = r'function simulateARFeed\(\)\s*\{[^}]*(?:\{[^}]*\}[^}]*)?\}'
    m = re.search(pattern, content, re.DOTALL)
    if m:
        content = content[:m.start()] + new_sim.strip() + content[m.end():]
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print("  [OK] JS simulateARFeed replaced (regex).")
        return True

    print("  [!] Could not find simulateARFeed in JS. Appending stub.")
    # Append the new functions before last closing brace
    idx = content.rfind("});")
    if idx != -1:
        content = content[:idx] + "\n\n" + new_sim + "\n\n" + content[idx:]
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print("  [OK] JS AR functions appended.")
    return True


if __name__ == "__main__":
    print("=== AgriTwin AR Realistic Field Scene Patcher ===\n")

    print("[1] Patching index.html ...")
    patch_html(HTML_PATH, NEW_AR_HTML)

    print("[2] Patching style.css ...")
    patch_css(CSS_PATH, NEW_AR_CSS)

    print("[3] Patching script.js ...")
    patch_js(JS_PATH, OLD_SIM, NEW_SIM)

    print("\n=== Done! Restart the FastAPI server and open http://127.0.0.1:8000 ===")
