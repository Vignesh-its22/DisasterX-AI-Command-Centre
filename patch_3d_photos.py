"""
AgriTwin AR — 3D Real Photo Texture Patch
Replaces flat-color soil strata with real agricultural field photographs as textures.
Run: .\deep-learning\venv\Scripts\python.exe patch_3d_photos.py  (from AgriTwin-AR dir)
"""
import re, os

BASE = r"C:\Users\Vignesh\AgriTwin-AR\frontend"
JS_PATH  = os.path.join(BASE, "js", "script.js")
CSS_PATH = os.path.join(BASE, "css", "style.css")

# ─────────────────────────────────────────────────────────────────────────────
# REAL PHOTO URLS (Unsplash CDN — free, no login, CORS-safe)
# ─────────────────────────────────────────────────────────────────────────────
# Grass / crop field top surface
GRASS_URL   = "https://images.unsplash.com/photo-1500382017468-9049fed747ef?w=512&h=512&fit=crop&q=80"
# Dark rich topsoil
TOPSOIL_URL = "https://images.unsplash.com/photo-1416879595882-3373a0480b5b?w=512&h=256&fit=crop&q=80"
# Reddish root-zone clay soil
ROOTZONE_URL = "https://images.unsplash.com/photo-1587334274328-64186a80aeee?w=512&h=256&fit=crop&q=80"
# Lighter subsoil / sandy
SUBSOIL_URL  = "https://images.unsplash.com/photo-1569466896818-335b1bedfcce?w=512&h=256&fit=crop&q=80"
# Wide panoramic paddy/wheat field for scene background
BG_URL = "https://images.unsplash.com/photo-1464226184884-fa280b87c399?w=1400&h=600&fit=crop&q=80"

# ─────────────────────────────────────────────────────────────────────────────
# 1. JS PATCH — Replace buildSoilStrata with photo-texture version
# ─────────────────────────────────────────────────────────────────────────────
# We replace the entire buildSoilStrata function with one that uses TextureLoader
# AND we patch the threeContainer CSS background to show a real field photo.

OLD_BUILD = "function buildSoilStrata() {"

