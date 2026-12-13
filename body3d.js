// 3D body: the Quaternius "Mannequin" (CC0, models/mannequin.glb) with its idle animation.
// A click is mapped to a body part through the skeleton: the nearest bone segment to the
// clicked point, plus where along the trunk / near which joint the click landed.
// Drag to turn, wheel to zoom. Calls onPick(label) / onHover(label|null).
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const SKIN = new THREE.Color("#e3d6c8");
const JOINT = new THREE.Color("#cdbfb1");

export function mountBody(container, onPick, onHover) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50);
  const target = new THREE.Vector3(0, 0.95, 0);
  let dist = 3.9, yaw = 0, pitch = 0.05;

  scene.add(new THREE.HemisphereLight(0xffffff, 0x8d8a86, 2.0));
  const key = new THREE.DirectionalLight(0xffffff, 1.8);
  key.position.set(1.4, 3, 2.6);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0xffffff, 0.7);
  rim.position.set(-2, 1.6, -2.2);
  scene.add(rim);

  const body = new THREE.Group();
  scene.add(body);
  let meshes = [], skeleton = null, mixer = null, height = 1.83;

  const marker = new THREE.Mesh(new THREE.SphereGeometry(0.02, 20, 14),
    new THREE.MeshStandardMaterial({ color: "#c2410c", emissive: "#7c2d12", depthTest: false }));
  marker.renderOrder = 2;
  marker.visible = false;

  const loader = new GLTFLoader();
  let current = null;
  function load() {
    return loader.loadAsync("/models/mannequin.glb").then(gltf => {
      if (current) body.remove(current);
      marker.removeFromParent(); marker.visible = false;
      meshes = []; mixer = null;
      const root = gltf.scene;
      root.traverse(o => {
        if (!o.isSkinnedMesh) return;
        meshes.push(o);
        skeleton = o.skeleton;
        const mats = Array.isArray(o.material) ? o.material : [o.material];
        for (const m of mats) {
          m.color.copy(m.name === "M_Joints" ? JOINT : SKIN);
          m.roughness = 0.75; m.metalness = 0;
        }
      });
      body.add(root);
      current = root;
      const idle = gltf.animations.find(a => a.name === "Idle_Loop");
      if (idle) { mixer = new THREE.AnimationMixer(root); mixer.clipAction(idle).play(); }
      root.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(root);
      height = box.max.y - box.min.y;
      target.y = box.min.y + height * 0.52;
      placeCamera();
    });
  }
  const ready = load();

  // ---- click -> label ----
  // Trunk zones measured on the skeleton itself: fractions of the pelvis→neck span.
  const ZONES = { chestFrom: 0.62, bellySplit: 0.30, pelvisTo: 0.05 };
  function trunkY(f) {
    const pb = skeleton.getBoneByName("pelvis"), nb = skeleton.getBoneByName("neck_01");
    const P = body.worldToLocal(pb.getWorldPosition(new THREE.Vector3())).y;
    const N = body.worldToLocal(nb.getWorldPosition(new THREE.Vector3())).y;
    return P + f * (N - P);
  }
  const tmp = new THREE.Vector3();
  // Which bone is the click on? Nearest bone segment to the clicked point (pure geometry, so it
  // does not depend on skin weights).
  const SEGMENTS = [
    ["pelvis", "spine_01"], ["spine_01", "spine_02"], ["spine_02", "spine_03"], ["spine_03", "neck_01"],
    ["neck_01", "head"], ["head", null],
    ...["l", "r"].flatMap(s => [
      [`clavicle_${s}`, `upperarm_${s}`], [`upperarm_${s}`, `lowerarm_${s}`], [`lowerarm_${s}`, `hand_${s}`],
      [`hand_${s}`, `middle_01_${s}`], [`thigh_${s}`, `calf_${s}`], [`calf_${s}`, `foot_${s}`], [`foot_${s}`, `ball_${s}`],
    ]),
  ];
  function boneByName(n) {
    return skeleton.bones.find(b => b.name.toLowerCase() === n.toLowerCase()) || null;
  }
  let lastClosest = null;   // closest point on the chosen bone (world space)
  function nearestBone(hit) {
    const p = hit.point, seg = new THREE.Line3(), q = new THREE.Vector3();
    let best = null, bd = Infinity;
    lastClosest = null;
    for (const [a, b] of SEGMENTS) {
      const A = boneByName(a);
      if (!A) continue;
      const pa = A.getWorldPosition(new THREE.Vector3());
      const B = b ? boneByName(b) : null;
      const pb = B ? B.getWorldPosition(new THREE.Vector3()) : pa.clone().add(new THREE.Vector3(0, 0.18 * height / 1.7, 0));
      seg.set(pa, pb);
      seg.closestPointToPoint(p, true, q);
      // trunk is thick: measure it a little shorter so arm/leg clicks near it are not swallowed
      const d = q.distanceTo(p) * (/^(pelvis|spine)/.test(a) ? 0.75 : 1);
      if (d < bd) { bd = d; best = A; lastClosest = q.clone(); }
    }
    return best;
  }
  function label(hit) {
    const bone = nearestBone(hit);
    const name = bone ? bone.name : "";
    const p = body.worldToLocal(hit.point.clone());          // body space: +z = front, +x = body's left
    const bp = body.worldToLocal((lastClosest || bone.getWorldPosition(new THREE.Vector3())).clone());
    // front/back from the clicked surface's facing (bind-pose normal; limbs hang roughly the same way)
    const n = hit.face.normal.clone().transformDirection(hit.object.matrixWorld);
    const nb = n.applyQuaternion(body.getWorldQuaternion(new THREE.Quaternion()).invert());
    const front = Math.abs(nb.z) > 0.2 ? nb.z > 0 : p.z >= bp.z;
    const sideOf = n => (/_l$/.test(n) ? "left" : /_r$/.test(n) ? "right" : (p.x > 0 ? "left" : "right"));
    const side = sideOf(name);
    const mid = Math.abs(p.x) < 0.04;
    const h = p.y / height;
    const k = height / 1.7;   // joint zones scale with body size
    const jointNear = (boneName, r) => {
      const b = boneByName(boneName);
      return b && p.distanceTo(body.worldToLocal(b.getWorldPosition(new THREE.Vector3()))) < r * k;
    };

    if (/^head$/i.test(name)) return front ? (h > 0.955 ? "forehead" : "face") : "back of the head";
    if (name === "neck_01") return front ? "front of the neck (throat)" : "back of the neck";
    if (/^clavicle/.test(name) && Math.abs(p.x) > 0.13) return `${side} shoulder`;  // inner part = upper chest/back
    if (/^upperarm/.test(name)) return jointNear(name.replace("upperarm", "lowerarm"), 0.06) ? `${side} elbow` : `${side} upper arm`;
    if (/^lowerarm/.test(name)) {
      const elbow = body.worldToLocal(bone.getWorldPosition(tmp.clone()));
      return p.distanceTo(elbow) < 0.06 * k ? `${side} elbow` : `${side} forearm`;
    }
    if (/^(hand|index|middle|ring|pinky|thumb)/.test(name)) return `${side} hand / wrist`;
    if (/^thigh/.test(name) && p.y < trunkY(ZONES.pelvisTo)) {
      const topOfLeg = p.y > trunkY(ZONES.pelvisTo) - 0.08;   // the crease where leg meets trunk
      if (topOfLeg && front) return Math.abs(p.x) < 0.07 ? "groin / genital area" : `${side} groin`;
      if (topOfLeg && !front) return `${side} buttock`;
      if (jointNear(name.replace("thigh", "calf"), 0.075)) return front ? `${side} knee` : `back of the ${side} knee`;
      return `${front ? "front" : "back"} of the ${side} thigh`;
    }
    if (/^calf/.test(name)) {
      const knee = body.worldToLocal(bone.getWorldPosition(tmp.clone()));
      if (p.distanceTo(knee) < 0.075 * k) return front ? `${side} knee` : `back of the ${side} knee`;
      return front ? `${side} shin` : `${side} calf`;
    }
    if (/^(foot|ball)/.test(name)) return `${side} foot / ankle`;

    // trunk (pelvis / spine bones): decide by height
    const tSide = p.x > 0 ? "left" : "right";
    if (p.y >= trunkY(ZONES.chestFrom)) return front ? (mid ? "center of the chest" : `${tSide} chest`) : (mid ? "middle of the back (spine)" : `${tSide} upper back`);
    if (p.y >= trunkY(ZONES.pelvisTo)) {
      if (!front) return mid ? "lower back (spine)" : `${tSide} lower back`;
      const up = p.y >= trunkY(ZONES.bellySplit);
      if (mid) return up ? "upper middle abdomen (pit of the stomach)" : "around the belly button / lower middle abdomen";
      return `${tSide} ${up ? "upper" : "lower"} abdomen`;
    }
    if (front) return Math.abs(p.x) < 0.07 ? "groin / genital area" : `${tSide} groin`;
    return mid ? "tailbone area" : `${tSide} buttock`;
  }

  // ---- camera / input ----
  function placeCamera() {
    camera.position.set(0, target.y + Math.sin(pitch) * dist, Math.cos(pitch) * dist);
    camera.lookAt(target);
    body.rotation.y = yaw;
  }
  function resize() {
    const w = container.clientWidth, h = container.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    renderer.domElement.style.width = w + "px";
    renderer.domElement.style.height = h + "px";
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  new ResizeObserver(resize).observe(container);

  const ray = new THREE.Raycaster();
  const ndc = new THREE.Vector2();
  function hitAt(x, y) {
    if (!meshes.length) return null;
    const r = renderer.domElement.getBoundingClientRect();
    ndc.set(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    return ray.intersectObjects(meshes, false)[0] || null;
  }
  function pickAt(x, y) {
    const h = hitAt(x, y);
    if (!h) return null;
    const text = label(h);
    const bone = nearestBone(h);
    marker.removeFromParent();
    marker.position.copy(h.point);
    (bone || body).attach(marker);   // follows the body while it breathes
    marker.visible = true;
    onPick(text);
    return text;
  }

  const el = renderer.domElement;
  el.style.touchAction = "none";
  let down = null, lastHover = 0;
  el.addEventListener("pointerdown", e => { down = { x: e.clientX, y: e.clientY, yaw, pitch, moved: false }; el.setPointerCapture(e.pointerId); });
  el.addEventListener("pointermove", e => {
    if (down) {
      const dx = e.clientX - down.x, dy = e.clientY - down.y;
      if (Math.abs(dx) + Math.abs(dy) > 4) down.moved = true;
      yaw = down.yaw + dx * 0.01;
      pitch = Math.max(-0.5, Math.min(0.7, down.pitch + dy * 0.005));
      placeCamera();
      return;
    }
    const now = performance.now();
    if (now - lastHover < 40) return;
    lastHover = now;
    const h = hitAt(e.clientX, e.clientY);
    el.style.cursor = h ? "pointer" : "grab";
    if (onHover) onHover(h ? label(h) : null);
  });
  el.addEventListener("pointerup", e => {
    const wasDrag = down && down.moved;
    down = null;
    if (!wasDrag) pickAt(e.clientX, e.clientY);
  });
  el.addEventListener("pointerleave", () => onHover && onHover(null));
  el.addEventListener("wheel", e => { e.preventDefault(); dist = Math.max(1.4, Math.min(5.5, dist + e.deltaY * 0.002)); placeCamera(); }, { passive: false });

  const clock = new THREE.Clock();
  function loop() {
    if (mixer) mixer.update(Math.min(clock.getDelta(), 0.05));
    renderer.render(scene, camera);
    requestAnimationFrame(loop);
  }
  resize(); placeCamera(); loop();

  return {
    ready, load,
    view(which) { yaw = which === "back" ? Math.PI : which === "side" ? Math.PI / 2 : 0; pitch = 0.05; dist = 3.9; placeCamera(); },
    clear() { marker.visible = false; },
    _pickAt: pickAt,   // for tests: pick at screen coordinates
  };
}
