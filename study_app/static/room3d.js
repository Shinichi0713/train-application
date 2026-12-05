// お部屋の 3D シーン（Three.js / ほのぼの室内ジオラマ）
import * as THREE from 'three';

const PALETTES = {
  home: { wall: 0xf6e3c0, floor: 0xc99763, accent: 0xd67a5b, curtain: 0xf3c98e, rug: 0xe7b7a0, name: 'わたしの おうち' },
  taro: { wall: 0xf0e4bd, floor: 0xbf945f, accent: 0x74a06c, curtain: 0xa8cd87, rug: 0xa9c58d, name: 'たろうさんの いえ' },
  hana: { wall: 0xfbe7e8, floor: 0xc99a76, accent: 0xcb7d97, curtain: 0xf3b7c7, rug: 0xe9bdd0, name: 'はなさんの いえ' },
};
const RES_COLORS = { vegetable: 0x9fd06d, fruit: 0xef7f9c, egg: 0xfff0c8, milk: 0xf4f7ff, carrot: 0xef9b4e, feed: 0xdcc477, wood: 0x9a6b3f, stone: 0xa0a8a4, coal: 0x4a4745, iron: 0xb6c2c8 };

export function createRoomScene({ canvas, overlay, state }) {
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(960, 520, false);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x2f2a27);
  const camera = new THREE.PerspectiveCamera(46, 960 / 520, 0.1, 200);
  camera.position.set(0, 6.8, 15);
  camera.lookAt(0, 2.6, -1);

  scene.add(new THREE.HemisphereLight(0xfff4dd, 0x8b6a4a, 1.15));
  const keyLight = new THREE.DirectionalLight(0xffe6bd, 1.15);
  keyLight.position.set(-6, 12, 8);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(1024, 1024);
  keyLight.shadow.camera.left = -14; keyLight.shadow.camera.right = 14;
  keyLight.shadow.camera.top = 14; keyLight.shadow.camera.bottom = -14;
  scene.add(keyLight);
  const lampLight = new THREE.PointLight(0xffd28a, 26, 24, 2);
  lampLight.position.set(0, 7.2, -2.2);
  lampLight.castShadow = true;
  scene.add(lampLight);

  function mat(color, extra = {}) {
    return new THREE.MeshLambertMaterial({ color, emissive: extra.emissive ?? 0x000000, emissiveIntensity: extra.emissiveIntensity ?? 1, transparent: !!extra.transparent, opacity: extra.opacity ?? 1 });
  }
  function put(parent, geo, color, x, y, z, opts = {}) {
    const m = new THREE.Mesh(geo, color instanceof THREE.Material ? color : mat(color, opts));
    m.position.set(x, y, z);
    m.castShadow = opts.cast !== false;
    m.receiveShadow = !!opts.receive;
    parent.add(m);
    return m;
  }
  function box(parent, w, h, d, color, x, y, z, opts) { return put(parent, new THREE.BoxGeometry(w, h, d), color, x, y, z, opts); }
  function ball(parent, r, color, x, y, z, opts) { return put(parent, new THREE.SphereGeometry(r, 14, 10), color, x, y, z, opts); }
  function cone(parent, r, h, color, x, y, z, opts) { return put(parent, new THREE.ConeGeometry(r, h, 12), color, x, y, z, opts); }
  function rod(parent, r, h, color, x, y, z, opts) { return put(parent, new THREE.CylinderGeometry(r, r, h, 10), color, x, y, z, opts); }

  // 部屋の骨組み
  const floorMat = mat(0xc99763);
  const wallMat = mat(0xf6e3c0);
  const accentMat = mat(0xd67a5b);
  const curtainMat = mat(0xf3c98e);
  const rugMat = mat(0xe7b7a0);
  const floor = put(scene, new THREE.PlaneGeometry(19, 15), floorMat, 0, 0, -1, { receive: true });
  floor.rotation.x = -Math.PI / 2;
  box(scene, 19, 11, 0.6, wallMat, 0, 5.5, -8.2, { receive: true });
  box(scene, 0.6, 11, 15, wallMat, -9.4, 5.5, -1, { receive: true });
  box(scene, 0.6, 11, 15, wallMat, 9.4, 5.5, -1, { receive: true });
  for (let i = 0; i < 10; i++) box(scene, 18.4, 0.12, 0.16, 0xac7b4f, 0, 0.06, -8 + i * 1.5, { cast: false });
  box(scene, 19, 0.45, 0.5, accentMat, 0, 0.4, -7.8);
  box(scene, 19, 0.45, 0.5, accentMat, 0, 0.4, 6.1);

  // 窓（空・太陽・雲・カーテン）
  const windowFrame = new THREE.Group();
  windowFrame.position.set(-4.3, 5.1, -7.75);
  scene.add(windowFrame);
  box(windowFrame, 6.2, 4.6, 0.4, 0xb57c48, 0, 0, 0);
  const sky = box(windowFrame, 5.5, 3.9, 0.1, mat(0xbfe6f7, { emissive: 0x9fd8f0, emissiveIntensity: 0.55 }), 0, 0, 0.28, { cast: false });
  const sunBall = ball(windowFrame, 0.62, mat(0xffe69a, { emissive: 0xffd36e, emissiveIntensity: 0.9 }), 1.75, 1.05, 0.42, { cast: false });
  const clouds = [];
  [[-1.7, 0.95, 0.9], [-0.7, -0.7, 0.65]].forEach(([x, y, s]) => {
    const g = new THREE.Group();
    ball(g, 0.5 * s, 0xffffff, -0.5 * s, 0, 0, { cast: false });
    ball(g, 0.7 * s, 0xffffff, 0.1 * s, 0.12 * s, 0, { cast: false });
    ball(g, 0.45 * s, 0xffffff, 0.65 * s, 0, 0, { cast: false });
    g.position.set(x, y, 0.45);
    g.userData.baseX = x;
    windowFrame.add(g);
    clouds.push(g);
  });
  box(windowFrame, 0.22, 4.1, 0.2, 0xb57c48, 0, 0, 0.45, { cast: false });
  box(windowFrame, 5.7, 0.22, 0.2, 0xb57c48, 0, 0, 0.45, { cast: false });
  const curtainL = box(windowFrame, 1.1, 4.3, 0.28, curtainMat, -2.9, 0, 0.55);
  const curtainR = box(windowFrame, 1.1, 4.3, 0.28, curtainMat, 2.9, 0, 0.55);

  // ランプ
  rod(scene, 0.09, 2.4, 0x6b5238, 0, 9.3, -2.2);
  const lampShade = put(scene, new THREE.ConeGeometry(1.7, 1.5, 14, 1, true), new THREE.MeshLambertMaterial({ color: 0xf0c26e, side: THREE.DoubleSide, emissive: 0xffc36a, emissiveIntensity: 0.35 }), 0, 7.6, -2.2);
  lampShade.rotation.x = Math.PI;
  const lampGlow = ball(scene, 0.5, mat(0xfff1c2, { emissive: 0xffd98a, emissiveIntensity: 1 }), 0, 6.9, -2.2, { cast: false });

  // ベッド
  const bed = new THREE.Group(); bed.position.set(6.1, 0, -4.4); scene.add(bed);
  box(bed, 5, 1, 6.2, 0x8b5a3b, 0, 0.5, 0, { receive: true });
  box(bed, 4.7, 0.7, 5.8, 0xfff4e2, 0, 1.2, 0);
  box(bed, 4.7, 0.35, 3.5, accentMat, 0, 1.65, 1.05);
  box(bed, 3.4, 0.6, 1.1, 0xffffff, 0, 1.7, -2.1);
  box(bed, 5, 2.6, 0.5, 0x9a6b3f, 0, 1.6, -3.1);

  // 机・本・カップ
  const table = new THREE.Group(); table.position.set(-5.6, 0, 1.4); scene.add(table);
  box(table, 4.2, 0.35, 2.6, 0xa97948, 0, 2.3, 0, { receive: true });
  [[-1.8, -1], [1.8, -1], [-1.8, 1], [1.8, 1]].forEach(([x, z]) => rod(table, 0.18, 2.2, 0x8b5a3b, x, 1.1, z));
  rod(table, 0.38, 0.7, 0xf4f0e6, -1.1, 2.8, 0);
  box(table, 1.4, 0.16, 1, 0x8fb7d8, 1, 2.55, 0.2);
  box(table, 1.4, 0.16, 1, 0xf3d98a, 1, 2.72, 0.2);

  // 本棚と写真
  const shelf = new THREE.Group(); shelf.position.set(0.6, 0, -7.6); scene.add(shelf);
  box(shelf, 3.6, 0.3, 0.9, 0x9a6b3f, 0, 2.4, 0);
  box(shelf, 3.6, 0.3, 0.9, 0x9a6b3f, 0, 4.4, 0);
  [0x7fa7cf, 0xd98b93, 0xa5c58d, 0xe6c274, 0xb79bd2].forEach((c, i) => box(shelf, 0.38, 1.3, 0.5, c, -1.3 + i * 0.62, 3.2, 0));
  ball(shelf, 0.4, 0xe8f1f5, 1.3, 5, 0);
  box(shelf, 1.3, 1, 0.2, accentMat, -0.9, 5, 0.15);
  box(shelf, 0.9, 0.6, 0.22, 0xfff4df, -0.9, 5, 0.28);

  // ラグ
  const rug = put(scene, new THREE.CylinderGeometry(3.3, 3.3, 0.12, 28), rugMat, 1.2, 0.08, 2.6, { cast: false, receive: true });
  const rugRing = put(scene, new THREE.TorusGeometry(2.9, 0.1, 6, 32), mat(0xfff4dc), 1.2, 0.16, 2.6, { cast: false });
  rugRing.rotation.x = -Math.PI / 2;

  // 観葉植物
  const plant = new THREE.Group(); plant.position.set(8, 0, -6.5); scene.add(plant);
  rod(plant, 0.55, 1.6, 0xc47d55, 0, 0.8, 0);
  ball(plant, 1.15, 0x7fbb6c, 0, 2.2, 0).scale.set(1, 1.4, 1);
  ball(plant, 0.8, 0x95cf80, 0.7, 2.7, 0.2);

  // ねこ
  const cat = new THREE.Group(); cat.position.set(-1.4, 0, 2.6); scene.add(cat);
  const catBody = ball(cat, 0.95, 0xf3c98e, 0, 1.05, 0); catBody.scale.set(1, 0.85, 1.35);
  const catHead = ball(cat, 0.72, 0xf7d7a4, 0, 1.9, 0.95);
  cone(cat, 0.3, 0.55, 0xf3c98e, -0.45, 2.5, 0.95);
  cone(cat, 0.3, 0.55, 0xf3c98e, 0.45, 2.5, 0.95);
  const catEyeL = ball(cat, 0.1, 0x4b4038, -0.25, 1.95, 1.55, { cast: false });
  const catEyeR = ball(cat, 0.1, 0x4b4038, 0.25, 1.95, 1.55, { cast: false });
  const catTail = new THREE.Group(); catTail.position.set(0, 1.2, -1.1); cat.add(catTail);
  rod(catTail, 0.16, 1.8, 0xf3c98e, 0, 0.8, 0);
  catTail.rotation.x = -0.6;

  // 主人公
  function makePlayer() {
    const g = new THREE.Group(); g.position.set(2.7, 0, 3.4);
    rod(g, 1.2, 2.6, 0x4f7cff, 0, 2.3, 0);
    const head = ball(g, 1.25, 0xffd8b0, 0, 4.2, 0);
    const hair = ball(g, 1.3, 0x6b3f1d, 0, 4.5, -0.2); hair.scale.y = 0.68;
    const eyeL = ball(g, 0.15, 0x333333, -0.45, 4.25, 1.15, { cast: false });
    const eyeR = ball(g, 0.15, 0x333333, 0.45, 4.25, 1.15, { cast: false });
    const smile = box(g, 0.7, 0.1, 0.1, 0xa45c4c, 0, 3.9, 1.18, { cast: false });
    const armL = new THREE.Group(); armL.position.set(-1.4, 3.2, 0); rod(armL, 0.35, 1.9, 0xffd8b0, 0, -0.9, 0); g.add(armL);
    const armR = new THREE.Group(); armR.position.set(1.4, 3.2, 0); rod(armR, 0.35, 1.9, 0xffd8b0, 0, -0.9, 0); g.add(armR);
    rod(g, 0.45, 1.9, 0x2d5b2d, -0.55, 0.95, 0);
    rod(g, 0.45, 1.9, 0x2d5b2d, 0.55, 0.95, 0);
    return { g, head, eyeL, eyeR, smile, armL, armR };
  }
  const player = makePlayer();
  scene.add(player.g);

  // はなさんの部屋には、かわいい女の子の はなさん も 座っている。
  function makeHana() {
    const g = new THREE.Group(); g.position.set(5.4, 0, -2.2);
    const skin = 0xffdcc0, hair = 0xc46848, skirtColor = 0xf6a7c0;
    rod(g, 0.5, 1.9, 0xffe7cf, -0.35, 0.95, 0);
    rod(g, 0.5, 1.9, 0xffe7cf, 0.35, 0.95, 0);
    box(g, 0.75, 0.35, 1.05, 0x885638, -0.35, 0.2, 0.18);
    box(g, 0.75, 0.35, 1.05, 0x885638, 0.35, 0.2, 0.18);
    const skirt = put(g, new THREE.CylinderGeometry(1.05, 1.4, 1.4, 14), mat(skirtColor), 0, 1.85, 0);
    skirt.scale.z = 0.9;
    rod(g, 0.85, 1.6, 0xef91ae, 0, 2.8, 0);
    box(g, 1.1, 1.05, 0.22, mat(0xfff4e2), 0, 2.6, 0.75, { cast: false });
    const armL = new THREE.Group(); armL.position.set(-1.05, 3.2, 0);
    const armR = new THREE.Group(); armR.position.set(1.05, 3.2, 0);
    [armL, armR].forEach((arm) => {
      ball(arm, 0.38, 0xef91ae, 0, -0.1, 0, { cast: false });
      rod(arm, 0.23, 1.25, skin, 0, -0.75, 0);
    });
    g.add(armL, armR);
    ball(g, 0.9, skin, 0, 4.1, 0.05);
    const backHair = ball(g, 1.15, hair, 0, 4.15, -0.35, { cast: false });
    backHair.scale.set(1.05, 1.2, 0.95);
    const cap = ball(g, 1.08, hair, 0, 4.5, -0.1, { cast: false });
    cap.scale.set(1.05, 0.9, 1.05);
    [-1.0, 1.0].forEach((x) => {
      const lock = ball(g, 0.42, hair, x, 3.8, 0.3, { cast: false });
      lock.scale.set(0.8, 1.9, 0.8);
      ball(g, 0.28, 0xff7fa6, x * 1.08, 4.55, -0.2, { cast: false });
    });
    [-0.7, 0, 0.7].forEach((x, i) => {
      const bang = ball(g, 0.45, hair, x, 4.6 - (i % 2) * 0.14, 0.8, { cast: false });
      bang.scale.set(1, 0.8, 0.72);
    });
    for (let i = 0; i < 5; i++) {
      const a = i * Math.PI * 2 / 5;
      ball(g, 0.2, 0xffa8c0, 1.15 + Math.cos(a) * 0.28, 4.8 + Math.sin(a) * 0.28, 0.32, { cast: false });
    }
    ball(g, 0.14, 0xffe27a, 1.15, 4.8, 0.52, { cast: false });
    [-0.4, 0.4].forEach((x) => {
      const eye = new THREE.Group(); eye.position.set(x, 4.05, 0.82);
      ball(eye, 0.28, 0xffffff, 0, 0, 0, { cast: false });
      ball(eye, 0.18, 0x3a3a49, 0, 0, 0.2, { cast: false });
      ball(eye, 0.08, 0xffffff, -0.06, 0.06, 0.34, { cast: false });
      g.add(eye);
    });
    ball(g, 0.2, 0xff9aa5, -0.7, 3.7, 0.72, { cast: false }).scale.set(1, 0.5, 0.5);
    ball(g, 0.2, 0xff9aa5, 0.7, 3.7, 0.72, { cast: false }).scale.set(1, 0.5, 0.5);
    box(g, 0.32, 0.09, 0.09, 0xb85c5c, 0, 3.58, 0.9, { cast: false });
    return { g, armL, armR };
  }
  const hana = makeHana();
  hana.g.visible = false;
  scene.add(hana.g);

  // もちものの箱（在庫に応じて並ぶ）
  const crates = [];
  function buildCrates(inventory) {
    crates.forEach((c) => scene.remove(c.group));
    crates.length = 0;
    const entries = Object.entries(inventory || {}).filter(([, v]) => Number(v) > 0).slice(0, 6);
    entries.forEach(([key, value], i) => {
      const group = new THREE.Group();
      group.position.set(4.4 + (i % 3) * 1.7, 0, 3.9 + Math.floor(i / 3) * 1.7);
      box(group, 1.3, 1.1, 1.3, RES_COLORS[key] || 0xd8b07a, 0, 0.55, 0, { receive: true });
      box(group, 1.35, 0.18, 1.35, 0x8b5a3b, 0, 1.12, 0);
      const label = document.createElement('div');
      label.className = 'room-crate-label';
      label.textContent = `${key} ×${value}`;
      overlay.appendChild(label);
      crates.push({ group, label, key, value });
      scene.add(group);
    });
  }

  let active = false;
  let raf = 0;
  let lastTs = 0;
  let clock = 0;
  let restUntil = 0;
  let petUntil = 0;
  const projected = new THREE.Vector3();
  function project(x, y, z) {
    projected.set(x, y, z).project(camera);
    const sx = canvas.clientWidth / 960 || 1;
    const sy = canvas.clientHeight / 520 || 1;
    return { x: (projected.x * 0.5 + 0.5) * 960 * sx, y: (-projected.y * 0.5 + 0.5) * 520 * sy };
  }

  let bubble = null;
  function say(text) {
    if (!bubble) {
      bubble = document.createElement('div');
      bubble.className = 'room-bubble';
      overlay.appendChild(bubble);
    }
    bubble.textContent = text;
    bubble.classList.remove('hidden');
    clearTimeout(say._timer);
    say._timer = setTimeout(() => bubble.classList.add('hidden'), 2600);
  }
  function rest() {
    restUntil = clock + 1.8;
    say('ふぅ… ゆっくり できた');
  }
  function petCat() {
    petUntil = clock + 1.8;
    say('ねこが ゴロゴロ いってるよ');
  }

  function loop(ts) {
    if (!lastTs) lastTs = ts;
    const dt = Math.min(0.05, (ts - lastTs) / 1000);
    lastTs = ts;
    clock += dt;
    const t = clock;

    player.g.position.y = Math.sin(t * 1.8) * 0.09 - (clock < restUntil ? 0.9 : 0);
    player.g.rotation.z = clock < restUntil ? -0.28 : 0;
    player.eyeL.scale.y = Math.sin(t * 0.9 + 2) > 0.985 ? 0.12 : 1;
    player.eyeR.scale.y = player.eyeL.scale.y;
    player.armL.rotation.x = Math.sin(t * 1.4) * 0.12 - (clock < restUntil ? 0.7 : 0);
    player.armR.rotation.x = -Math.sin(t * 1.4) * 0.12 + (clock < restUntil ? 0.7 : 0);
    hana.g.rotation.y = Math.sin(t * 0.6) * 0.12;
    hana.armL.rotation.x = Math.sin(t * 1.1) * 0.18;
    hana.armR.rotation.x = -Math.sin(t * 1.1) * 0.18;

    const perked = clock < petUntil;
    catBody.scale.y = 0.85 + (perked ? 0.2 + Math.sin(t * 14) * 0.08 : Math.sin(t * 1.5) * 0.02);
    catHead.position.y = 1.9 + (perked ? 0.18 : 0);
    catTail.rotation.z = Math.sin(t * 2.2) * 0.35 + (perked ? Math.sin(t * 10) * 0.5 : 0);
    catEyeL.scale.y = Math.sin(t * 0.7) > 0.97 ? 0.12 : 1;
    catEyeR.scale.y = catEyeL.scale.y;
    lampLight.intensity = 25 + Math.sin(t * 3.1) * 1.8;
    lampGlow.scale.setScalar(1 + Math.sin(t * 2.6) * 0.06);
    curtainL.rotation.z = Math.sin(t * 0.7) * 0.025;
    curtainR.rotation.z = -Math.sin(t * 0.8 + 1) * 0.025;
    clouds.forEach((c, i) => { c.position.x = c.userData.baseX + Math.sin(t * 0.22 + i) * 0.7; });
    crates.forEach((c) => { c.group.rotation.y = Math.sin(t * 0.6 + c.key.length) * 0.04; });

    if (bubble) {
      const p = project(player.g.position.x, 5.6 + player.g.position.y, player.g.position.z);
      bubble.style.transform = `translate(-50%, -50%) translate(${p.x}px, ${p.y}px)`;
    }
    crates.forEach((c) => {
      const p = project(c.group.position.x, 1.7, c.group.position.z);
      c.label.style.transform = `translate(-50%, -50%) translate(${p.x}px, ${p.y}px)`;
      c.label.style.display = state.view === 'house' ? '' : 'none';
    });
    renderer.render(scene, camera);
    if (active) raf = requestAnimationFrame(loop);
    else raf = 0;
  }

  function render(key, inventory) {
    const p = PALETTES[key] || PALETTES.home;
    floorMat.color.setHex(p.floor);
    wallMat.color.setHex(p.wall);
    accentMat.color.setHex(p.accent);
    curtainMat.color.setHex(p.curtain);
    rugMat.color.setHex(p.rug);
    sky.material.color.setHex(key === 'hana' ? 0xf7d9e6 : key === 'taro' ? 0xd9e9f5 : 0xbfe6f7);
    sunBall.position.x = key === 'taro' ? 1.95 : 1.4;
    hana.g.visible = key === 'hana';
    buildCrates(inventory);
  }
  function onEnter() {
    active = true;
    lastTs = 0;
    if (!raf) raf = requestAnimationFrame(loop);
  }
  function onLeave() {
    active = false;
    if (bubble) bubble.classList.add('hidden');
  }

  return { render, say, rest, petCat, onEnter, onLeave };
}