# Full replacement for buildSoilStrata
NEW_BUILD_FUNC = """    function buildSoilStrata() {
        const blockSize = 8;
        const loader = new THREE.TextureLoader();
        loader.crossOrigin = "anonymous";

        // Helper: load texture with fallback color
        function loadTex(url, fallbackHex, onLoad) {
            const tex = loader.load(
                url,
                function(t) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(2,2); if(onLoad) onLoad(t); },
                undefined,
                function() { /* fallback: keep solid color */ }
            );
            return tex;
        }

        // --- GRASS / CROP SURFACE TOP ---
        const grassTex = loadTex("GRASS_URL_PLACEHOLDER", null);
        const grassTopMat  = new THREE.MeshLambertMaterial({ map: grassTex });
        const grassSideMat = new THREE.MeshLambertMaterial({ color: 0x33691e });
        // BoxGeometry has 6 faces: +x,-x,+y,-y,+z,-z  => [right, left, top, bottom, front, back]
        const grassMats = [grassSideMat, grassSideMat, grassTopMat, grassSideMat, grassSideMat, grassSideMat];
        const grassGeo = new THREE.BoxGeometry(blockSize, 0.4, blockSize);
        grassMesh = new THREE.Mesh(grassGeo, grassMats);
        grassMesh.position.y = 1.6;
        grassMesh.name = "grass";
        grassMesh.castShadow = true;
        soilBlockGroup.add(grassMesh);

        // Realistic crop stems (green cylinders with leafy tips)
        const stemColors = [0x558b2f, 0x689f38, 0x7cb342, 0x33691e];
        for (let i = -3; i <= 3; i += 1.0) {
            for (let j = -3; j <= 3; j += 1.0) {
                const h  = 0.4 + Math.random() * 0.5;
                const sc = stemColors[Math.floor(Math.random() * stemColors.length)];
                const stemGeo = new THREE.CylinderGeometry(0.025, 0.045, h, 5);
                const stem    = new THREE.Mesh(stemGeo, new THREE.MeshLambertMaterial({ color: sc }));
                stem.position.set(
                    i + (Math.random() * 0.5 - 0.25),
                    1.85 + h * 0.5,
                    j + (Math.random() * 0.5 - 0.25)
                );
                stem.rotation.z = (Math.random() - 0.5) * 0.3;
                soilBlockGroup.add(stem);

                // Leaf blade
                const leafGeo = new THREE.PlaneGeometry(0.12, 0.35);
                const leaf    = new THREE.Mesh(leafGeo, new THREE.MeshLambertMaterial({ color: 0x81c784, side: THREE.DoubleSide }));
                leaf.position.set(stem.position.x + 0.08, stem.position.y + h * 0.3, stem.position.z);
                leaf.rotation.set(0.3, Math.random() * Math.PI, 0.4);
                soilBlockGroup.add(leaf);
            }
        }

        // --- TOPSOIL (0-15cm): dark rich soil photo ---
        const topTex  = loadTex("TOPSOIL_URL_PLACEHOLDER", null);
        const topMat  = new THREE.MeshLambertMaterial({ map: topTex });
        const topSide = new THREE.MeshLambertMaterial({ color: 0x3e2723 });
        const topMats = [topSide, topSide, topMat, topMat, topSide, topSide];
        const topGeo  = new THREE.BoxGeometry(blockSize, 1.0, blockSize);
        topsoilMesh   = new THREE.Mesh(topGeo, topMats);
        topsoilMesh.position.y = 1.0;
        topsoilMesh.name = "topsoil";
        topsoilMesh.castShadow = true;
        soilBlockGroup.add(topsoilMesh);

        // Thin white label stripe for topsoil
        const topLabel = makeLabelStrip(blockSize, "TOPSOIL  0–15 cm", 0xd7ccc8);
        topLabel.position.set(blockSize/2 + 0.01, 1.0, 0);
        topLabel.rotation.y = Math.PI / 2;
        soilBlockGroup.add(topLabel);

        // --- ROOT ZONE (15-30cm): clay/redish soil photo ---
        const rootTex  = loadTex("ROOTZONE_URL_PLACEHOLDER", null);
        const rootMat  = new THREE.MeshLambertMaterial({ map: rootTex });
        const rootSide = new THREE.MeshLambertMaterial({ color: 0x5d4037 });
        const rootMats = [rootSide, rootSide, rootMat, rootMat, rootSide, rootSide];
        const rootGeo  = new THREE.BoxGeometry(blockSize, 1.2, blockSize);
        rootzoneMesh   = new THREE.Mesh(rootGeo, rootMats);
        rootzoneMesh.position.y = -0.1;
        rootzoneMesh.name = "rootzone";
        soilBlockGroup.add(rootzoneMesh);

        const rootLabel = makeLabelStrip(blockSize, "ROOT ZONE  15–30 cm", 0xbcaaa4);
        rootLabel.position.set(blockSize/2 + 0.01, -0.1, 0);
        rootLabel.rotation.y = Math.PI / 2;
        soilBlockGroup.add(rootLabel);

        // --- SUBSOIL (30-60cm): sandy/lighter soil photo ---
        const subTex  = loadTex("SUBSOIL_URL_PLACEHOLDER", null);
        const subMat  = new THREE.MeshLambertMaterial({ map: subTex });
        const subSide = new THREE.MeshLambertMaterial({ color: 0x795548 });
        const subMats = [subSide, subSide, subMat, subMat, subSide, subSide];
        const subGeo  = new THREE.BoxGeometry(blockSize, 1.5, blockSize);
        subsoilMesh   = new THREE.Mesh(subGeo, subMats);
        subsoilMesh.position.y = -1.45;
        subsoilMesh.name = "subsoil";
        soilBlockGroup.add(subsoilMesh);

        const subLabel = makeLabelStrip(blockSize, "SUBSOIL  30–60 cm", 0xa1887f);
        subLabel.position.set(blockSize/2 + 0.01, -1.45, 0);
        subLabel.rotation.y = Math.PI / 2;
        soilBlockGroup.add(subLabel);

        // --- BEDROCK BASE ---
        const bedGeo  = new THREE.BoxGeometry(blockSize, 0.4, blockSize);
        const bedMat  = new THREE.MeshLambertMaterial({ color: 0x37474f });
        const bedMesh = new THREE.Mesh(bedGeo, bedMat);
        bedMesh.position.y = -2.4;
        bedMesh.name = "bedrock";
        soilBlockGroup.add(bedMesh);

        // --- EDGE BORDER LINES on soil block ---
        const edgesGeo = new THREE.EdgesGeometry(new THREE.BoxGeometry(blockSize, 4.1, blockSize));
        const edgesMat = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.15 });
        const edges    = new THREE.LineSegments(edgesGeo, edgesMat);
        edges.position.y = -0.5;
        soilBlockGroup.add(edges);
    }

    function makeLabelStrip(size, text, color) {
        // A thin plane on the side face with a colour strip
        const geo = new THREE.PlaneGeometry(0.3, 0.6);
        const mat = new THREE.MeshBasicMaterial({
            color: color,
            transparent: true,
            opacity: 0.6,
            side: THREE.DoubleSide
        });
        return new THREE.Mesh(geo, mat);
    }

"""

NEW_BUILD_FUNC = NEW_BUILD_FUNC.replace("GRASS_URL_PLACEHOLDER",    GRASS_URL)
NEW_BUILD_FUNC = NEW_BUILD_FUNC.replace("TOPSOIL_URL_PLACEHOLDER",  TOPSOIL_URL)
NEW_BUILD_FUNC = NEW_BUILD_FUNC.replace("ROOTZONE_URL_PLACEHOLDER", ROOTZONE_URL)
NEW_BUILD_FUNC = NEW_BUILD_FUNC.replace("SUBSOIL_URL_PLACEHOLDER",  SUBSOIL_URL)

# ─────────────────────────────────────────────────────────────────────────────
# 2. CSS PATCH — threeContainer gets a real field photo background
# ─────────────────────────────────────────────────────────────────────────────
NEW_THREE_CSS = f"""
/* =============================================
   3D VIEWER — Real Field Photo Background
   ============================================= */
#threeContainer {{
    background-image: url('{BG_URL}') !important;
    background-size: cover !important;
    background-position: center !important;
    background-repeat: no-repeat !important;
}}
"""

# ─────────────────────────────────────────────────────────────────────────────
# 3. SCENE BACKGROUND — make sky visible through transparent canvas
# We also replace: threeScene.background color with a sky gradient via fog
# ─────────────────────────────────────────────────────────────────────────────
OLD_SCENE_BG  = "threeScene = new THREE.Scene();"
NEW_SCENE_BG  = """threeScene = new THREE.Scene();
        threeScene.background = null;  // transparent — show real photo behind
        threeScene.fog = new THREE.FogExp2(0x87ceeb, 0.018);"""

# Also upgrade lighting for more realistic look with sunlight
OLD_LIGHTING = """        const ambientLight = new THREE.AmbientLight(0xffffff, 0.7);
        threeScene.add(ambientLight);

        const dirLight = new THREE.DirectionalLight(0xfff7e6, 0.9);
        dirLight.position.set(20, 30, 15);
        dirLight.castShadow = true;
        threeScene.add(dirLight);

        const fillLight = new THREE.DirectionalLight(0x81c784, 0.3);
        fillLight.position.set(-15, 10, -15);
        threeScene.add(fillLight);"""

NEW_LIGHTING = """        // Bright sunlight from upper-right (golden hour feel)
        const ambientLight = new THREE.AmbientLight(0xfff8e1, 0.5);
        threeScene.add(ambientLight);

        const sunLight = new THREE.DirectionalLight(0xffe0b2, 1.4);
        sunLight.position.set(25, 40, 20);
        sunLight.castShadow = true;
        sunLight.shadow.camera.near = 0.5;
        sunLight.shadow.camera.far  = 100;
        sunLight.shadow.mapSize.set(1024, 1024);
        threeScene.add(sunLight);

        const skyLight = new THREE.DirectionalLight(0xb3e5fc, 0.5);
        skyLight.position.set(-20, 15, -20);
        threeScene.add(skyLight);

        const groundBounce = new THREE.HemisphereLight(0x81c784, 0x5d4037, 0.4);
        threeScene.add(groundBounce);"""

# ─────────────────────────────────────────────────────────────────────────────
# PATCH EXECUTION
# ─────────────────────────────────────────────────────────────────────────────
def patch_js(path):
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    changed = False

    # 1. Scene background
    if OLD_SCENE_BG in content:
        content = content.replace(OLD_SCENE_BG, NEW_SCENE_BG, 1)
        print("  [OK] Scene background set to transparent.")
        changed = True
    else:
        print("  [~] Scene background line not found (may already be patched).")

    # 2. Lighting upgrade
    if OLD_LIGHTING in content:
        content = content.replace(OLD_LIGHTING, NEW_LIGHTING, 1)
        print("  [OK] Lighting upgraded to realistic sunlight.")
        changed = True
    else:
        print("  [~] Lighting block not found (may already be patched).")

    # 3. Replace buildSoilStrata function
    # Find start of function
    fn_start = content.find("    function buildSoilStrata() {")
    if fn_start == -1:
        fn_start = content.find("function buildSoilStrata() {")
    if fn_start == -1:
        print("  [!] buildSoilStrata not found in JS!")
        return False

    # Find end by counting braces
    depth = 0
    pos = fn_start
    fn_end = -1
    for i in range(fn_start, len(content)):
        if content[i] == '{':
            depth += 1
        elif content[i] == '}':
            depth -= 1
            if depth == 0:
                fn_end = i + 1
                break

    if fn_end == -1:
        print("  [!] Could not find end of buildSoilStrata.")
        return False

    old_fn = content[fn_start:fn_end]
    content = content[:fn_start] + NEW_BUILD_FUNC.strip() + content[fn_end:]
    print("  [OK] buildSoilStrata replaced with photo-texture version.")
    changed = True

    if changed:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
    return True


def patch_css(path):
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    if "3D VIEWER — Real Field Photo Background" in content:
        # Already patched — update the URL
        si = content.find("/* =============================================\n   3D VIEWER")
        ei = content.find("*/", si) + 2
        block_end = content.find("\n\n", ei)
        content = content[:si] + NEW_THREE_CSS.strip() + content[block_end:]
        print("  [OK] CSS 3D background URL updated.")
    else:
        content = content.rstrip() + "\n\n" + NEW_THREE_CSS
        print("  [OK] CSS 3D background appended.")

    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return True


if __name__ == "__main__":
    print("=== AgriTwin AR — 3D Real Photo Texture Patcher ===\n")
    print(f"[1] Patching script.js ...")
    patch_js(JS_PATH)
    print(f"\n[2] Patching style.css ...")
    patch_css(CSS_PATH)
    print("\n=== Done! Refresh http://127.0.0.1:8000 (Ctrl+Shift+R for hard refresh) ===")
    print("Note: Textures load from internet — make sure Wi-Fi is connected.")
