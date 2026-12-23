// 牧場の 3D シーン（Three.js / 斜め俯瞰のジオラマ）
// app.js の farmGame と同じ公開インターフェースを提供する。
import * as THREE from 'three';

export function createFarmGame({ $, el, state, farmPost, resLabel }) {
  const canvas = $('farm-canvas');
  const overlay = $('farm-overlay');
  const minimap = $('farm-minimap');
  const panel = $('farm-action-panel');

  const WORLD = { w: 1800, h: 1000 };
  const VIEW_H = 210;
  // 人に近い低めの視点。キャラが小さくなりすぎないように視野を狭めつつ角度を下げる。
  const CAM_HEIGHT = 210;
  const CAM_BACK = 560;
  const CAM_LOOK_Y = 12;
  const CAM_LOOK_AHEAD = 20;
  const CAM_ELEV = Math.atan2(CAM_HEIGHT, CAM_BACK + CAM_LOOK_AHEAD);
  const CAM_HALF_DEPTH = VIEW_H / (2 * Math.sin(CAM_ELEV));
  const CAM_AHEAD = CAM_LOOK_AHEAD + CAM_HALF_DEPTH + CAM_LOOK_Y / Math.tan(CAM_ELEV);
  const CAM_BEHIND = CAM_HALF_DEPTH - CAM_LOOK_Y / Math.tan(CAM_ELEV) - CAM_LOOK_AHEAD;
  const CAM_MARGIN = 130;
  const CHAR_SCALE = 2.3;
  const LAKE = { x: 1180, z: 830, rx: 155, rz: 90 };
  const FOLLOW_BOND_FALLBACK = 8;
  const ZONES = [
    { key: 'field', name: '🌾 畑エリア', x: 30, y: 90, w: 660, h: 310, color: 0xc4e79a, border: 0x8fbe6d },
    { key: 'pasture', name: '🐄 どうぶつの牧場', x: 760, y: 90, w: 500, h: 450, color: 0xb9e39a, border: 0x76b565 },
    { key: 'village', name: '🏠 働き手のむら', x: 1330, y: 90, w: 440, h: 450, color: 0xe4edc2, border: 0xb8cf91 },
    { key: 'forest', name: '🌲 もりと こうみゃく', x: 30, y: 470, w: 660, h: 470, color: 0xb9dcae, border: 0x74aa6a },
    { key: 'plaza', name: '🌻 どうぶつひろば', x: 760, y: 590, w: 1010, h: 350, color: 0xd8edb0, border: 0x9ec37d },
    { key: 'workshop', name: '🔧 道具工房', x: 1540, y: 600, w: 220, h: 330, color: 0xe7dfad, border: 0xc3b26f },
  ];
  const AREA_TARGETS = {
    field: { x: 360, y: 250 }, pasture: { x: 1010, y: 300 }, village: { x: 1550, y: 300 },
    forest: { x: 350, y: 720 }, plaza: { x: 1120, y: 760 }, workshop: { x: 1650, y: 770 },
  };
  const WORKSHOP_SPOT = AREA_TARGETS.workshop;
  const BUILDING_SPOTS = [[860, 700], [1060, 760], [1260, 700], [1460, 760]];
  // ??????: ???3D????
  const PARCEL_SPOTS = {
    m1: { x: 220, y: 330, label: '??A-1' },
    m2: { x: 340, y: 330, label: '??A-2' },
    m3: { x: 460, y: 330, label: '??A-3' },
    m4: { x: 520, y: 220, label: '??B-1' },
    m5: { x: 620, y: 180, label: '??B-2' },
    m6: { x: 700, y: 320, label: '??B-3' },
    r1: { x: 1120, y: 620, label: '??C-1' },
    r2: { x: 1260, y: 560, label: '??C-2' },
    r3: { x: 1400, y: 620, label: '??C-3' },
    r4: { x: 1500, y: 700, label: '??D-1' },
  };
  const HOUSES = [
    { key: 'home', name: 'わたしの おうち', x: 1390, y: 175, tone: 'home' },
    { key: 'taro', name: 'たろうさんの いえ', x: 1550, y: 175, tone: 'taro' },
    { key: 'hana', name: 'はなさんの いえ', x: 1710, y: 175, tone: 'hana' },
  ];
  const PERSONALITY_LINES = {
    genki: ['いっしょに あそぼ！', 'げんき！ げんき！', 'たのしいね！'],
    otonashii: ['こんにちは…', 'ゆっくり していこうね', 'あなたが 来ると うれしい'],
    kuishinbo: ['おいしいもの ある？', 'おなか すいちゃった…', 'ごはん たのしみ！'],
    nonbiri: ['のんびり してるよ〜', '今日も いい おてんき', 'のんびり だねぇ'],
    nakayoshi: ['だいすき！', 'また 来てね！', 'なかよし だね💛'],
  };
  const WORKER_LINES = {
    taro: ['畑の 手伝い するよ', 'おいしい 野菜が とれたよ'],
    hana: ['どうぶつ だいすき', 'ミルク もってきてね'],
    ken: ['木を きるよ！', '森は すてきだね'],
    mina: ['石を さがしてるよ', 'こうみゃく へ いこう'],
    sora: ['機械は まかせて！', 'キラキラ してるよ'],
  };
  const SHIRTS = { taro: 0x69a95e, hana: 0xef91ae, ken: 0x9b7648, mina: 0x6385b8, sora: 0xe0a33b };
  const HAT_COLORS = { taro: 0xe8c46b, hana: 0xe86f96, ken: 0x5a4632, mina: 0xf0b53f, sora: 0x4f8fc8 };
  const FEMALE_WORKERS = new Set(['hana', 'mina']);
  const FEMALE_HAIR = { hana: 0xc46848, mina: 0x5c4b80 };
  const CROP_COLORS = { cabbage: 0x9fd06d, tomato: 0xe8664f, strawberry: 0xef7f9c, sunflower: 0xf3c744 };

  // ---------------------------------------------------------------- three.js 基盤
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(960, 540, false);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.outputColorSpace = THREE.SRGBColorSpace;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xd9eef7);
  scene.fog = new THREE.Fog(0xdcefd6, 1500, 3200);

  let aspect = 960 / 540;
  const camera = new THREE.OrthographicCamera(-VIEW_H * aspect / 2, VIEW_H * aspect / 2, VIEW_H / 2, -VIEW_H / 2, 1, 5000);
  const camCenter = { x: 480, z: 300 };

  const hemi = new THREE.HemisphereLight(0xfff7df, 0x9ab97d, 1.35);
  scene.add(hemi);
  const sunRig = new THREE.Group();
  const sun = new THREE.DirectionalLight(0xffe6b8, 1.6);
  sun.position.set(-320, 760, 300);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  sun.shadow.camera.left = -650;
  sun.shadow.camera.right = 650;
  sun.shadow.camera.top = 650;
  sun.shadow.camera.bottom = -650;
  sun.shadow.camera.near = 1;
  sun.shadow.camera.far = 2000;
  sun.shadow.bias = -0.0007;
  sun.target.position.set(0, 0, 0);
  sunRig.add(sun, sun.target);
  scene.add(sunRig);

  function mat(color, extra = {}) {
    return new THREE.MeshLambertMaterial({
      color,
      emissive: extra.emissive ?? 0x000000,
      emissiveIntensity: extra.emissiveIntensity ?? 1,
      transparent: !!extra.transparent,
      opacity: extra.opacity ?? 1,
      side: extra.side ?? THREE.FrontSide,
      flatShading: !!extra.flatShading,
    });
  }
  function put(parent, geo, color, x = 0, y = 0, z = 0, opts = {}) {
    const m = new THREE.Mesh(geo, color instanceof THREE.Material ? color : mat(color, opts));
    m.position.set(x, y, z);
    m.castShadow = opts.cast !== false;
    m.receiveShadow = !!opts.receive;
    parent.add(m);
    return m;
  }
  function box(parent, w, h, d, color, x, y, z, opts) { return put(parent, new THREE.BoxGeometry(w, h, d), color, x, y, z, opts); }
  function ball(parent, r, color, x, y, z, opts) { return put(parent, new THREE.SphereGeometry(r, 12, 10), color, x, y, z, opts); }
  function cone(parent, r, h, color, x, y, z, opts) { return put(parent, new THREE.ConeGeometry(r, h, 10), color, x, y, z, opts); }
  function rod(parent, r, h, color, x, y, z, opts) { return put(parent, new THREE.CylinderGeometry(r, r, h, 8), color, x, y, z, opts); }
  function ring(parent, r, color, x, y, z, tube = 0.35) {
    const m = put(parent, new THREE.TorusGeometry(r, tube, 6, 28), mat(color, { transparent: true, opacity: 0.9 }), x, y, z, { cast: false });
    m.rotation.x = -Math.PI / 2;
    return m;
  }
  function roundedShape(w, h, r) {
    const s = new THREE.Shape();
    const x = -w / 2, y = -h / 2;
    s.moveTo(x + r, y);
    s.lineTo(x + w - r, y);
    s.quadraticCurveTo(x + w, y, x + w, y + r);
    s.lineTo(x + w, y + h - r);
    s.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    s.lineTo(x + r, y + h);
    s.quadraticCurveTo(x, y + h, x, y + h - r);
    s.lineTo(x, y + r);
    s.quadraticCurveTo(x, y, x + r, y);
    return s;
  }
  function flatPatch(parent, w, h, color, x, z, r = 18, y = 0.6) {
    const geo = new THREE.ShapeGeometry(roundedShape(w, h, r), 8);
    const m = put(parent, geo, mat(color, { side: THREE.DoubleSide }), x, y, z, { cast: false, receive: true });
    m.rotation.x = Math.PI / 2;
    return m;
  }

  // ---------------------------------------------------------------- 静的な世界
  const ground = put(scene, new THREE.PlaneGeometry(WORLD.w + 500, WORLD.h + 500), mat(0x9fd47a, { receive: true }), WORLD.w / 2, 0, WORLD.h / 2, { cast: false, receive: true });
  ground.rotation.x = -Math.PI / 2;

  // 草原らしい ゆるやかな 色の波。畑・牧場・広場の 下地に 重ねる。
  [
    [160, 250, 180, 90, 0xb6de8c], [430, 330, 150, 80, 0xd0eaa2], [560, 170, 130, 70, 0xb3da85],
    [900, 300, 200, 120, 0xa9db88], [1160, 180, 170, 90, 0xc4e79d],
    [900, 780, 210, 110, 0xb2dd8d], [1300, 840, 220, 120, 0xc0e59a], [1600, 720, 190, 100, 0xaedb86],
  ].forEach(([x, z, rx, rz, color]) => {
    const patch = put(scene, new THREE.CylinderGeometry(rx, rx, 0.4, 28), mat(color, { receive: true }), x, 0.95, z, { cast: false, receive: true });
    patch.scale.z = rz / rx;
  });

  ZONES.forEach((z) => {
    flatPatch(scene, z.w, z.h, z.color, z.x + z.w / 2, z.y + z.h / 2, 26, 0.8);
    const edge = new THREE.LineSegments(
      new THREE.EdgesGeometry(new THREE.ShapeGeometry(roundedShape(z.w, z.h, 26), 8)),
      new THREE.LineBasicMaterial({ color: z.border, transparent: true, opacity: 0.9 })
    );
    edge.rotation.x = Math.PI / 2;
    edge.position.set(z.x + z.w / 2, 1.1, z.y + z.h / 2);
    scene.add(edge);
  });

  const pathCurves = [
    [[360, 395], [360, 520], [360, 790], [360, 940]],
    // 川の手前で道をいったん区切り、あいだは木橋でつなぐ。
    [[40, 435], [300, 428], [470, 424], [620, 430]],
    [[808, 440], [1040, 450], [1280, 442], [1540, 435]],
    [[1000, 535], [1000, 650], [1000, 820], [1000, 930]],
    [[1470, 535], [1470, 650], [1470, 840], [1470, 930]],
    [[1470, 770], [1650, 770]],
  ];
  pathCurves.forEach((pts) => {
    const curve = new THREE.CatmullRomCurve3(pts.map(([x, y]) => new THREE.Vector3(x, 0, y)));
    const path = put(scene, new THREE.TubeGeometry(curve, 48, 19, 6, false), mat(0xf2e2bd), 0, 2.2, 0, { cast: false, receive: true });
    path.scale.y = 0.14;
  });

  const ripples = [];
  const flowDots = [];
  function makeTree(scale = 1) {
    const g = new THREE.Group();
    rod(g, 0.8 * scale, 8 * scale, 0x8a613b, 0, 4 * scale, 0);
    ball(g, 3.4 * scale, 0x7bb76c, -1.6 * scale, 10 * scale, 0);
    ball(g, 3.7 * scale, 0x88c477, 1.8 * scale, 10.8 * scale, 0.4 * scale);
    ball(g, 4.1 * scale, 0x95cf80, 0, 13 * scale, -0.4 * scale);
    ball(g, 1.2 * scale, 0xffffff, -1.2 * scale, 15 * scale, 1.6 * scale, { transparent: true, opacity: 0.5 });
    return g;
  }
  // 森エリアは木を密に植えて、草原の中の「もり」だとひと目で分かるようにする。
  [[80, 520, 1.1], [210, 570, 0.85], [620, 525, 1], [110, 880, 0.9], [600, 890, 1.05], [320, 505, 0.75], [500, 915, 0.8],
    [90, 660, 0.9], [540, 760, 0.95], [250, 940, 0.8], [640, 620, 0.8],
    [60, 730, 1.05], [280, 700, 1.15], [380, 880, 0.9], [660, 930, 1], [55, 940, 1.1], [330, 600, 0.85],
    [625, 690, 1.05], [255, 810, 0.92], [665, 520, 0.9], [420, 955, 1]].forEach(([x, y, s]) => {
    const t = makeTree(s); t.position.set(x, 0, y); scene.add(t);
  });
  [[1420, 140], [1720, 500], [1370, 510]].forEach(([x, y]) => {
    const t = makeTree(0.72); t.position.set(x, 0, y); scene.add(t);
  });

  // 森の中の湖。大きな湖とは別の、景色を楽しむための池。
  const forestLake = put(scene, new THREE.CylinderGeometry(70, 70, 1.2, 32), mat(0x82c9de), 575, 1.2, 845, { cast: false, receive: true });
  forestLake.scale.z = 0.64;
  ring(scene, 74, 0x6fae65, 575, 1.9, 845, 2.4).scale.set(1, 0.64, 0.64);
  [[-44, -7], [20, 17], [38, -12]].forEach(([dx, dz], i) => {
    const r = ring(scene, 6, 0xdff5ff, 575 + dx, 2.1, 845 + dz, 1.2);
    r.userData.phase = i * 1.7;
    ripples.push(r);
  });
  [[508, 800], [625, 865], [552, 910], [640, 902]].forEach(([x, z]) => {
    rod(scene, 0.5, 8, 0x6f9a5c, x, 4, z);
    cone(scene, 0.65, 7, 0x8dbf6f, x + 3, 3.5, z + 2);
  });

  function makeSignboard(text, x, z, rotation = 0) {
    const g = new THREE.Group();
    rod(g, 1.3, 11, 0x8a5a32, 0, 5.5, 0);
    box(g, 28, 13, 2.4, 0xd9a86a, 0, 13, 0);
    box(g, 30, 1.8, 3, 0x8a5a32, 0, 19.6, 0);
    const cv = document.createElement('canvas');
    cv.width = 320; cv.height = 144;
    const ctx = cv.getContext('2d');
    ctx.fillStyle = '#fff4d8'; ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.strokeStyle = '#a8713d'; ctx.lineWidth = 8; ctx.strokeRect(4, 4, cv.width - 8, cv.height - 8);
    ctx.fillStyle = '#6b4423'; ctx.font = 'bold 62px sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(text, cv.width / 2, cv.height / 2 + 4);
    const texture = new THREE.CanvasTexture(cv);
    texture.colorSpace = THREE.SRGBColorSpace;
    const face = put(g, new THREE.PlaneGeometry(25, 11), new THREE.MeshBasicMaterial({ map: texture, transparent: true }), 0, 13, 1.35, { cast: false });
    g.position.set(x, 0, z); g.rotation.y = rotation;
    scene.add(g);
    return g;
  }
  makeSignboard('もり →', 350, 495, 0);
  makeSignboard('こうみゃく ↑', 505, 700, -0.2);
  makeSignboard('こぼん いけ', 575, 770, 0.25);

  // 草・花はインスタンスで軽量に描画
  function scatterInstanced(geo, color, positions, scaleFn, colorFn) {
    const inst = new THREE.InstancedMesh(geo, mat(color), positions.length);
    const dummy = new THREE.Object3D();
    positions.forEach((p, i) => {
      dummy.position.set(p.x, p.y, p.z);
      dummy.rotation.set(0, p.r || 0, 0);
      const s = scaleFn(p, i);
      dummy.scale.set(s, s, s);
      dummy.updateMatrix();
      inst.setMatrixAt(i, dummy.matrix);
      if (colorFn) inst.setColorAt(i, new THREE.Color(colorFn(p, i)));
    });
    inst.instanceMatrix.needsUpdate = true;
    if (inst.instanceColor) inst.instanceColor.needsUpdate = true;
    inst.castShadow = false;
    inst.receiveShadow = false;
    scene.add(inst);
    return inst;
  }
  const grassPositions = [];
  const flowerPositions = [];
  const streamPts = [
    { x: 724, z: 680 }, { x: 800, z: 700 }, { x: 900, z: 738 }, { x: 1000, z: 778 }, { x: 1108, z: 810 },
  ];
  const nearStream = (x, z) => {
    for (let j = 0; j < streamPts.length - 1; j++) {
      const a = streamPts[j], b = streamPts[j + 1];
      const dx = b.x - a.x, dz = b.z - a.z;
      const len2 = dx * dx + dz * dz || 1;
      const t = Math.max(0, Math.min(1, ((x - a.x) * dx + (z - a.z) * dz) / len2));
      const cx = a.x + dx * t, cz = a.z + dz * t;
      if (Math.hypot(x - cx, z - cz) < 28) return true;
    }
    return false;
  };
  for (let i = 0; i < 900; i++) {
    const x = 24 + ((i * 233 + 47) % (WORLD.w - 48));
    const z = 24 + ((i * 181 + 83) % (WORLD.h - 48));
    const inMainLake = ((x - LAKE.x) / (LAKE.rx + 10)) ** 2 + ((z - LAKE.z) / (LAKE.rz + 10)) ** 2 < 1;
    const inForestLake = ((x - 575) / 80) ** 2 + ((z - 845) / 52) ** 2 < 1;
    const inPond = ((x - 930) / 34) ** 2 + ((z - 455) / 20) ** 2 < 1;
    const inRiver = Math.abs(x - 712) < 56;
    if (inMainLake || inForestLake || inPond || inRiver || nearStream(x, z)) continue;
    grassPositions.push({ x, y: 1.6, z, r: (i % 7) * 0.5 });
    if (i % 3 === 0) flowerPositions.push({ x: x + 7, y: 2.2, z: z + 5, r: i, i });
  }
  scatterInstanced(new THREE.ConeGeometry(0.85, 3.8, 4), 0x6fbb62, grassPositions, (p) => 0.8 + (p.r % 3) * 0.18);
  scatterInstanced(new THREE.SphereGeometry(0.85, 6, 5), 0xffffff, flowerPositions, () => 0.9,
    (p) => [0xf291a5, 0xf6cf5b, 0xffffff, 0xa99be0][p.i % 4]);

  // 牧場の池・わら・柵
  const pond = put(scene, new THREE.CylinderGeometry(26, 26, 1.5, 24), mat(0xa9d9df, { transparent: true, opacity: 0.9 }), 930, 1.4, 455, { cast: false, receive: true });
  pond.scale.z = 0.55;
  ring(scene, 26, 0x79b5bd, 930, 2.2, 455).scale.z = 0.55;
  [[1180, 470], [1230, 474]].forEach(([x, z]) => {
    const hay = put(scene, new THREE.CylinderGeometry(11, 11, 15, 10), mat(0xe6c27a), x, 8, z);
    hay.rotation.z = Math.PI / 2;
  });
  for (let x = 775; x <= 1245; x += 58) {
    rod(scene, 1.6, 12, 0xa57345, x, 6, 100);
    rod(scene, 1.6, 12, 0xa57345, x, 6, 530);
  }
  for (let z = 158; z <= 500; z += 58) {
    rod(scene, 1.6, 12, 0xa57345, 775, 6, z);
    rod(scene, 1.6, 12, 0xa57345, 1245, 6, z);
  }
  [775, 530].forEach((z) => box(scene, 470, 1.8, 1.8, 0xe0b77d, 1010, 9, z));
  [775, 1245].forEach((x) => box(scene, 1.8, 1.8, 430, 0xe0b77d, x, 9, 315));

  // 湖と川（魚や波紋が動く水域。川は通行不可、湖はボートで渡れる）
  function waterRibbon(points, width, color, y, opacity = 1) {
    const left = [], right = [];
    points.forEach((p, i) => {
      const prev = points[Math.max(0, i - 1)], next = points[Math.min(points.length - 1, i + 1)];
      const dx = next.x - prev.x, dz = next.z - prev.z;
      const len = Math.hypot(dx, dz) || 1;
      const nx = -dz / len, nz = dx / len;
      left.push({ x: p.x + nx * width / 2, z: p.z + nz * width / 2 });
      right.push({ x: p.x - nx * width / 2, z: p.z - nz * width / 2 });
    });
    const shape = new THREE.Shape();
    shape.moveTo(left[0].x, left[0].z);
    left.slice(1).forEach((p) => shape.lineTo(p.x, p.z));
    right.reverse().forEach((p) => shape.lineTo(p.x, p.z));
    shape.closePath();
    const mesh = put(scene, new THREE.ShapeGeometry(shape, 12), mat(color, { side: THREE.DoubleSide, transparent: opacity < 1, opacity }), 0, y, 0, { cast: false, receive: true });
    mesh.rotation.x = Math.PI / 2;
    return mesh;
  }
  const riverPoints = [
    { x: 718, z: -40 }, { x: 704, z: 150 }, { x: 724, z: 330 }, { x: 708, z: 500 },
    { x: 728, z: 680 }, { x: 712, z: 850 }, { x: 724, z: 1040 },
  ];
  waterRibbon(riverPoints, 82, 0xd8c79b, 0.86);
  waterRibbon(riverPoints, 56, 0x86cfe4, 0.98, 0.92);
  // 川にかかる、幅広の木橋。畑と牧場をつなぐ道のあいだを結び、橋の上だけ歩いて渡れる。
  box(scene, 184, 1.8, 42, 0xb58654, 716, 3.96, 435, { receive: true });
  [-19, 19].forEach((dz) => {
    // 高欄（手すり）と、両端の太い親柱
    box(scene, 184, 1.2, 1.8, 0x8a623c, 716, 6.0, 435 + dz);
    [-88, 88].forEach((dx) => box(scene, 1.8, 4.6, 1.8, 0x7a5636, 716 + dx, 3.1, 435 + dz));
  });
  // 橋脚。水面から橋げたを支える。
  [[-60, -14], [60, -14], [-60, 14], [60, 14]].forEach(([dx, dz]) => {
    box(scene, 4, 3.6, 4, 0x7a5636, 716 + dx, 1.8, 435 + dz);
  });

  const lakeX = LAKE.x, lakeZ = LAKE.z;
  const lakeZScale = LAKE.rz / LAKE.rx;
  const lakeBed = put(scene, new THREE.CylinderGeometry(LAKE.rx + 9, LAKE.rx + 9, 1.2, 36), mat(0xd8c79b), lakeX, 0.9, lakeZ, { cast: false, receive: true });
  lakeBed.scale.z = lakeZScale;
  const lakeWater = put(scene, new THREE.CylinderGeometry(LAKE.rx, LAKE.rx, 1.4, 36), mat(0x8ad2e6, { transparent: true, opacity: 0.9 }), lakeX, 1.6, lakeZ, { cast: false, receive: true });
  lakeWater.scale.z = lakeZScale;
  const shore = ring(scene, LAKE.rx + 3, 0x8fbf86, lakeX, 1.85, lakeZ, 2.4);
  shore.scale.set(1, lakeZScale, lakeZScale);
  [[-32, -10], [14, 18], [34, -16]].forEach(([dx, dz], i) => {
    const pad = ring(scene, 6, 0x76b96f, lakeX + dx, 1.98, lakeZ + dz, 1.6);
    pad.userData.phase = i;
    ripples.push(pad);
  });

  // 川から湖へ つながる 小さな流れ。白い泡が 湖の ほうへ 流れていく。
  const streamPoints = [
    { x: 724, z: 680 }, { x: 800, z: 700 }, { x: 900, z: 738 }, { x: 1000, z: 778 }, { x: 1108, z: 810 },
  ];
  waterRibbon(streamPoints, 20, 0xd8c79b, 0.88);
  waterRibbon(streamPoints, 12, 0x8ad2e6, 1.02, 0.92);
  const streamCurve = new THREE.CatmullRomCurve3(streamPoints.map((p) => new THREE.Vector3(p.x, 2.3, p.z)));
  for (let i = 0; i < 10; i++) {
    const dot = put(scene, new THREE.SphereGeometry(1.6, 6, 5), mat(0xeafaff, { transparent: true, opacity: 0.85 }), 0, 2.3, 0, { cast: false });
    dot.userData.t = i / 10;
    dot.userData.speed = 0.055 + (i % 3) * 0.008;
    flowDots.push(dot);
  }
  [[700, 210], [710, 420], [705, 720], [716, 920]].forEach(([x, z], i) => {
    const r = ring(scene, 8, 0xe2f7ff, x, 1.95, z, 0.45);
    r.material.opacity = 0.55;
    r.userData.phase = i * 1.3;
    ripples.push(r);
  });
  // 大きな湖の水面にも、ゆらゆら広がる波紋を増やす。
  [0, 1, 2, 3, 4, 5].forEach((i) => {
    const a = i * 1.08;
    const r = ring(scene, 10 + (i % 3) * 4, 0xe2f7ff,
      lakeX + Math.cos(a) * LAKE.rx * 0.55, 2.05, lakeZ + Math.sin(a) * LAKE.rz * 0.55, 0.55);
    r.material.opacity = 0.38;
    r.userData.phase = i * 1.4;
    ripples.push(r);
  });

  // 魚。湖ではゆっくり周回し、川では流れに沿って泳ぐ。
  function makeFish(color, size = 1) {
    const g = new THREE.Group();
    const body = ball(g, 1.8 * size, color, 0, 0, 0, { cast: false });
    body.scale.set(2, 0.72, 0.72);
    const tailGroup = new THREE.Group();
    tailGroup.position.x = -2.7 * size;
    const tail = cone(tailGroup, 1.25 * size, 2.6 * size, color, 0, 0, 0, { cast: false });
    tail.rotation.z = -Math.PI / 2;
    tail.scale.z = 0.45;
    g.add(tailGroup);
    const fin = cone(g, 0.7 * size, 1.5 * size, color, 0, 0.9 * size, 0, { cast: false });
    fin.scale.z = 0.45;
    ball(g, 0.22 * size, 0x24323a, 1.75 * size, 0.28 * size, 0.62 * size, { cast: false });
    ball(g, 0.22 * size, 0x24323a, 1.75 * size, 0.28 * size, -0.62 * size, { cast: false });
    g.userData.tail = tailGroup;
    return g;
  }

  const lakeFish = [];
  [
    { speed: 0.16, phase: 0.1, depth: 0.62, size: 1.25, color: 0xf2a65a },
    { speed: -0.13, phase: 1.2, depth: 0.44, size: 1.0, color: 0x6fb7d9 },
    { speed: 0.2, phase: 2.2, depth: 0.74, size: 1.4, color: 0xefc75e },
    { speed: -0.18, phase: 3.1, depth: 0.52, size: 1.1, color: 0xf08a7e },
    { speed: 0.11, phase: 4.0, depth: 0.33, size: 0.9, color: 0x8ed0c0 },
    { speed: -0.15, phase: 4.9, depth: 0.68, size: 1.2, color: 0xdfaa55 },
    { speed: 0.14, phase: 5.7, depth: 0.25, size: 0.85, color: 0x9bb9f2 },
    { speed: -0.2, phase: 0.7, depth: 0.8, size: 1.15, color: 0xf3b779 },
    { speed: 0.09, phase: 1.8, depth: 0.56, size: 1.3, color: 0xffc9a8 },
    { speed: -0.11, phase: 3.8, depth: 0.72, size: 0.95, color: 0x7fd3e6 },
  ].forEach((f) => {
    const mesh = makeFish(f.color, f.size);
    scene.add(mesh);
    lakeFish.push({ ...f, mesh });
  });

  const riverCurve = new THREE.CatmullRomCurve3(riverPoints.map((p) => new THREE.Vector3(p.x, 2.4, p.z)));
  const riverFish = [];
  [
    { t: 0.08, speed: 0.045, side: -13, size: 0.95, color: 0x6fb7d9 },
    { t: 0.27, speed: -0.034, side: 14, size: 0.8, color: 0xefc75e },
    { t: 0.46, speed: 0.055, side: -9, size: 1.1, color: 0xf08a7e },
    { t: 0.64, speed: -0.031, side: 11, size: 0.9, color: 0x8ed0c0 },
    { t: 0.83, speed: 0.048, side: -15, size: 0.85, color: 0xf2a65a },
  ].forEach((f) => {
    const mesh = makeFish(f.color, f.size);
    scene.add(mesh);
    riverFish.push({ ...f, mesh });
  });

  const forestFish = [];
  [
    { speed: 0.22, phase: 0.4, depth: 0.48, size: 0.8, color: 0xf2a65a },
    { speed: -0.17, phase: 2.4, depth: 0.66, size: 1, color: 0x6fb7d9 },
    { speed: 0.2, phase: 4.6, depth: 0.34, size: 0.7, color: 0xefc75e },
  ].forEach((f) => {
    const mesh = makeFish(f.color, f.size);
    scene.add(mesh);
    forestFish.push({ ...f, mesh });
  });

  // 水域の判定。川は常に通行不可、湖はボートがあれば通行可能。
  const LAKE_RX = LAKE.rx, LAKE_RZ = LAKE.rz, RIVER_HALF = 28, WATER_MARGIN = 8;
  const BRIDGE = { x: 716, z: 435, halfW: 92, halfD: 21 };
  function onBridge(pos) {
    return Math.abs(pos.x - BRIDGE.x) <= BRIDGE.halfW && Math.abs(pos.y - BRIDGE.z) <= BRIDGE.halfD;
  }
  function distToSegment(px, pz, a, b) {
    const dx = b.x - a.x, dz = b.z - a.z;
    const len2 = dx * dx + dz * dz || 1;
    const t = Math.max(0, Math.min(1, ((px - a.x) * dx + (pz - a.z) * dz) / len2));
    const cx = a.x + dx * t, cz = a.z + dz * t;
    return { dist: Math.hypot(px - cx, pz - cz), cx, cz };
  }
  function nearestRiver(px, pz) {
    let best = { dist: Infinity, cx: px, cz: pz };
    for (let i = 0; i < riverPoints.length - 1; i++) {
      const s = distToSegment(px, pz, riverPoints[i], riverPoints[i + 1]);
      if (s.dist < best.dist) best = s;
    }
    return best;
  }
  function isInLake(pos, margin = 0) {
    const dx = (pos.x - lakeX) / (LAKE_RX + margin);
    const dz = (pos.y - lakeZ) / (LAKE_RZ + margin);
    return dx * dx + dz * dz <= 1;
  }
  function isInRiver(pos, margin = 0) {
    // 橋の上は川の上でも歩いて渡れる。
    if (onBridge(pos)) return false;
    return nearestRiver(pos.x, pos.y).dist <= RIVER_HALF + margin;
  }
  function waterBlocked(pos) {
    if (isInRiver(pos, WATER_MARGIN)) return true;
    if (isInLake(pos, WATER_MARGIN)) return !hasBoat;
    return false;
  }
  function pushOutOfWater(pos) {
    const p = { x: pos.x, y: pos.y };
    for (let i = 0; i < 3; i++) {
      // 橋の南北のふちから川へ落ちそうになったら、橋の上へ押し戻す。
      const nearBridge = Math.abs(p.x - BRIDGE.x) <= BRIDGE.halfW + 2;
      const bridgeDz = p.y - BRIDGE.z;
      if (nearBridge && Math.abs(bridgeDz) > BRIDGE.halfD && Math.abs(bridgeDz) <= BRIDGE.halfD + 12) {
        p.y = BRIDGE.z + Math.sign(bridgeDz) * BRIDGE.halfD;
      }
      if (isInLake(p, WATER_MARGIN)) {
        const rx = LAKE_RX + WATER_MARGIN, rz = LAKE_RZ + WATER_MARGIN;
        const dx = (p.x - lakeX) / rx, dz = (p.y - lakeZ) / rz;
        const d = Math.hypot(dx, dz) || 1;
        p.x = lakeX + (dx / d) * rx * 1.02;
        p.y = lakeZ + (dz / d) * rz * 1.02;
      }
      const river = nearestRiver(p.x, p.y);
      const min = RIVER_HALF + WATER_MARGIN;
      if (!onBridge(p) && river.dist < min) {
        const nx = river.dist > 0.001 ? (p.x - river.cx) / river.dist : 1;
        const nz = river.dist > 0.001 ? (p.y - river.cz) / river.dist : 0;
        p.x = river.cx + nx * min * 1.02;
        p.y = river.cz + nz * min * 1.02;
      }
    }
    return p;
  }
  function noticeWater(pos, lake) {
    if (nowMs - waterNoticeAt < 3000) return;
    waterNoticeAt = nowMs;
    say(pos.x, pos.y - 30, lake && !hasBoat ? '湖には ボートが 必要だよ' : '川は 橋の 上を わたってね', 'pink');
  }
  // 釣りができる場所を、ボートの有無も含めて判定する
  function fishingSpotAt(pos, riding = false) {
    if (riding || isInLake(pos, WATER_MARGIN + 12)) return 'lake';
    if (isInRiver(pos, WATER_MARGIN + 22)) return 'river';
    return '';
  }

  // ボート（湖に入ったときだけ表示する）
  const boatGroup = new THREE.Group();
  const hull = ball(boatGroup, 3.4, 0xb5793f, 0, 0, 0); hull.scale.set(1.5, 0.5, 1);
  const inner = ball(boatGroup, 2.7, 0x8b5a2c, 0, 0.75, 0); inner.scale.set(1.4, 0.35, 0.9);
  rod(boatGroup, 0.16, 5, 0x8a5a32, 0, 3, 0);
  const sail = box(boatGroup, 2.4, 3, 0.16, 0xfff4dc, 1, 3.4, 0, { cast: false });
  sail.rotation.z = -0.25;
  boatGroup.scale.setScalar(1.4);
  boatGroup.visible = false;
  scene.add(boatGroup);

  // 雲（天気で色と枚数を変える）
  const clouds = [];
  [[0, 150, 1], [520, 190, 0.75], [1120, 130, 1.1], [1650, 175, 0.85],
    [260, 175, 0.9], [830, 160, 0.7], [1410, 185, 1]].forEach(([x, y, s]) => {
    const g = new THREE.Group();
    ball(g, 11 * s, 0xffffff, -12 * s, 0, 0, { cast: false });
    ball(g, 15 * s, 0xffffff, 0, 3 * s, 0, { cast: false });
    ball(g, 11 * s, 0xffffff, 14 * s, 0, 0, { cast: false });
    g.position.set(x, y, 120 + (x % 300));
    g.userData.speed = 7 + s * 4;
    scene.add(g);
    clouds.push(g);
  });

  // 天候演出: その日の天気に合わせて空・光・雲・降るものを切り替える。
  const WEATHER_VISUALS = {
    sunny: { sky: 0xcfeaf7, fog: 0xe2f0d8, sun: 0xffe6b8, sunPower: 1.7, hemi: 1.45, cloud: 0xffffff, clouds: 4 },
    cloudy: { sky: 0xd8dde0, fog: 0xdfe6dd, sun: 0xf2f0e5, sunPower: 1.05, hemi: 1.2, cloud: 0xd9dcd9, clouds: 6 },
    rain: { sky: 0x9db4c0, fog: 0xb6c6c6, sun: 0xc8d7e0, sunPower: 0.7, hemi: 0.95, cloud: 0xa9b5ba, clouds: 7 },
    snow: { sky: 0xdce9f3, fog: 0xeaf1f5, sun: 0xf3f7ff, sunPower: 0.85, hemi: 1.3, cloud: 0xf5f8fb, clouds: 6 },
  };
  let weatherKey = 'sunny';
  const WEATHER_AREA = { x: 430, z: 300 };
  const rainSeeds = Array.from({ length: 150 }, () => ({
    x: (Math.random() - 0.5) * WEATHER_AREA.x, y: 20 + Math.random() * 250,
    z: (Math.random() - 0.5) * WEATHER_AREA.z, speed: 150 + Math.random() * 110,
  }));
  const rainPositions = new Float32Array(rainSeeds.length * 6);
  const rainGeo = new THREE.BufferGeometry();
  rainGeo.setAttribute('position', new THREE.BufferAttribute(rainPositions, 3));
  const rainLines = new THREE.LineSegments(
    rainGeo, new THREE.LineBasicMaterial({ color: 0xd3efff, transparent: true, opacity: 0.6 })
  );
  rainLines.frustumCulled = false; rainLines.visible = false;
  scene.add(rainLines);

  const snowSeeds = Array.from({ length: 160 }, () => ({
    x: (Math.random() - 0.5) * WEATHER_AREA.x, y: 20 + Math.random() * 250,
    z: (Math.random() - 0.5) * WEATHER_AREA.z, speed: 24 + Math.random() * 26,
  }));
  const snowPositions = new Float32Array(snowSeeds.length * 3);
  const snowGeo = new THREE.BufferGeometry();
  snowGeo.setAttribute('position', new THREE.BufferAttribute(snowPositions, 3));
  const snowPoints = new THREE.Points(
    snowGeo, new THREE.PointsMaterial({ color: 0xffffff, size: 2.8, transparent: true, opacity: 0.95, depthWrite: false })
  );
  snowPoints.frustumCulled = false; snowPoints.visible = false;
  scene.add(snowPoints);

  function applyWeather(weather) {
    const key = WEATHER_VISUALS[weather && weather.key] ? weather.key : 'sunny';
    weatherKey = key;
    const v = WEATHER_VISUALS[key];
    scene.background.set(v.sky);
    scene.fog.color.set(v.fog);
    sun.color.set(v.sun);
    sun.intensity = v.sunPower;
    hemi.intensity = v.hemi;
    clouds.forEach((c, i) => {
      c.visible = i < v.clouds;
      c.traverse((o) => { if (o.isMesh) o.material.color.set(v.cloud); });
    });
    rainLines.visible = key === 'rain';
    snowPoints.visible = key === 'snow';
    canvas.dataset.weather = key;
  }

  function updateWeatherFx(dt) {
    if (rainLines.visible) {
      rainSeeds.forEach((d, i) => {
        d.y -= d.speed * dt;
        if (d.y < 2) { d.y = 250 + Math.random() * 40; d.x = (Math.random() - 0.5) * WEATHER_AREA.x; }
        const j = i * 6;
        rainPositions[j] = camCenter.x + d.x;
        rainPositions[j + 1] = d.y;
        rainPositions[j + 2] = camCenter.z + d.z;
        rainPositions[j + 3] = camCenter.x + d.x + 1.5;
        rainPositions[j + 4] = d.y - 8;
        rainPositions[j + 5] = camCenter.z + d.z;
      });
      rainGeo.attributes.position.needsUpdate = true;
    }
    if (snowPoints.visible) {
      snowSeeds.forEach((d, i) => {
        d.y -= d.speed * dt;
        d.x += Math.sin(nowMs / 900 + i) * dt * 12;
        if (d.y < 2) { d.y = 250 + Math.random() * 40; d.x = (Math.random() - 0.5) * WEATHER_AREA.x; }
        snowPositions[i * 3] = camCenter.x + d.x;
        snowPositions[i * 3 + 1] = d.y;
        snowPositions[i * 3 + 2] = camCenter.z + d.z;
      });
      snowGeo.attributes.position.needsUpdate = true;
    }
  }

  function makeCottage(tone) {
    const palettes = {
      home: [0xfff0cf, 0xd67a5b, 0x8b5a3b], taro: [0xf5e9c9, 0x74a06c, 0x8b5a3b],
      hana: [0xffe7ea, 0xcb7d97, 0x9b6374], barn: [0xf7e5c6, 0xc96a55, 0x8b5a3b],
      pond: [0xe5f2e2, 0x78a8a0, 0x5f857d], windmill: [0xf5ecd2, 0x8f9ec2, 0x6b6f8c],
      workshop: [0xffe9bd, 0xc4873f, 0x8a5a2c],
    };
    const [wall, roof, door] = palettes[tone] || palettes.home;
    const g = new THREE.Group();
    box(g, 16, 10, 13, wall, 0, 5, 0, { receive: true });
    const roofMesh = put(g, new THREE.ConeGeometry(12.5, 8, 4), mat(roof), 0, 13.6, 0);
    roofMesh.rotation.y = Math.PI / 4;
    box(g, 4, 7, 1, door, 0, 3.5, 6.7);
    ball(g, 0.35, 0xf6d475, 1.3, 3.6, 7.3);
    [-5, 5].forEach((wx) => box(g, 3.4, 3.4, 0.6, mat(0xffecb6, { emissive: 0xffd98a, emissiveIntensity: 0.6 }), wx, 6, 6.7));
    box(g, 2.2, 7, 2.2, 0xb87858, 5.4, 15.5, -2);
    const smoke = [];
    for (let i = 0; i < 3; i++) {
      const puff = ball(g, 1.5, mat(0xffffff, { transparent: true, opacity: 0.5 }), 5.4, 19 + i * 3, -2, { cast: false });
      smoke.push(puff);
    }
    g.userData.smoke = smoke;
    return g;
  }
  const cottages = [];
  HOUSES.forEach((h) => { const c = makeCottage(h.tone); c.position.set(h.x, 0, h.y); scene.add(c); cottages.push(c); });

  // ---------------------------------------------------------------- 動的な objects
  const player = {
    x: 480, y: 300, tx: 480, ty: 300, speed: 180, moving: false, facing: 'down',
    step: 0, blink: 0, blinkAt: 1.5, cheer: 0, wave: 0,
  };
  let interactables = [];
  let selected = null;
  let lastTs = 0;
  let raf = 0;
  let nowMs = 0;
  const anim = new Map();
  const bubbles = [];
  const particles = [];
  const groups = new Map();
  const labels = new Map();
  const pickables = [];
  const keys = new Set();
  let keyWalking = false;
  let workshopBuilt = false;
  let areaListener = null;
  let workshopListener = null;
  let houseListener = null;
  let currentArea = null;
  let scenery = [];
  let hasBoat = false;
  let followBond = FOLLOW_BOND_FALLBACK;
  let waterNoticeAt = 0;
  let fishingAnim = 0;
  let currentFishingSpot = '';

  // 主人公だけ少し頭の大きい「ちび少年」にする。目はまばたきできるグループにまとめる。
  function makeHero(shirt) {
    const g = new THREE.Group();
    const skin = 0xffd9b3, hairColor = 0x6b4226;
    const armL = new THREE.Group(), armR = new THREE.Group(), legL = new THREE.Group(), legR = new THREE.Group();

    legL.position.set(-0.75, 1.25, 0); legR.position.set(0.75, 1.25, 0);
    [legL, legR].forEach((leg) => {
      rod(leg, 0.5, 1.9, 0x40527a, 0, -0.85, 0);
      box(leg, 1.3, 0.5, 1.7, 0x4a3324, 0, -1.75, 0.25);
    });
    g.add(legL, legR);

    rod(g, 1.7, 2.6, shirt, 0, 2.5, 0);
    ball(g, 0.42, 0xffffff, 0, 3.65, 1.25, { cast: false });

    armL.position.set(-1.85, 3.35, 0); armR.position.set(1.85, 3.35, 0);
    [armL, armR].forEach((arm) => {
      rod(arm, 0.42, 2, skin, 0, -0.9, 0);
      ball(arm, 0.45, skin, 0, -1.85, 0);
    });
    g.add(armL, armR);

    ball(g, 2.15, skin, 0, 5.5, 0.1);
    ball(g, 0.42, skin, -2.05, 5.4, 0); ball(g, 0.42, skin, 2.05, 5.4, 0);
    // 頭全体を覆う丸い帽子＋ふさふさの前髪。はげて見えないように生え際を広く取る。
    const cap = ball(g, 2.25, hairColor, 0, 6.15, -0.35, { cast: false }); cap.scale.set(1, 0.78, 1);
    [-1.8, -0.9, 0, 0.9, 1.8].forEach((x, i) => {
      const bang = ball(g, 0.8, hairColor, x, i === 2 ? 6.35 : 6.45, 1.9, { cast: false });
      bang.scale.set(1, 0.75, 0.6);
    });
    [-2.0, 2.0].forEach((x) => {
      const side = ball(g, 0.6, hairColor, x, 5.55, 0.7, { cast: false });
      side.scale.y = 1.35;
    });
    [[-1.1, -0.5], [0.2, 0.1], [1.3, 0.5]].forEach(([x, tilt]) => {
      const spike = cone(g, 0.45, 1.3, hairColor, x, 7.55, -0.2, { cast: false });
      spike.rotation.z = tilt;
    });

    function eye(x) {
      const e = new THREE.Group();
      e.position.set(x, 5.55, 2.15);
      ball(e, 0.42, 0xffffff, 0, 0, 0, { cast: false });
      ball(e, 0.27, 0x2d3439, 0, -0.05, 0.28, { cast: false });
      ball(e, 0.1, 0xffffff, -0.1, 0.12, 0.48, { cast: false });
      return e;
    }
    const eyeL = eye(-0.78), eyeR = eye(0.78);
    g.add(eyeL, eyeR);
    const blushL = ball(g, 0.3, 0xff9aa5, -1.4, 5.05, 2.0, { cast: false });
    const blushR = ball(g, 0.3, 0xff9aa5, 1.4, 5.05, 2.0, { cast: false });
    blushL.scale.y = 0.55; blushR.scale.y = 0.55;
    const smile = box(g, 0.5, 0.12, 0.12, 0xb85c5c, 0, 4.95, 2.35, { cast: false });
    return { g, armL, armR, legL, legR, eyeL, eyeR, smile, tool: null };
  }

  // 女性の働き手は 長い髪・リボン・スカートのある かわいらしい ちびキャラにする。
  function makeFemalePerson(key, shirt, withTool) {
    const g = new THREE.Group();
    const skin = 0xffdcc0;
    const hairColor = FEMALE_HAIR[key] || 0xc46a4b;
    const skirtColor = key === 'hana' ? 0xf6a7c0 : 0x8898d8;
    const ribbonColor = key === 'hana' ? 0xff7fa6 : 0xf4c34e;
    const armL = new THREE.Group(), armR = new THREE.Group();
    const legL = new THREE.Group(), legR = new THREE.Group();

    legL.position.set(-0.62, 1.45, 0); legR.position.set(0.62, 1.45, 0);
    [legL, legR].forEach((leg) => {
      rod(leg, 0.4, 2, 0xffe7cf, 0, -0.9, 0);
      box(leg, 1.05, 0.5, 1.45, 0x885638, 0, -1.85, 0.25);
    });
    g.add(legL, legR);
    const skirt = put(g, new THREE.CylinderGeometry(1.75, 2.45, 2.3, 14), mat(skirtColor), 0, 2.3, 0);
    skirt.scale.z = 0.92;
    rod(g, 1.35, 2.5, shirt, 0, 3.55, 0);
    box(g, 1.65, 1.7, 0.3, mat(0xfff4e2), 0, 3.25, 1.18, { cast: false });
    rod(g, 1.45, 0.34, ribbonColor, 0, 2.42, 0);

    armL.position.set(-1.6, 4.05, 0); armR.position.set(1.6, 4.05, 0);
    [armL, armR].forEach((arm) => {
      ball(arm, 0.6, shirt, 0, -0.15, 0, { cast: false });
      rod(arm, 0.36, 2, skin, 0, -1.05, 0);
      ball(arm, 0.42, skin, 0, -2.05, 0);
    });
    g.add(armL, armR);

    // 顔より一回り大きい髪の塊で「はげていない」ことがひと目で分かるようにする。
    ball(g, 1.45, skin, 0, 5.35, 0.1);
    const backHair = ball(g, 1.8, hairColor, 0, 5.4, -0.55, { cast: false });
    backHair.scale.set(1.08, 1.25, 0.95);
    const cap = ball(g, 1.72, hairColor, 0, 6.05, -0.18, { cast: false });
    cap.scale.set(1.05, 0.9, 1.05);
    [-1.6, 1.6].forEach((x) => {
      const lock = ball(g, 0.72, hairColor, x, 4.85, 0.45, { cast: false });
      lock.scale.set(0.82, 2.2, 0.85);
      const tail = ball(g, 0.95, hairColor, x * 1.12, 5.5, -0.75, { cast: false });
      tail.scale.set(0.95, 1.25, 0.9);
      const tie = ball(g, 0.42, ribbonColor, x * 1.02, 6.15, -0.3, { cast: false });
      tie.scale.set(1.1, 0.7, 0.8);
    });
    [-1.15, -0.4, 0.4, 1.15].forEach((x, i) => {
      const bang = ball(g, 0.7, hairColor, x, 6.0 - (i % 2) * 0.25, 1.28, { cast: false });
      bang.scale.set(1, 0.78, 0.72);
    });
    if (key === 'hana') {
      // 花の髪飾り（はなさんだけ）
      for (let i = 0; i < 5; i++) {
        const a = i * Math.PI * 2 / 5;
        ball(g, 0.32, 0xffa8c0, 2.0 + Math.cos(a) * 0.45, 6.35 + Math.sin(a) * 0.45, 0.55, { cast: false });
      }
      ball(g, 0.22, 0xffe27a, 2.0, 6.35, 0.82, { cast: false });
    } else {
      const bowL = ball(g, 0.45, ribbonColor, -2.05, 6.15, 0.2, { cast: false });
      bowL.scale.set(1.3, 0.75, 0.6);
      const bowR = ball(g, 0.45, ribbonColor, 2.05, 6.15, 0.2, { cast: false });
      bowR.scale.set(1.3, 0.75, 0.6);
      ball(g, 0.24, 0xfff0b8, 0, 6.2, 0.35, { cast: false });
    }

    function eye(x) {
      const e = new THREE.Group();
      e.position.set(x, 5.3, 1.45);
      ball(e, 0.46, 0xffffff, 0, 0, 0, { cast: false });
      ball(e, 0.31, 0x3a3a49, 0, -0.03, 0.3, { cast: false });
      ball(e, 0.13, 0xffffff, -0.11, 0.12, 0.52, { cast: false });
      box(e, 0.62, 0.1, 0.1, 0x5b3b2e, 0, 0.46, 0.12, { cast: false });
      return e;
    }
    const eyeL = eye(-0.66), eyeR = eye(0.66);
    g.add(eyeL, eyeR);
    const blushL = ball(g, 0.33, 0xff9aa5, -1.1, 4.85, 1.3, { cast: false });
    const blushR = ball(g, 0.33, 0xff9aa5, 1.1, 4.85, 1.3, { cast: false });
    blushL.scale.set(1, 0.5, 0.5); blushR.scale.set(1, 0.5, 0.5);
    const smile = box(g, 0.52, 0.14, 0.12, 0xb85c5c, 0, 4.72, 1.55, { cast: false });

    let tool = null;
    if (withTool) {
      tool = new THREE.Group();
      rod(tool, 0.22, 3.2, 0x8a5a32, 0, -1.4, 0);
      box(tool, 2.4, 0.6, 0.6, 0xa9b2b8, 0.5, -2.9, 0);
      tool.position.set(0, -2.1, 0.4);
      armR.add(tool);
    }
    return { g, armL, armR, legL, legR, eyeL, eyeR, smile, tool };
  }

  function makePerson(shirt, hatKey = null, withTool = false, hero = false) {
    if (hero) return makeHero(shirt);
    if (FEMALE_WORKERS.has(hatKey)) return makeFemalePerson(hatKey, shirt, withTool);
    const g = new THREE.Group();
    const armL = new THREE.Group(), armR = new THREE.Group(), legL = new THREE.Group(), legR = new THREE.Group();
    rod(g, 1.5, 3.2, shirt, 0, 2.6, 0);
    ball(g, 1.5, 0xffd8b0, 0, 4.7, 0);
    const hair = ball(g, 1.55, hatKey ? HAT_COLORS[hatKey] || 0x6b3f1d : 0x6b3f1d, 0, 5.05, -0.15);
    hair.scale.y = 0.7;
    const eyeL = ball(g, 0.19, 0x333333, -0.55, 4.75, 1.35, { cast: false });
    const eyeR = ball(g, 0.19, 0x333333, 0.55, 4.75, 1.35, { cast: false });
    const smile = box(g, 0.9, 0.14, 0.12, 0xa45c4c, 0, 4.35, 1.42, { cast: false });
    armL.position.set(-1.6, 3.9, 0); armR.position.set(1.6, 3.9, 0);
    rod(armL, 0.42, 2.4, 0xffd8b0, 0, -1.1, 0);
    rod(armR, 0.42, 2.4, 0xffd8b0, 0, -1.1, 0);
    g.add(armL, armR);
    legL.position.set(-0.7, 1.3, 0); legR.position.set(0.7, 1.3, 0);
    rod(legL, 0.55, 2.4, 0x3f4e5f, 0, -1.1, 0);
    rod(legR, 0.55, 2.4, 0x3f4e5f, 0, -1.1, 0);
    box(legL, 1.3, 0.6, 1.8, 0x5a3a22, 0, -2.1, 0.3);
    box(legR, 1.3, 0.6, 1.8, 0x5a3a22, 0, -2.1, 0.3);
    g.add(legL, legR);
    if (hatKey) {
      const brim = rod(g, 1.8, 0.25, HAT_COLORS[hatKey] || 0xe8c46b, 0, 5.5, 0);
      brim.castShadow = false;
      ball(g, 1.1, HAT_COLORS[hatKey] || 0xe8c46b, 0, 5.75, 0);
    }
    let tool = null;
    if (withTool) {
      tool = new THREE.Group();
      rod(tool, 0.22, 3.2, 0x8a5a32, 0, -1.4, 0);
      box(tool, 2.4, 0.6, 0.6, 0xa9b2b8, 0.5, -2.9, 0);
      tool.position.set(0, -2.1, 0.4);
      armR.add(tool);
    }
    return { g, armL, armR, legL, legR, eyeL, eyeR, smile, tool };
  }

  function makeAnimal(kind) {
    const g = new THREE.Group();
    const parts = {};
    if (kind === 'chicken') {
      const body = ball(g, 1.5, 0xfff8e8, 0, 2, 0); parts.body = body; body.scale.set(1.15, 0.95, 1);
      parts.headPivot = new THREE.Group(); parts.headPivot.position.set(0, 2.9, 1.1); g.add(parts.headPivot);
      ball(parts.headPivot, 1, 0xfff8e8, 0, 0, 0);
      ball(parts.headPivot, 0.45, 0xe95b5b, -0.3, 1, 0);
      ball(parts.headPivot, 0.45, 0xe95b5b, 0.3, 1, 0);
      const beak = cone(parts.headPivot, 0.42, 1.1, 0xf0a83a, 0, -0.1, 1.1); beak.rotation.x = Math.PI / 2;
      ball(parts.headPivot, 0.15, 0x333333, -0.42, 0.15, 0.88, { cast: false });
      ball(parts.headPivot, 0.15, 0x333333, 0.42, 0.15, 0.88, { cast: false });
      cone(g, 0.9, 2.4, 0xf3e6c9, 0, 3, -1.7).rotation.x = -0.5;
      rod(g, 0.16, 1.6, 0xd99b3c, -0.6, 0.7, 0); rod(g, 0.16, 1.6, 0xd99b3c, 0.6, 0.7, 0);
    } else if (kind === 'rabbit') {
      const body = ball(g, 1.5, 0xf7f7f0, 0, 2, -0.2); parts.body = body; body.scale.set(1, 0.9, 1.15);
      ball(g, 1.15, 0xf7f7f0, 0, 3.2, 1.1);
      parts.earL = new THREE.Group(); parts.earR = new THREE.Group();
      parts.earL.position.set(-0.55, 4, 0.9); parts.earR.position.set(0.55, 4, 0.9);
      g.add(parts.earL, parts.earR);
      const earA = ball(parts.earL, 0.55, 0xf7f7f0, 0, 1.5, 0); earA.scale.set(0.7, 2.1, 0.5);
      const earB = ball(parts.earR, 0.55, 0xf7f7f0, 0, 1.5, 0); earB.scale.set(0.7, 2.1, 0.5);
      const innerA = ball(parts.earL, 0.28, 0xf6b8c2, 0, 1.5, 0.25); innerA.scale.set(0.6, 1.8, 0.4);
      const innerB = ball(parts.earR, 0.28, 0xf6b8c2, 0, 1.5, 0.25); innerB.scale.set(0.6, 1.8, 0.4);
      ball(parts.body, 1.5, 0xf7f7f0, 0, 0, -1.4);
      ball(g, 0.15, 0x333333, -0.4, 3.35, 2, { cast: false });
      ball(g, 0.15, 0x333333, 0.4, 3.35, 2, { cast: false });
      ball(g, 0.2, 0xe88aa0, 0, 3, 2.15, { cast: false });
    } else if (kind === 'yellow_bird' || kind === 'chocobo') {
      // チョコボ: ふわふわ黄色い大きな鳥。長い足とくちばしが特徴
      const body = ball(g, 2.0, 0xffd84a, 0, 3.2, -0.2); parts.body = body; body.scale.set(1.05, 0.95, 1.2);
      ball(g, 1.3, 0xffe36a, 0, 3.6, 0.8).scale.set(1, 0.9, 1);
      // しっぽ羽
      parts.tail = new THREE.Group(); parts.tail.position.set(0, 3.6, -1.8); g.add(parts.tail);
      [[-0.7, 0.4, -0.8, -0.35], [0, 0.7, -1.1, 0], [0.7, 0.4, -0.8, 0.35]].forEach(([x, y, z, rot]) => {
        const f = cone(parts.tail, 0.55, 2.2, 0xffb830, x, y, z); f.rotation.x = -0.8; f.rotation.z = rot;
      });
      // 長い首と頭
      parts.headPivot = new THREE.Group(); parts.headPivot.position.set(0, 4.6, 0.9); g.add(parts.headPivot);
      rod(parts.headPivot, 0.45, 2.2, 0xffd84a, 0, 1.0, 0);
      ball(parts.headPivot, 1.05, 0xffe36a, 0, 2.2, 0.2);
      // くちばし
      const beakTop = cone(parts.headPivot, 0.42, 1.6, 0xffa726, 0, 2.0, 1.2); beakTop.rotation.x = Math.PI / 2;
      const beakBot = cone(parts.headPivot, 0.3, 1.1, 0xff9800, 0, 1.75, 1.0); beakBot.rotation.x = Math.PI / 2;
      // 目
      ball(parts.headPivot, 0.22, 0x2f6fd6, -0.55, 2.45, 0.9, { cast: false });
      ball(parts.headPivot, 0.22, 0x2f6fd6, 0.55, 2.45, 0.9, { cast: false });
      ball(parts.headPivot, 0.1, 0xffffff, -0.62, 2.55, 1.05, { cast: false });
      ball(parts.headPivot, 0.1, 0xffffff, 0.48, 2.55, 1.05, { cast: false });
      // 頭の赤い羽（トサカ）
      [[-0.35, 0.6, 0.1, -0.4], [0, 0.8, -0.1, 0], [0.35, 0.6, 0.1, 0.4]].forEach(([x, y, z, rot]) => {
        const crest = cone(parts.headPivot, 0.28, 1.3, 0xff6b5a, x, 3.1 + y * 0.2, z); crest.rotation.z = rot; crest.rotation.x = -0.3;
      });
      // 翼
      const wingL = ball(g, 1.1, 0xffcc33, -1.7, 3.2, 0); wingL.scale.set(0.45, 0.85, 1.2); wingL.rotation.z = 0.35;
      const wingR = ball(g, 1.1, 0xffcc33, 1.7, 3.2, 0); wingR.scale.set(0.45, 0.85, 1.2); wingR.rotation.z = -0.35;
      parts.wingL = wingL; parts.wingR = wingR;
      // 長い足
      [-0.7, 0.7].forEach((x) => {
        rod(g, 0.2, 2.8, 0xf39a2d, x, 1.3, 0.2);
        rod(g, 0.18, 1.0, 0xf39a2d, x - 0.25, 0.15, 0.55).rotation.z = 0.35;
        rod(g, 0.18, 1.0, 0xf39a2d, x + 0.25, 0.15, 0.55).rotation.z = -0.35;
        rod(g, 0.18, 0.9, 0xf39a2d, x, 0.15, -0.15).rotation.x = -0.35;
      });
    } else {
      const body = box(g, 4.4, 2.8, 2.6, 0xfffdf5, 0, 2.6, 0, { receive: true }); parts.body = body;
      ball(g, 0.85, 0x6d5542, -1.2, 3.5, 1.34); ball(g, 0.7, 0x6d5542, 1.2, 1.9, 1.34);
      parts.headPivot = new THREE.Group(); parts.headPivot.position.set(0, 3.6, 1.7); g.add(parts.headPivot);
      ball(parts.headPivot, 1.35, 0xfffdf5, 0, 0, 0);
      ball(parts.headPivot, 1.1, 0xf2b8b8, 0, -0.5, 1.1);
      ball(parts.headPivot, 0.13, 0x333333, -0.55, 0.3, 1.12, { cast: false });
      ball(parts.headPivot, 0.13, 0x333333, 0.55, 0.3, 1.12, { cast: false });
      cone(parts.headPivot, 0.3, 0.8, 0xe9d7bd, -0.9, 1.1, 0);
      cone(parts.headPivot, 0.3, 0.8, 0xe9d7bd, 0.9, 1.1, 0);
      parts.tail = new THREE.Group(); parts.tail.position.set(0, 3.2, -1.5); g.add(parts.tail);
      rod(parts.tail, 0.16, 1.8, 0xcbb493, 0, -0.7, 0);
      ball(parts.tail, 0.42, 0x6d5542, 0, -1.6, 0);
      [-1.5, 1.5].forEach((lx) => [-0.85, 0.85].forEach((lz) => rod(g, 0.35, 2.4, 0xeee7d5, lx, 1.1, lz)));
    }
    return { g, parts };
  }

  // 採集スポットは「ひと目で素材が分かる」ように大きめのジオラマにする。
  // 子どもの最初の Mesh をクリック判定の台座に使うため、必ず先に追加する。
  function makeGather(key) {
    const g = new THREE.Group();
    const baseColor = key === 'coal_mine' ? 0x77706a : key === 'iron_mine' ? 0x99a39b : key === 'quarry' ? 0xc3c9bb : 0xa9c58d;
    put(g, new THREE.CylinderGeometry(10.5, 11.5, 2.6, 14), mat(baseColor), 0, 1.3, 0, { receive: true });

    if (key === 'forest') {
      // 木材: 切り株と、積み上げた丸太（年輪付き）と斧
      const stump = put(g, new THREE.CylinderGeometry(3.4, 3.8, 4.6, 12), mat(0x9b6a3d), -3.6, 4.6, -1.8);
      ring(g, 2.6, 0xe0b87e, -3.6, 7, -1.8, 0.35).rotation.x = Math.PI / 2;
      [[2.6, 4.3, -1.2], [2.6, 7.2, -1.2], [2.6, 5.7, 2.2]].forEach(([x, y, z], i) => {
        const log = put(g, new THREE.CylinderGeometry(1.85, 1.85, 8.5, 12), mat(0xb9834e), x, y, z);
        log.rotation.z = Math.PI / 2;
        log.rotation.y = i * 0.3;
        const end = put(g, new THREE.CylinderGeometry(1.75, 1.75, 0.3, 12), mat(0xe8c28b), x + 4.3, y, z);
        end.rotation.z = Math.PI / 2; end.rotation.y = i * 0.3;
      });
      const axe = new THREE.Group();
      rod(axe, 0.3, 7, 0x8a5a32, 0, 3.5, 0);
      box(axe, 2.6, 2, 0.7, 0xaeb8bd, 0.9, 7, 0);
      axe.position.set(-6.8, 2.6, 3.4); axe.rotation.z = -0.5;
      g.add(axe);
      stump.castShadow = true;
    } else if (key === 'quarry') {
      // 石: 明るい灰色の大きな岩を積む。削れた面を白くして石材だと分かるようにする
      [[-2.4, 4.4, -1, 4.6], [3.6, 3.6, 1.4, 3.2], [0.6, 8.2, -2.2, 2.7]].forEach(([x, y, z, r]) => {
        const rock = put(g, new THREE.DodecahedronGeometry(r, 0), mat(0xaab5ac, { flatShading: true }), x, y, z);
        rock.rotation.set(0.3 + x * 0.1, y * 0.2, 0.2);
      });
      ball(g, 1.1, 0xe3e9e0, -4.4, 6.4, 2.4, { cast: false });
      ball(g, 0.8, 0xe3e9e0, 4.8, 5.8, -1.6, { cast: false });
      rod(g, 0.32, 7, 0x8a5a32, -7, 4, 1);
    } else if (key === 'coal_mine') {
      // 石炭: 黒い塊と坑口。道具がなくても「黒い」と一目で分かる
      put(g, new THREE.BoxGeometry(7, 5.5, 3), mat(0x2f2d2e), -1.4, 4, -4.4);
      ball(g, 1.5, 0x141416, -1.4, 5.4, -2.7, { cast: false });
      [[-3.2, 3.2, 2.4, 3.1], [2.6, 3.6, 1.4, 3.5], [0.4, 6.6, 1.6, 2.3], [5.4, 2.8, -1.2, 2.2]].forEach(([x, y, z, r]) => {
        const lump = put(g, new THREE.DodecahedronGeometry(r, 0), mat(0x3c393a, { flatShading: true }), x, y, z);
        lump.rotation.set(x * 0.2, y * 0.3, z * 0.2);
      });
      const pick = new THREE.Group();
      rod(pick, 0.3, 8, 0x8a5a32, 0, 4, 0);
      box(pick, 4.4, 0.7, 0.7, 0x9aa3a8, 0, 8, 0);
      pick.position.set(-7.4, 2.6, 3); pick.rotation.z = -0.45;
      g.add(pick);
    } else {
      // 鉄: 金属光沢のある鉱石。茶色いサビとキラキラで石・石炭と区別する
      [[-2.6, 4.2, -1.2, 3.8], [3.4, 3.8, 1.8, 3.2], [0.8, 7.6, -1.8, 2.5]].forEach(([x, y, z, r]) => {
        const rock = put(g, new THREE.DodecahedronGeometry(r, 0), mat(0x6f7d84, { flatShading: true, emissive: 0x1b2429 }), x, y, z);
        rock.rotation.set(0.4 + x * 0.1, y * 0.15, 0.3);
      });
      [[-4.6, 6, 1.6], [1.8, 6.6, 2.8], [4.8, 5.4, -0.6], [-0.4, 9, 0.4]].forEach(([x, y, z]) => {
        const crystal = box(g, 1.7, 2.4, 1.7, mat(0xe0b36a, { emissive: 0x5a3510 }), x, y, z);
        crystal.rotation.set(0.4, 0.7, 0.3);
      });
      const hammer = new THREE.Group();
      rod(hammer, 0.3, 6.5, 0x8a5a32, 0, 3.2, 0);
      box(hammer, 3, 1.1, 1.1, 0xc0c8cc, 0.6, 6.4, 0);
      hammer.position.set(-7, 2.8, 2.6); hammer.rotation.z = -0.5;
      g.add(hammer);
    }
    const glow = ring(g, 8.6, 0xffd766, 0, 1.2, 0, 0.45);
    glow.visible = false;
    g.userData.glow = glow;
    g.scale.setScalar(1.5);
    return g;
  }

  function makeCrop(cropKey, ready) {
    const g = new THREE.Group();
    const color = CROP_COLORS[cropKey] || 0x9fd06d;
    for (let i = 0; i < 3; i++) {
      const x = (i - 1) * 5;
      rod(g, 0.35, 5, 0x5f9a58, x, 2.5, 0);
      ball(g, 1.5, color, x, 5.2, 0).scale.set(1, 0.85, 1);
      if (cropKey === 'sunflower') {
        ball(g, 0.9, 0x8b5a2c, x, 5.3, 1);
        const petals = ring(g, 1.9, 0xf3c744, x, 5.3, 1, 0.45);
        petals.rotation.x = 0;
      }
    }
    if (ready) {
      const halo = ring(g, 6, 0xffe08a, 0, 0.8, 0, 0.3);
      halo.userData.ready = true;
    }
    return g;
  }

  function makeCottageSign(name) {
    const n = document.createElement('div');
    n.className = 'farm-label house-label';
    n.textContent = name;
    overlay.appendChild(n);
    return n;
  }

  function ensureGroup(it) {
    if (groups.has(it.id)) return groups.get(it.id);
    let g;
    let pick = null;
    if (it.type === 'plot') {
      g = new THREE.Group();
      box(g, 84, 3, 64, 0xd8b07a, 0, 1.5, 0, { receive: true });
      box(g, 72, 1, 52, 0xc79a64, 0, 3.2, 0, { cast: false });
      pick = g.children[0];
    } else if (it.type === 'gather') {
      g = makeGather(it.gather.key);
      pick = g.children[0];
    } else if (it.type === 'fishing') {
      // 釣り場の小さな木道と竿。クリックすると近づいて操作パネルが開く。
      g = new THREE.Group();
      box(g, 26, 2, 22, 0xb98d5c, 0, 1.6, 0, { receive: true });
      rod(g, 0.35, 11, 0x8b5a2c, 8, 7, -4);
      const float = ball(g, 1.1, 0xff7d6b, 12, 2.6, -8, { cast: false });
      g.userData.float = float;
      pick = g.children[0];
    } else if (it.type === 'animal') {
      g = makeAnimal(it.animal.key).g;
      g.scale.setScalar(CHAR_SCALE);
      pick = g.children[0];
    } else if (it.type === 'visitor') {
      g = makeAnimal(it.visitor.key).g;
      g.scale.setScalar(CHAR_SCALE * 1.08);
      const heart = ball(g, 0.55, 0xff91a8, 0, 7.4, 0, { cast: false });
      g.userData.heart = heart;
      pick = g.children[0];
    } else if (it.type === 'worker') {
      const person = makePerson(SHIRTS[it.worker.key] || 0x78a77b, it.worker.key, true);
      g = person.g;
      g.scale.setScalar(CHAR_SCALE);
      g.userData.person = person;
      pick = g.children[0];
    } else if (it.type === 'house') {
      // 家そのものは静的オブジェクトとして描画しているので、当たり判定とラベルだけを持つ
      g = new THREE.Group();
      const idx = HOUSES.findIndex((h) => h.key === it.house.key);
      pick = idx >= 0 ? cottages[idx].children[0] : null;
    } else if (it.type === 'workshop') {
      g = new THREE.Group();
      g.userData.base = new THREE.Group();
      g.userData.built = makeCottage('workshop');
      g.userData.built.visible = false;
      flatPatch(g.userData.base, 100, 86, 0xf2e5c9, 0, 0, 10, 1.2);
      box(g.userData.base, 3, 8, 3, 0xa97948, -46, 4, -34);
      box(g.userData.base, 3, 8, 3, 0xa97948, 46, 4, -34);
      box(g.userData.base, 3, 8, 3, 0xa97948, -46, 4, 34);
      box(g.userData.base, 3, 8, 3, 0xa97948, 46, 4, 34);
      g.add(g.userData.base, g.userData.built);
      pick = g.userData.base.children[0];
    }
    if (!g) return null;
    g.position.set(it.x, 0, it.y);
    scene.add(g);
    if (pick) { pick.userData.itemId = it.id; }
    g.userData.pick = pick;
    groups.set(it.id, g);
    if (!labels.has(it.id)) {
      const n = document.createElement('div');
      n.className = 'farm-label';
      if (it.type === 'house') n.className += ' house-label';
      if (it.type === 'fishing') n.className += ' fishing-label';
      if (it.type === 'animal') n.className += ' animal-label';
      if (it.type === 'visitor') n.className += ' visitor-label';
      if (it.type === 'worker') n.className += ' worker-label';
      n.textContent = '';
      overlay.appendChild(n);
      labels.set(it.id, n);
    }
    return g;
  }

  function syncDynamic() {
    pickables.length = 0;
    const ids = new Set(interactables.map((it) => it.id));
    groups.forEach((g, id) => {
      if (!ids.has(id) && !id.startsWith('building-')) {
        scene.remove(g);
        groups.delete(id);
        const n = labels.get(id);
        if (n) { n.remove(); labels.delete(id); }
      }
    });
    interactables.forEach((it) => {
      const g = ensureGroup(it);
      if (!g) return;
      const a = anim.get(it.id) || { phase: 0 };
      if (it.type === 'plot') {
        const sig = `${it.plot.crop || '-'}:${it.plot.ready ? 1 : 0}`;
        if (g.userData.cropSig !== sig) {
          if (g.userData.cropGroup) g.remove(g.userData.cropGroup);
          g.userData.cropGroup = it.plot.crop ? makeCrop(it.plot.crop, it.plot.ready) : null;
          if (g.userData.cropGroup) g.add(g.userData.cropGroup);
          g.userData.cropSig = sig;
        }
        if (g.userData.cropGroup) g.userData.cropGroup.rotation.z = Math.sin(nowMs / 520 + a.phase) * 0.035;
      } else if (it.type === 'gather') {
        if (g.userData.glow) g.userData.glow.visible = !!it.gather.ready && !it.gather.locked;
      } else if (it.type === 'animal' || it.type === 'worker' || it.type === 'visitor') {
        const label = labels.get(it.id);
        if (label) {
          const name = it.type === 'visitor' ? `${it.visitor.nickname} ${it.visitor.bond || 0}/10`
            : it.type === 'animal' ? (it.animal.nickname || it.animal.name) : it.worker.name;
          const following = (it.type === 'animal' && it.animal?.can_follow)
            || (it.type === 'visitor' && it.visitor?.can_follow);
          const mark = it.type === 'visitor' ? (it.visitor.can_invite ? '💛' : following ? '🐾' : '')
            : it.type === 'animal' ? (following ? '🐾' : it.animal.ready ? it.animal.product_emoji || '✨' : '')
              : (it.worker.ready ? '✨' : '');
          label.textContent = `${name}${mark ? ' ' + mark : ''}`;
          label.classList.toggle('ready', !!it.visitor?.can_invite || !!it.animal?.ready || !!it.worker?.ready);
        }
      } else if (it.type === 'fishing') {
        const label = labels.get(it.id);
        if (label) label.textContent = it.title;
        if (g.userData.float) g.userData.float.position.y = 2.6 + Math.sin(nowMs / 380 + a.phase) * 0.5;
      } else if (it.type === 'house') {
        const label = labels.get(it.id);
        if (label) label.textContent = it.house.name;
      } else if (it.type === 'workshop') {
        g.userData.base.visible = !workshopBuilt;
        g.userData.built.visible = workshopBuilt;
        const label = labels.get(it.id);
        if (label) label.textContent = workshopBuilt ? '🔧 道具工房' : '🚧 工房 予定地';
      }
      if (g.userData.pick) pickables.push(g.userData.pick);
    });
    scenery.forEach((b, i) => {
      const id = `building-${b.key}-${i}`;
      if (!groups.has(id)) {
        const g = makeCottage(['barn', 'pond', 'windmill', 'barn'][i % 4]);
        const spot = BUILDING_SPOTS[i % BUILDING_SPOTS.length];
        g.position.set(spot[0], 0, spot[1]);
        g.scale.setScalar(0.9);
        scene.add(g);
        groups.set(id, g);
      }
    });
    groups.forEach((g, id) => {
      if (id.startsWith('building-') && !scenery.some((b, i) => `building-${b.key}-${i}` === id)) {
        scene.remove(g); groups.delete(id);
      }
    });
  }

  // ---------------------------------------------------------------- データと判定
  function clampToWorld(pos) {
    const p = { x: Math.max(12, Math.min(WORLD.w - 12, pos.x)), y: Math.max(12, Math.min(WORLD.h - 12, pos.y)) };
    if (!waterBlocked(p)) return p;
    noticeWater(p, isInLake(p, WATER_MARGIN) && !isInRiver(p, WATER_MARGIN));
    return pushOutOfWater(p);
  }
  function areaAt(pos) {
    for (let i = ZONES.length - 1; i >= 0; i--) {
      const z = ZONES[i];
      if (pos.x >= z.x && pos.x <= z.x + z.w && pos.y >= z.y && pos.y <= z.y + z.h) return z.key;
    }
    return 'plaza';
  }
  function refreshArea() {
    const next = areaAt(player);
    if (next !== currentArea) { currentArea = next; if (areaListener) areaListener(next); }
  }
  function dist(a, b) { return Math.hypot(a.x - b.x, a.y - b.y); }
  // なかよし度が 高い どうぶつは 主人公の うしろについてくる。
  function followTarget(slot) {
    const back = 64 + Math.floor(slot / 4) * 24;
    const side = [0, -32, 32, -54, 54][slot % 5];
    let x = player.x, y = player.y;
    if (player.facing === 'right') { x -= back; y += side; }
    else if (player.facing === 'left') { x += back; y -= side; }
    else if (player.facing === 'up') { y += back; x += side; }
    else { y -= back; x -= side; }
    return pushOutOfWater({
      x: Math.max(30, Math.min(WORLD.w - 30, x)),
      y: Math.max(30, Math.min(WORLD.h - 30, y)),
    });
  }

  function itemPos(it) {
    const a = anim.get(it.id);
    if (!a) return { x: it.x, y: it.y };
    if (it.type === 'animal' || it.type === 'visitor') {
      const hop = a.happy > 0 ? Math.abs(Math.sin((1.4 - a.happy) * 12)) * 5 : 0;
      if (a.following && a.fx != null) {
        return { x: a.fx, y: a.fy + Math.sin(nowMs / 350 + a.phase) * 2 - hop };
      }
      return { x: it.x + a.ox, y: it.y + a.oy + Math.sin(nowMs / 350 + a.phase) * 2 - hop };
    }
    if (it.type === 'worker') return { x: it.x + a.ox, y: it.y + a.oy };
    if (it.type === 'gather') return { x: it.x, y: it.y + (a.oy || 0) };
    return { x: it.x, y: it.y };
  }

  // 好物を優先しつつ、持っている食材／料理をえらぶ
  function giftResourceFor(data, favorite) {
    const inv = data.inventory || {};
    const gifts = (data.catalog?.resources || []).filter((r) =>
      ['food', 'dish'].includes(r.category) && (r.gift_value || 0) > 0 && (inv[r.key] || 0) > 0);
    return (gifts.find((r) => r.key === favorite) || gifts[0] || {}).key || favorite || 'vegetable';
  }

  function makeCityBuilding(kind) {
    const g = new THREE.Group();
    if (kind === 'house') {
      box(g, 28, 18, 24, 0xf2d9a6, 0, 9, 0);
      const roof = new THREE.Mesh(new THREE.ConeGeometry(22, 16, 4), mat(0xd96b52));
      roof.position.set(0, 26, 0); roof.rotation.y = Math.PI / 4; roof.castShadow = true; g.add(roof);
      box(g, 6, 9, 1.2, 0x8a5a3a, 0, 4.5, 12.5);
    } else if (kind === 'park') {
      box(g, 30, 2, 30, 0x9ed27a, 0, 1, 0);
      [[-7,-7],[7,-7],[-7,7],[7,7],[0,0]].forEach(([x,z],i) => {
        cyl(g, 2, 2, 8, 0x8a5a3a, x, 4, z);
        ball(g, 6, [0x6fcf6a,0x7fda76,0x5fcf7a][i%3], x, 11, z);
      });
    } else if (kind === 'farm_plot') {
      box(g, 30, 2, 30, 0xcaa06a, 0, 1, 0);
      for (let r=0;r<3;r++) for (let c=0;c<3;c++) {
        ball(g, 2.2, 0x7fcf5a, -8+c*8, 3.5, -8+r*8);
      }
    } else if (kind === 'workshop_k') {
      box(g, 30, 20, 26, 0xd8c7a0, 0, 10, 0);
      box(g, 32, 4, 28, 0x888888, 0, 22, 0);
      box(g, 8, 10, 1.2, 0x6b4a2e, 0, 5, 13.5);
      cyl(g, 2.5, 2.5, 12, 0x999999, 11, 28, -6);
    } else if (kind === 'wind_turbine') {
      cyl(g, 2.2, 3.2, 34, 0xf0f0ea, 0, 17, 0);
      ball(g, 3, 0xfafafa, 0, 34, 0);
      for (let i=0;i<3;i++) {
        const blade = box(g, 2.2, 18, 1, 0xffffff, 0, 43, 0);
        blade.rotation.z = (Math.PI*2/3)*i;
        blade.position.y = 34 + Math.sin(blade.rotation.z)*9;
        blade.position.x = Math.cos(blade.rotation.z)*9;
      }
    } else if (kind === 'diesel_generator') {
      box(g, 28, 16, 22, 0x888b90, 0, 8, 0);
      box(g, 18, 10, 10, 0x66686d, 0, 13, 0);
      cyl(g, 2, 2, 10, 0x777777, 10, 21, 4);
      ball(g, 2.5, 0x555555, -9, 10, 12);
    } else if (kind === 'hydro_plant') {
      box(g, 30, 18, 24, 0xb8d4e8, 0, 9, 0);
      box(g, 32, 4, 26, 0x6f8fa8, 0, 20, 0);
      cyl(g, 7, 7, 4, 0x7fc8ea, 0, 4, 16);
      cyl(g, 4, 4, 4, 0x5aaed8, 0, 4, 16);
      box(g, 4, 10, 2, 0x8a5a3a, -10, 5, 13);
    } else {
      box(g, 20, 14, 20, 0xcccccc, 0, 7, 0);
    }
    return g;
  }

  function makeResidentFigure(occupation) {
    const g = new THREE.Group();
    const colors = {
      farmer: 0x7fc05a, woodcutter: 0x8b5a2b, miner: 0x888888,
      artisan: 0xd8a04a, engineer: 0x5aa0d8, merchant: 0xe0c06a,
      ranger: 0x4fa86a, scholar: 0x8a7ad8,
    };
    const c = colors[occupation] || 0xd8b888;
    const body = new THREE.Mesh(new THREE.CylinderGeometry(2.2, 2.8, 7, 8), mat(c));
    body.position.y = 5.5; body.castShadow = true; g.add(body);
    const head = new THREE.Mesh(new THREE.SphereGeometry(2.4, 8, 8), mat(0xf2d2b0));
    head.position.y = 10.5; head.castShadow = true; g.add(head);
    if (occupation === 'woodcutter') {
      const axe = new THREE.Mesh(new THREE.BoxGeometry(1, 5, 0.8), mat(0x8a5a3a));
      axe.position.set(3.2, 6.5, 0); g.add(axe);
    } else if (occupation === 'miner') {
      const pick = new THREE.Mesh(new THREE.BoxGeometry(4.5, 1, 1), mat(0x999999));
      pick.position.set(3, 8, 0); pick.rotation.z = -0.5; g.add(pick);
    } else if (occupation === 'farmer') {
      const hat = new THREE.Mesh(new THREE.CylinderGeometry(3.2, 3.2, 0.8, 10), mat(0xe8d08a));
      hat.position.y = 12.4; g.add(hat);
    }
    return g;
  }

  function syncCityBuildings(data) {
    const city = data.city || {};
    const seen = new Set();
    (city.parcels || []).forEach((parcel) => {
      if (!parcel.building) return;
      const spot = PARCEL_SPOTS[parcel.id];
      if (!spot) return;
      const id = `city-${parcel.id}`;
      seen.add(id);
      let g = groups.get(id);
      const kind = parcel.building.building_key;
      if (!g || g.userData.kind !== kind) {
        if (g) { scene.remove(g); }
        g = makeCityBuilding(kind);
        g.userData.kind = kind;
        g.position.set(spot.x, 0, spot.y);
        scene.add(g);
        groups.set(id, g);
      }
      const state = parcel.prosperity?.state;
      g.traverse((obj) => {
        if (obj.isMesh && obj.material && obj.material.color) {
          if (!obj.userData.baseColor) obj.userData.baseColor = obj.material.color.getHex();
          const base = new THREE.Color(obj.userData.baseColor);
          if (state === 'declining' || state === 'abandoned') {
            base.lerp(new THREE.Color(0x888888), 0.45);
          } else if (state === 'prosperous') {
            base.lerp(new THREE.Color(0xffffff), 0.08);
          }
          obj.material.color.copy(base);
        }
      });

      const rid = `resident-${parcel.id}`;
      const resident = parcel.resident;
      if (resident) {
        let rg = groups.get(rid);
        if (!rg || rg.userData.occ !== resident.occupation) {
          if (rg) { scene.remove(rg); }
          rg = makeResidentFigure(resident.occupation);
          rg.userData.occ = resident.occupation;
          scene.add(rg);
          groups.set(rid, rg);
        }
        rg.position.set(spot.x + 18, 0, spot.y + 12);
        rg.visible = true;
        rg.userData.baseX = spot.x + 18;
        rg.userData.baseZ = spot.y + 12;
        seen.add(rid);
      } else {
        const rg = groups.get(rid);
        if (rg) { scene.remove(rg); groups.delete(rid); }
      }
    });
    // remove old
    groups.forEach((g, id) => {
      if ((id.startsWith('city-') || id.startsWith('resident-')) && !seen.has(id)) { scene.remove(g); groups.delete(id); }
    });
  }

  function buildInteractables(data) {
    const items = [];
    const accountId = state.account.id;
    workshopBuilt = !!data.workshop_built;
    const workshopCatalog = (data.catalog.buildings || []).find((b) => b.key === 'workshop');
    const costText = workshopCatalog
      ? `${workshopCatalog.cost.points || 0}pt` + Object.entries(workshopCatalog.cost)
        .filter(([k]) => k !== 'points').map(([k, v]) => ` / ${k}:${v}`).join('')
      : '250pt / 資材';
    items.push({
      id: 'workshop', type: 'workshop', x: WORKSHOP_SPOT.x, y: WORKSHOP_SPOT.y, r: 66,
      title: workshopBuilt ? '🔧 道具工房' : '🚧 道具工房の予定地',
      info: workshopBuilt ? '工房で 上位道具を 開発できます。レシピを 見にいきましょう！' : '資材を ためて 工房を 建てると、上位道具を 開発できます。',
      detail: workshopBuilt ? '開発できる道具は 下の「道具工房」パネルへ' : `必要: ${costText}`,
      actions: workshopBuilt
        ? [{ label: '工房を開く', primary: true, run: () => { if (workshopListener) workshopListener(); } }]
        : [
          { label: `工房を建てる（${costText}）`, primary: true, run: () => farmPost('/api/farm/buy-building', { account_id: accountId, building: 'workshop' }) },
          { label: 'レシピを見る', run: () => { if (workshopListener) workshopListener(); } },
        ],
    });
    const cols = 6, plotW = 92, plotH = 72, startX = 40, startY = 90;
    data.plots.filter((p) => p.unlocked).forEach((plot, i) => {
      const x = startX + (i % cols) * (plotW + 14) + plotW / 2;
      const y = startY + Math.floor(i / cols) * (plotH + 14) + plotH / 2;
      const actions = [];
      if (!plot.crop) actions.push({ label: 'たねを植える', primary: true, run: () => farmPost('/api/farm/plant', { account_id: accountId, plot: plot.index, crop: state.selectedCrop }) });
      else if (plot.ready) actions.push({ label: '収穫する', primary: true, run: () => farmPost('/api/farm/harvest', { account_id: accountId, plot: plot.index }) });
      items.push({
        id: `plot-${plot.index}`, type: 'plot', x, y, w: plotW, h: plotH, r: 52, plot,
        title: `畑 ${plot.index + 1}`,
        info: !plot.crop ? '空き畑です。たねを植えられます。' : plot.ready ? `${plot.emoji} ${plot.name} が収穫できます！` : `${plot.emoji} ${plot.name} 育成中`,
        detail: !plot.crop ? `選択中のたね: ${state.selectedCrop}` : plot.ready ? `${resLabel(plot.resource)}+${plot.yield || 0}` : `あと ${plot.remaining} 秒`,
        actions,
      });
    });
    (data.gathers || []).forEach((g, i) => {
      const x = 150 + (i % 2) * 300;
      const y = 630 + Math.floor(i / 2) * 190;
      const locked = !!g.locked;
      items.push({
        id: `gather-${g.key}`, type: 'gather', x, y, r: 42, gather: g,
        title: `${g.emoji} ${g.name}`,
        info: locked ? `🔒 ${g.required_tool_name || '道具'} が必要` : g.ready ? `${g.resource_name}を集められます` : `あと ${g.remaining} 秒`,
        detail: `${g.resource_name}+${g.yield}`,
        actions: [{ label: locked ? '道具が必要' : g.ready ? '集める' : '準備中', primary: g.ready, disabled: !g.ready || locked, run: () => farmPost('/api/farm/gather', { account_id: accountId, spot: g.key }) }],
      });
    });
    (data.animals || []).forEach((a, i) => {
      const x = 880 + (i % 3) * 130;
      const y = 220 + Math.floor(i / 3) * 130;
      const feedable = ['vegetable', 'fruit', 'carrot', 'feed'];
      const feedRes = feedable.find((k) => ((data.inventory || {})[k] || 0) > 0) || 'vegetable';
      items.push({
        id: `animal-${a.id}`, type: 'animal', x, y, r: 34, animal: a,
        title: `${a.emoji} ${a.nickname || a.name}`,
        info: a.ready ? `${a.product_emoji} ${a.product} がとれます` : `満腹度 ${Number(a.fullness || 0)}% / ${Number(a.fullness_need || 80)}%`,
        detail: `なかよし度 ${a.bond ?? 0}/10${a.can_follow ? ' ・ 🐾 ついてくる' : ''} ・ えさ: ${resLabel(feedRes)}`,
        actions: [
          { label: 'えさをあげる', primary: !a.ready, run: () => farmPost('/api/farm/feed-animal', { account_id: accountId, animal_id: a.id, resource: feedRes, amount: 1 }) },
          { label: a.ready ? '集める' : 'まだ', primary: a.ready, disabled: !a.ready, run: () => farmPost('/api/farm/collect-animal', { account_id: accountId, animal_id: a.id }) },
        ],
      });
    });
    // ひょう客は どうぶつひろばに 1日1頭 現れる。なかよし度 10 で 牧場の仲間に招待できる。
    (data.visitors || []).forEach((v, i) => {
      const x = 900 + (i % 2) * 210;
      const y = 700 + Math.floor(i / 2) * 150;
      const gift = giftResourceFor(data, v.favorite_gift);
      const actions = [];
      actions.push({
        label: `おくりもの（${resLabel(gift)}）`,
        primary: !v.can_invite,
        run: () => farmPost('/api/farm/gift-visitor', {
          account_id: accountId, visitor_id: v.id, resource: gift, amount: 1,
        }),
      });
      if (v.can_invite) {
        actions.push({
          label: '🐾 牧場に 招待する', primary: true,
          run: () => farmPost('/api/farm/invite-visitor', { account_id: accountId, visitor_id: v.id }),
        });
      }
      items.push({
        id: `visitor-${v.id}`, type: 'visitor', x, y, r: 38, visitor: v,
        title: `${v.emoji} ${v.nickname}（${v.name}）`,
        info: `${v.greeting || 'ひょっこり あそびに 来たよ！'} / ${v.personality_emoji || '✨'} ${v.personality_name || ''}`,
        detail: `なかよし度 ${v.bond || 0}/10（${v.friendship_title || 'はじめまして'}）・ 好物: ${resLabel(v.favorite_gift)}${v.can_follow ? ' ・ 🐾 ついてくる' : ''}${v.can_invite ? ' ・ 招待できます！' : ''}`,
        actions,
      });
    });
    HOUSES.forEach((house) => {
      items.push({
        id: `house-${house.key}`, type: 'house', house, x: house.x, y: house.y, r: 54,
        title: `🏠 ${house.name}`,
        info: 'あたたかい お部屋です。ドアを クリックすると 中へ 入れます。',
        detail: 'お部屋では ひとやすみ したり、ねこに あいさつ できます',
        actions: [{ label: 'お部屋に入る', primary: true, run: () => { if (houseListener) houseListener(house.key); } }],
      });
    });
    (data.workers || []).forEach((w, i) => {
      const x = 1400 + (i % 2) * 150;
      const y = 230 + Math.floor(i / 2) * 150;
      const actions = [];
      if (!w.hired) actions.push({ label: '雇う', primary: true, run: () => farmPost('/api/farm/hire-worker', { account_id: accountId, worker_key: w.key }) });
      else actions.push({ label: w.ready ? '受け取る' : 'はたらき中', primary: w.ready, disabled: !w.ready, run: () => farmPost('/api/farm/collect-worker', { account_id: accountId, worker_key: w.key }) });
      const gift = state.selectedGift;
      if (gift && ((data.inventory || {})[gift] || 0) > 0) {
        actions.push({
          label: `おくりもの（${resLabel(gift)}）`,
          run: () => farmPost('/api/farm/gift-worker', {
            account_id: accountId, worker_key: w.key, resource: gift, amount: state.selectedGiftAmount || 1,
          }),
        });
      }
      const favorite = (w.favorite_foods || []).map((key) => resLabel(key)).join(' / ') || '—';
      items.push({
        id: `worker-${w.key}`, type: 'worker', x, y, r: 34, worker: w,
        title: `${w.emoji} ${w.name}`,
        info: !w.hired ? '出会った人。雇えます' : w.ready ? '仕事完了！' : `あと ${w.remaining} 秒`,
        detail: `きずな ${w.bond || 0}（${w.relationship_name || 'はじめまして'}）・ 好物: ${favorite}`,
        actions,
      });
    });

    // ---- まちづくり区画（シムシティ風MVP） ----
    const city = data.city || {};
    (city.parcels || []).forEach((parcel) => {
      const spot = PARCEL_SPOTS[parcel.id];
      if (!spot) return;
      const b = parcel.building;
      const r = parcel.resident;
      const locked = !parcel.unlocked;
      const title = `${b ? b.emoji + ' ' + b.name : '📍 空き区画'} ${parcel.name}`;
      const who = r ? `${r.emoji} ${r.name}（${r.occupation_name}）が住んでいます` : (b ? '住人はまだ来ていません' : '');
      const info = locked ? '未開放エリア（まちづくりパネルから解放）'
        : (b ? `${b.description}${who ? ' / ' + who : ''}` : `地形:${parcel.terrain}。建物を建てられます。`);
      const produceText = r && r.produces ? Object.entries(r.produces).filter(([,v]) => v > 0).map(([k,v]) => `${k}+${v}`).join(' ') : '';
      const detail = `状態:${parcel.prosperity?.label || '-'} / スコア:${parcel.prosperity?.score ?? '-'}${b ? ` / 電力:${b.power > 0 ? '+' : ''}${b.power}` : ''}${produceText ? ` / 自律収集:${produceText}` : ''}`;
      const actions = [];
      if (!locked && !b) {
        actions.push({ label: '建設パネルで選ぶ', primary: true, run: () => { say(spot.x, spot.y, '下の「まちづくり」で建物を選んで建てよう', 'gold'); } });
      }
      if (!locked && b) {
        actions.push({ label: '取り壊す', run: () => {
          if (!confirm(parcel.name + 'の' + b.name + 'を取り壊しますか？')) return;
          farmPost('/api/farm/city/demolish', { account_id: accountId, parcel_id: parcel.id });
        }});
      }
      items.push({
        id: `parcel-${parcel.id}`, type: 'parcel', x: spot.x, y: spot.y, r: 40, parcel,
        title, info, detail, actions,
      });
    });
    const fishProfile = data.fishing_profile || {};
    [
      { key: 'river', x: 660, y: 560, name: '🌊 川の釣り場', info: '広くなった川のほとりで 竿を出せます。歩いて川は渡れません。' },
      { key: 'lake', x: 1180, y: 728, name: '💧 湖の釣り場', info: '大きな湖のほとり、またはボートの上から つれます。' },
    ].forEach((spot) => {
      const status = (data.fishing || []).find((f) => f.key === spot.key);
      const ready = !status || status.ready;
      items.push({
        id: `fishing-${spot.key}`, type: 'fishing', spot: spot.key, x: spot.x, y: spot.y, r: 42,
        title: `🎣 ${spot.name}`,
        info: spot.info,
        detail: `腕前: ${fishProfile.rank_name || 'さかな 見習い'} ・ 成功率 ${Math.round((fishProfile.success_rate || 0.5) * 100)}%`,
        actions: [{
          label: ready ? '釣りをする' : `あと ${status.remaining} 秒`,
          primary: ready, disabled: !ready, run: () => fish(spot.key),
        }],
      });
    });
    interactables = items;
    syncCityBuildings(data);
    scenery = [];
    (data.buildings || []).forEach((b) => {
      for (let i = 0; i < Math.min(3, Number(b.count || 0)); i++) scenery.push(b);
    });
    items.forEach((it) => {
      if (!anim.has(it.id)) {
        anim.set(it.id, {
          ox: 0, oy: 0, vx: (Math.random() - 0.5) * 20, vy: (Math.random() - 0.5) * 20,
          phase: Math.random() * Math.PI * 2, nextDir: Math.random() * 2,
          blink: 0, blinkAt: 1 + Math.random() * 2, happy: 0, wave: 0, facing: 1,
          greetAt: 0, lastFullness: null, lastBond: null, lastHired: null, wasReady: null,
          following: false, fx: null, fy: null, followSlot: 0,
        });
      }
    });
    syncReactions();
    if (selected) {
      const fresh = items.find((it) => it.id === selected.id);
      if (fresh && dist(player, itemPos(fresh)) < fresh.r + 40) showPanel(fresh);
      else { selected = null; hidePanel(); }
    }
  }

  function syncReactions() {
    interactables.forEach((it) => {
      const a = anim.get(it.id);
      if (!a) return;
      if (it.type === 'plot') {
        const ready = !!it.plot.ready;
        if (a.wasReady === false && ready) burst(it.x, it.y, ['✨', '🌱', '⭐'], 4);
        a.wasReady = ready;
      } else if (it.type === 'animal') {
        const fullness = Number(it.animal.fullness || 0);
        const ready = !!it.animal.ready;
        if (a.lastFullness == null) {
          if (nowMs > 2000) { a.happy = 1.1; say(it.x, it.y, '👋 はじめまして！', 'pink'); }
        } else if (fullness > a.lastFullness) {
          a.happy = 1.4; say(it.x, it.y, '💛 ありがとう！', 'pink'); burst(it.x, it.y, ['💛', '♥', '✨'], 6);
        } else if (a.wasReady === false && ready) {
          a.happy = 1.2; say(it.x, it.y, `${it.animal.product_emoji || '✨'} とれたよ！`, 'happy'); burst(it.x, it.y, ['🎉', '✨', '♪'], 5);
        }
        const bond = Number(it.animal.bond || 0);
        if (a.lastBond != null && bond > a.lastBond) {
          a.happy = 1.3; say(it.x, it.y, '💛 なかよし！', 'pink'); burst(it.x, it.y, ['💛', '♥'], 4);
        }
        a.lastBond = bond; a.lastFullness = fullness; a.wasReady = ready;
      } else if (it.type === 'worker') {
        const ready = !!it.worker.ready, hired = !!it.worker.hired;
        if (a.lastHired == null) {
          if (nowMs > 2000) { a.wave = 1.2; say(it.x, it.y, '👋 はじめまして！', 'happy'); }
        } else if (a.lastHired === false && hired) {
          a.happy = 1.3; say(it.x, it.y, 'よろしくね！', 'happy'); burst(it.x, it.y, ['🤝', '✨'], 5);
        }
        if (a.wasReady === false && ready) { a.wave = 1.4; say(it.x, it.y, '🎉 できたよ！', 'happy'); burst(it.x, it.y, ['✨', '👏'], 4); }
        const bond = Number(it.worker.bond || 0);
        if (a.lastBond != null && bond > a.lastBond) {
          a.happy = 1.3; say(it.x, it.y, '💛 きずなが ふかまった！', 'pink'); burst(it.x, it.y, ['💛', '♥', '✨'], 5);
        }
        a.lastBond = bond; a.lastHired = hired; a.wasReady = ready;
      } else if (it.type === 'gather') {
        const ready = !!it.gather.ready;
        if (a.wasReady === false && ready) burst(it.x, it.y, ['✨', '💫'], 3);
        a.wasReady = ready;
      }
    });
  }

  // ---------------------------------------------------------------- 吹き出し・演出
  function say(x, y, text, tone = 'white') {
    const node = document.createElement('div');
    node.className = `farm-bubble ${tone}`;
    node.textContent = text;
    overlay.appendChild(node);
    bubbles.push({ x, y: y - 40, life: 2.6, node });
    if (bubbles.length > 8) { const old = bubbles.shift(); old.node.remove(); }
  }
  function burst(x, y, emojis, count = 5) {
    for (let i = 0; i < count; i++) {
      const node = document.createElement('div');
      node.className = 'farm-particle';
      node.textContent = emojis[i % emojis.length];
      overlay.appendChild(node);
      particles.push({
        x: x + (Math.random() - 0.5) * 34, y: y + (Math.random() - 0.5) * 18,
        vx: (Math.random() - 0.5) * 40, vy: -28 - Math.random() * 48,
        life: 0.9 + Math.random() * 0.6, rot: Math.random() * 360, spin: (Math.random() - 0.5) * 220, node,
      });
    }
    if (particles.length > 70) particles.splice(0, particles.length - 70).forEach((p) => p.node.remove());
  }

  function hidePanel() { panel.classList.add('hidden'); panel.innerHTML = ''; delete panel.dataset.itemId; }
  function showPanel(item) {
    selected = item;
    if (panel.dataset.itemId !== item.id) {
      panel.dataset.itemId = item.id;
      panel.innerHTML = '';
      panel.appendChild(el('h3', '', item.title));
      panel.appendChild(el('p', '', item.info || ''));
      if (item.detail) panel.appendChild(el('p', '', item.detail));
      const actions = el('div', 'actions');
      (item.actions || []).forEach((a) => {
        const btn = el('button', 'small-btn' + (a.primary ? ' sub' : ''));
        btn.type = 'button'; btn.textContent = a.label; btn.disabled = !!a.disabled;
        btn.addEventListener('click', () => a.run());
        actions.appendChild(btn);
      });
      const close = el('button', 'small-btn');
      close.type = 'button'; close.textContent = 'とじる';
      close.addEventListener('click', () => { selected = null; hidePanel(); });
      actions.appendChild(close);
      panel.appendChild(actions);
      panel.classList.remove('hidden');
    }
  }

  // ---------------------------------------------------------------- 更新・描画
  function updateCharacter(it, a) {
    const g = groups.get(it.id);
    if (!g) return;
    const pos = itemPos(it);
    g.position.set(pos.x, 0, pos.y);
    const t = nowMs / 1000 + a.phase;
    const happy = a.happy > 0;
    const working = !!it.worker?.hired && !it.worker?.ready;
    const wave = a.wave > 0 ? 1 + Math.sin(t * 22) * 0.35 : 0;
    const swing = working ? Math.sin(t * 7) * 0.9 : Math.sin(t * 2) * 0.16;
    if (it.type === 'animal' || it.type === 'visitor') {
      const kind = it.type === 'visitor' ? it.visitor.key : it.animal.key;
      const hop = kind === 'rabbit'
        ? Math.abs(Math.sin(t * 2.6)) * 0.5 + (happy ? Math.abs(Math.sin(t * 12)) * 0.6 : 0)
        : kind === 'chocobo'
          ? Math.abs(Math.sin(t * 3.2)) * 0.35 + (happy ? Math.abs(Math.sin(t * 12)) * 0.8 : 0)
          : (happy ? Math.abs(Math.sin(t * 10)) * 0.5 : 0);
      g.position.y = hop;
      if (g.userData.heart) g.userData.heart.position.y = 7.4 + Math.sin(t * 3) * 0.7;
      g.rotation.y = a.facing < 0 ? -Math.PI / 2 : Math.PI / 2;
      const p = g.children[0];
      if (p && p.scale) p.scale.y = 1 + Math.sin(t * 2) * 0.025;
      const first = g.children[0];
      if (first && first.userData) {
        // 子グループ（headPivot / ear / tail）をアニメーション
        g.traverse((o) => {
          if (o.type !== 'Group' || o === g) return;
          if (o.children.some((c) => c.geometry?.type === 'SphereGeometry') && o.position.y > 2.5) {
            if (kind === 'chicken' || kind === 'chocobo') o.rotation.x = Math.sin(t * 2.1) * 0.28 + (happy ? Math.sin(t * 14) * 0.25 : 0);
            else o.rotation.z = Math.sin(t * 5) * 0.25 + (happy ? Math.sin(t * 12) * 0.3 : 0);
          }
        });
      }
      if (kind === 'cow') g.children.forEach((o) => { if (o.type === 'Group') o.rotation.z = Math.sin(t * 4) * 0.35 + (happy ? Math.sin(t * 14) * 0.4 : 0); });
      if (kind === 'chocobo') {
        g.children.forEach((o) => {
          if (o.type === 'Group' && o.position.z < -1) o.rotation.y = Math.sin(t * 3) * 0.25; // tail sway
        });
      }
    } else if (it.type === 'worker') {
      g.rotation.y = a.facing < 0 ? -0.7 : 0.7;
      g.position.y = Math.sin(t * 2) * 0.12;
      const person = g.userData.person;
      if (person) {
        person.armL.rotation.x = working ? -0.4 + Math.sin(t * 7) * 0.3 : 0.12 + Math.sin(t * 2) * 0.1;
        person.armR.rotation.x = working ? 0.6 + Math.sin(t * 7) * 0.8 : -wave * 1.2 + Math.sin(t * 2) * 0.1;
        person.legL.rotation.x = working ? Math.sin(t * 7) * 0.3 : Math.sin(t * 2) * 0.08;
        person.legR.rotation.x = -person.legL.rotation.x;
        person.eyeL.scale.y = a.blink > 0 ? 0.15 : 1;
        person.eyeR.scale.y = person.eyeL.scale.y;
      }
    }
  }

  function updatePlayer(dt) {
    player.step += (player.moving ? 10 : 2) * dt;
    player.blinkAt -= dt;
    if (player.blinkAt <= 0) { player.blink = 0.12; player.blinkAt = 2 + Math.random() * 3; }
    if (player.blink > 0) player.blink -= dt;
    if (player.cheer > 0) player.cheer -= dt;
    if (player.wave > 0) player.wave -= dt;
    if (keys.size) {
      let kx = 0, ky = 0;
      keys.forEach((k) => { kx += keyDirs[k][0]; ky += keyDirs[k][1]; });
      const len = Math.hypot(kx, ky) || 1;
      player.tx = player.x + kx / len * 120;
      player.ty = player.y + ky / len * 120;
      keyWalking = true;
    } else if (keyWalking) { player.tx = player.x; player.ty = player.y; keyWalking = false; }
    const dx = player.tx - player.x, dy = player.ty - player.y;
    const d = Math.hypot(dx, dy);
    if (d > 2) {
      const step = Math.min(d, player.speed * dt);
      const next = clampToWorld({ x: player.x + dx / d * step, y: player.y + dy / d * step });
      const moved = Math.hypot(next.x - player.x, next.y - player.y);
      if (moved > 0.01) {
        player.x = next.x; player.y = next.y;
        player.moving = true;
        player.facing = Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 'right' : 'left') : (dy > 0 ? 'down' : 'up');
      } else {
        player.moving = false;
        player.tx = player.x; player.ty = player.y;
      }
    } else player.moving = false;
  }

  const keyDirs = {
    ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0],
    w: [0, -1], s: [0, 1], a: [-1, 0], d: [1, 0],
  };

  function updateCamera(dt) {
    const halfW = VIEW_H * aspect / 2;
    const tx = Math.max(halfW, Math.min(WORLD.w - halfW, player.x));
    const minZ = Math.max(0, CAM_AHEAD - CAM_MARGIN);
    const maxZ = Math.min(WORLD.h, WORLD.h - CAM_BEHIND + CAM_MARGIN);
    const tz = Math.max(minZ, Math.min(maxZ, player.y));
    const f = Math.min(1, dt * 5);
    camCenter.x += (tx - camCenter.x) * f;
    camCenter.z += (tz - camCenter.z) * f;
    camera.position.set(camCenter.x, CAM_HEIGHT, camCenter.z + CAM_BACK);
    camera.lookAt(camCenter.x, CAM_LOOK_Y, camCenter.z - CAM_LOOK_AHEAD);
    camera.updateMatrixWorld();
    sunRig.position.set(camCenter.x, 0, camCenter.z);
  }

  const projected = new THREE.Vector3();
  function project(x, y, z) {
    projected.set(x, y, z).project(camera);
    const sx = canvas.clientWidth / 960 || 1;
    const sy = canvas.clientHeight / 540 || 1;
    return { x: (projected.x * 0.5 + 0.5) * 960 * sx, y: (-projected.y * 0.5 + 0.5) * 540 * sy, ok: projected.z < 1 };
  }

  function drawMinimap() {
    if (!minimap) return;
    const ctx = minimap.getContext('2d');
    const w = minimap.width, h = minimap.height;
    const sx = w / WORLD.w, sy = h / WORLD.h;
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = 'rgba(255,255,255,.92)'; ctx.fillRect(0, 0, w, h);
    ZONES.forEach((z) => {
      ctx.fillStyle = `#${z.color.toString(16).padStart(6, '0')}`;
      ctx.fillRect(z.x * sx, z.y * sy, z.w * sx, z.h * sy);
    });
    ctx.strokeStyle = '#86cfe4'; ctx.lineWidth = 7;
    ctx.beginPath();
    riverPoints.forEach((p, i) => { if (i) ctx.lineTo(p.x * sx, p.z * sy); else ctx.moveTo(p.x * sx, p.z * sy); });
    ctx.stroke();
    ctx.fillStyle = '#8ad2e6';
    ctx.beginPath(); ctx.ellipse(lakeX * sx, lakeZ * sy, LAKE_RX * sx, LAKE_RZ * sy, 0, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.ellipse(575 * sx, 845 * sy, 70 * sx, 45 * sy, 0, 0, Math.PI * 2); ctx.fill();
    const halfW = VIEW_H * aspect / 2;
    ctx.strokeStyle = '#e67e22'; ctx.lineWidth = 2;
    ctx.strokeRect((camCenter.x - halfW) * sx, (camCenter.z - CAM_AHEAD) * sy, halfW * 2 * sx, (CAM_AHEAD + CAM_BEHIND) * sy);
    ctx.fillStyle = '#2f6fd0';
    ctx.beginPath(); ctx.arc(player.x * sx, player.y * sy, 4, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = '#556'; ctx.font = 'bold 10px sans-serif'; ctx.fillText('マップ', 5, 11);
  }

  function syncOverlay() {
    labels.forEach((node, id) => {
      const it = interactables.find((x) => x.id === id);
      if (!it || state.view !== 'farm') { node.style.display = 'none'; return; }
      const p = itemPos(it);
      const h = it.type === 'house' ? 20 : (it.type === 'animal' || it.type === 'worker') ? 16 : 7;
      const pos = project(p.x, h, p.y);
      node.style.display = pos.ok ? '' : 'none';
      node.style.transform = `translate(-50%, -50%) translate(${pos.x}px, ${pos.y}px)`;
      if (it.type === 'plot' && it.plot.crop && !it.plot.ready) node.textContent = `あと ${it.plot.remaining}s`;
      else if (it.type === 'plot' && it.plot.ready) node.textContent = '収穫OK！';
      else if (it.type === 'plot') node.textContent = '＋';
    });
    bubbles.forEach((b) => {
      const pos = project(b.x, 18, b.y);
      b.node.style.opacity = String(Math.min(1, b.life / 0.45));
      b.node.style.transform = `translate(-50%, -50%) translate(${pos.x}px, ${pos.y}px)`;
    });
    particles.forEach((p) => {
      const pos = project(p.x, 16 + Math.max(0, -p.vy * 0.05), p.y);
      p.node.style.opacity = String(Math.min(1, p.life / 0.4));
      p.node.style.transform = `translate(-50%, -50%) translate(${pos.x}px, ${pos.y}px) rotate(${p.rot}deg)`;
    });
    drawMinimap();
  }

  function updateObjects(dt) {
    const followerSlots = new Map();
    interactables
      .filter((it) => (it.type === 'animal' || it.type === 'visitor')
        && Number((it.animal || it.visitor || {}).bond || 0) >= followBond)
      .sort((a, b) => a.id.localeCompare(b.id))
      .forEach((it, i) => followerSlots.set(it.id, i));
    // 主人公（ボートに乗っているときは少し浮かせる）
    const riding = hasBoat && isInLake(player, -4);
    const bob = player.moving ? Math.sin(player.step * 2) * 0.18 : Math.sin(nowMs / 650) * 0.08;
    const jump = player.cheer > 0 ? Math.abs(Math.sin((0.7 - player.cheer) * 16)) * 1.4 : 0;
    playerGroup.position.set(player.x, bob + jump + (riding ? 3.2 : 0), player.y);
    playerGroup.rotation.y = player.facing === 'left' ? -Math.PI / 2 : player.facing === 'right' ? Math.PI / 2 : player.facing === 'up' ? Math.PI : 0;
    boatGroup.visible = riding;
    const nearRiver = !onBridge(player) && nearestRiver(player.x, player.y).dist <= RIVER_HALF + WATER_MARGIN + 4;
    canvas.dataset.waterState = riding ? 'lake' : nearRiver ? 'river-shore' : 'land';
    currentFishingSpot = fishingSpotAt(player, riding);
    canvas.dataset.fishingSpot = currentFishingSpot;
    if (fishingAnim > 0) fishingAnim = Math.max(0, fishingAnim - dt);
    if (riding) {
      boatGroup.position.set(player.x, 1.8 + Math.sin(nowMs / 420) * 0.25, player.y);
      boatGroup.rotation.y = playerGroup.rotation.y;
      boatGroup.rotation.z = Math.sin(nowMs / 620) * 0.06;
    }
    const swing = player.moving ? Math.sin(player.step * 2) * 0.6 : Math.sin(nowMs / 800) * 0.08;
    playerParts.armL.rotation.x = swing + (player.wave > 0 ? -1.4 + Math.sin(nowMs / 90) * 0.4 : 0);
    playerParts.armR.rotation.x = -swing - (player.wave > 0 ? 1.4 + Math.sin(nowMs / 90) * 0.4 : 0);
    playerParts.legL.rotation.x = -swing; playerParts.legR.rotation.x = swing;
    playerParts.eyeL.scale.y = player.blink > 0 ? 0.15 : 1;
    playerParts.eyeR.scale.y = playerParts.eyeL.scale.y;
    if (fishingGear) {
      fishingGear.visible = fishingAnim > 0;
      fishingGear.rotation.z = -0.75 + (fishingAnim > 0 ? Math.sin((1.4 - fishingAnim) * 10) * 0.32 : 0);
      fishingGear.position.y = 5.6 + Math.sin(nowMs / 240) * 0.3;
    }

    interactables.forEach((it) => {
      const a = anim.get(it.id);
      if (!a) return;
      if (a.happy > 0) a.happy -= dt;
      if (a.wave > 0) a.wave -= dt;
      a.blinkAt -= dt;
      if (a.blinkAt <= 0) { a.blink = 0.12; a.blinkAt = 1.8 + Math.random() * 3; }
      if (a.blink > 0) a.blink -= dt;
      const pos = itemPos(it);
      const isActor = it.type === 'animal' || it.type === 'worker' || it.type === 'visitor';
      if (isActor && !player.moving && dist(player, pos) < it.r + 32 && nowMs > a.greetAt) {
        a.greetAt = nowMs + 15000 + Math.random() * 8000;
        a.wave = 1.5; player.wave = 0.8;
        const lines = it.type === 'visitor'
          ? [it.visitor.greeting || 'ひょっこり あそびに 来たよ！',
            `なかよし度 ${it.visitor.bond || 0} / 10 だよ`,
            ...(PERSONALITY_LINES[it.visitor.personality] || PERSONALITY_LINES.genki)]
          : it.type === 'animal'
            ? (PERSONALITY_LINES[it.animal?.personality] || PERSONALITY_LINES.genki)
            : it.worker?.ready
            ? ['これ もっていってね！', 'やった！ できたよ', 'おつかれさま！']
            : Number(it.worker?.bond || 0) >= 10
              ? ['いつも ありがとう！', 'あなたの となりが だいすき', 'また おしゃべり しようね']
              : Number(it.worker?.bond || 0) >= 6
                ? ['ともだちだね！', 'きょうも がんばろう', 'おすそわけ ある？']
                : Number(it.worker?.bond || 0) >= 3
                  ? ['おなじみさん、こんにちは', '牧場 しずかだね', 'いい 天気！']
                  : (WORKER_LINES[it.worker.key] || ['こんにちは！', 'がんばってるよ']);
        say(pos.x, pos.y, lines[Math.floor(Math.random() * lines.length)],
          it.type === 'worker' ? 'white' : 'pink');
      }
      if (it.type === 'animal' || it.type === 'visitor') {
        const bond = Number((it.animal || it.visitor || {}).bond || 0);
        if (followerSlots.has(it.id)) {
          if (!a.following) {
            a.following = true;
            a.fx = it.x + a.ox; a.fy = it.y + a.oy;
            a.wave = 1.2;
            say(pos.x, pos.y, '🐾 ついていくよ！', 'pink');
            burst(pos.x, pos.y, ['🐾', '💛', '♪'], 5);
          }
          a.followSlot = followerSlots.get(it.id);
          const target = followTarget(a.followSlot);
          const dx = target.x - a.fx, dy = target.y - a.fy;
          const step = Math.min(1, dt * 3.4);
          a.fx += dx * step; a.fy += dy * step;
          if (Math.abs(dx) > 1.5) a.facing = dx > 0 ? 1 : -1;
        } else {
          if (a.following) { a.following = false; a.fx = null; a.fy = null; }
          a.nextDir -= dt;
          if (a.nextDir <= 0) {
            a.vx = (Math.random() - 0.5) * 26; a.vy = (Math.random() - 0.5) * 18;
            a.nextDir = 1.2 + Math.random() * 2.2;
          }
          const px = player.x - it.x, py = player.y - it.y;
          const pd = Math.hypot(px, py);
          if (bond >= 6 && pd > 56 && pd < 170) { a.vx += px / pd * 22 * dt; a.vy += py / pd * 16 * dt; }
          a.vx = Math.max(-32, Math.min(32, a.vx)); a.vy = Math.max(-24, Math.min(24, a.vy));
          if (Math.abs(a.vx) > 3) a.facing = a.vx > 0 ? 1 : -1;
          a.ox += a.vx * dt; a.oy += a.vy * dt;
          const limit = 18 + Math.min(40, bond * 2);
          a.ox = Math.max(-limit, Math.min(limit, a.ox)); a.oy = Math.max(-limit, Math.min(limit, a.oy));
          if (Math.abs(a.ox) >= limit) a.vx *= -0.8;
          if (Math.abs(a.oy) >= limit) a.vy *= -0.8;
        }
      } else if (it.type === 'worker') {
        a.ox = Math.sin(nowMs / 900 + a.phase) * 3;
        a.oy = Math.sin(nowMs / 700 + a.phase) * 2;
      } else if (it.type === 'gather') {
        a.oy = it.gather?.ready ? Math.sin(nowMs / 280 + a.phase) * 3 : 0;
      }
      if (isActor) updateCharacter(it, a);
    });

    clouds.forEach((c, i) => {
      c.position.x += c.userData.speed * dt;
      if (c.position.x > WORLD.w + 200) c.position.x = -200;
      c.position.y = 150 + Math.sin(nowMs / 2400 + i) * 5;
    });
    updateWeatherFx(dt);
    ripples.forEach((r) => {
      const s = 1 + Math.sin(nowMs / 1100 + r.userData.phase) * 0.14;
      r.scale.x = s; r.scale.y = (r.userData.baseY ?? 1) * s;
    });
    flowDots.forEach((d) => {
      d.userData.t = (d.userData.t + d.userData.speed * dt) % 1;
      const p = streamCurve.getPoint(d.userData.t);
      d.position.set(p.x, 2.4 + Math.sin(nowMs / 320 + d.userData.t * 12) * 0.25, p.z);
      d.material.opacity = 0.45 + 0.4 * Math.sin(d.userData.t * Math.PI);
    });
    lakeFish.forEach((f) => {
      const a = nowMs / 1000 * f.speed + f.phase;
      const wobble = Math.sin(nowMs / 900 + f.phase * 2.1) * 0.12;
      const depth = Math.min(0.88, Math.max(0.18, f.depth + wobble * 0.18));
      const x = lakeX + Math.cos(a) * LAKE_RX * depth + Math.sin(a * 1.7 + f.phase) * 10;
      const z = lakeZ + Math.sin(a) * LAKE_RZ * depth + Math.cos(a * 1.3 + f.phase) * 6;
      const a2 = a + 0.02 * Math.sign(f.speed || 1);
      const x2 = lakeX + Math.cos(a2) * LAKE_RX * depth + Math.sin(a2 * 1.7 + f.phase) * 10;
      const z2 = lakeZ + Math.sin(a2) * LAKE_RZ * depth + Math.cos(a2 * 1.3 + f.phase) * 6;
      f.mesh.position.set(x, 2.2 + Math.sin(nowMs / 420 + f.phase * 3) * 0.18, z);
      f.mesh.rotation.y = Math.atan2(-(z2 - z), x2 - x);
      f.mesh.userData.tail.rotation.y = Math.sin(nowMs / 160 + f.phase * 4) * 0.65;
    });
    riverFish.forEach((f) => {
      f.t = (f.t + f.speed * dt + 1) % 1;
      const p = riverCurve.getPoint(f.t);
      const tangent = riverCurve.getTangent(f.t).normalize();
      const dir = f.speed >= 0 ? 1 : -1;
      f.mesh.position.set(
        p.x - tangent.z * f.side,
        1.1 + Math.sin(nowMs / 380 + f.t * 16) * 0.1,
        p.z + tangent.x * f.side,
      );
      f.mesh.rotation.y = Math.atan2(-tangent.z * dir, tangent.x * dir);
      f.mesh.userData.tail.rotation.y = Math.sin(nowMs / 160 + f.t * 22) * 0.6;
    });
    forestFish.forEach((f) => {
      const a = nowMs / 1000 * f.speed + f.phase;
      const x = 575 + Math.cos(a) * 70 * f.depth;
      const z = 845 + Math.sin(a) * 45 * f.depth;
      const dx = -Math.sin(a) * 70;
      const dz = Math.cos(a) * 45;
      f.mesh.position.set(x, 1.65 + Math.sin(nowMs / 400 + f.phase * 2) * 0.1, z);
      f.mesh.rotation.y = Math.atan2(-dz, dx);
      f.mesh.userData.tail.rotation.y = Math.sin(nowMs / 190 + f.phase * 3) * 0.5;
    });
    cottages.forEach((c, i) => {
      (c.userData.smoke || []).forEach((p, j) => {
        const phase = ((nowMs / 1600 + j * 0.33 + i * 0.2) % 1);
        p.position.y = 19 + phase * 9;
        p.position.x = 5.4 + phase * 3;
        p.material.opacity = (1 - phase) * 0.45;
      });
    });

    for (let i = bubbles.length - 1; i >= 0; i--) {
      bubbles[i].life -= dt; bubbles[i].y -= dt * 9;
      if (bubbles[i].life <= 0) { bubbles[i].node.remove(); bubbles.splice(i, 1); }
    }
    for (let i = particles.length - 1; i >= 0; i--) {
      const p = particles[i];
      p.life -= dt; p.vy += 45 * dt; p.x += p.vx * dt; p.y += p.vy * dt; p.rot += p.spin * dt;
      if (p.life <= 0) { p.node.remove(); particles.splice(i, 1); }
    }

    if (selected) {
      const it = interactables.find((x) => x.id === selected.id);
      if (it && dist(player, itemPos(it)) < it.r + 28) showPanel(it);
    }
  }

  const playerParts = makePerson(0x4f7cff, null, false, true);
  const playerGroup = playerParts.g;
  playerGroup.scale.setScalar(CHAR_SCALE);
  playerGroup.position.set(player.x, 0, player.y);
  scene.add(playerGroup);

  // 釣りをしているときだけ見える竿と糸（プリミティブだけで表現）
  const fishingGear = new THREE.Group();
  rod(fishingGear, 0.14, 10, 0x8b5a2c, 0, 0, 0);
  const fishingLine = new THREE.Line(
    new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(0, 5, 0), new THREE.Vector3(2.6, -5, 0),
    ]),
    new THREE.LineBasicMaterial({ color: 0xf7fbff }),
  );
  fishingGear.add(fishingLine);
  ball(fishingGear, 0.75, 0xff7d6b, 2.6, -5, 0, { cast: false });
  fishingGear.position.set(1.8, 5.6, 2.4);
  fishingGear.rotation.z = -0.75;
  fishingGear.visible = false;
  playerGroup.add(fishingGear);

  function loop(ts) {
    if (!lastTs) lastTs = ts;
    const dt = Math.min(0.05, (ts - lastTs) / 1000);
    lastTs = ts;
    nowMs += dt * 1000;
    updatePlayer(dt);
    updateCamera(dt);
    updateObjects(dt);
    refreshArea();
    renderer.render(scene, camera);
    syncOverlay();
    raf = requestAnimationFrame(loop);
  }
  function ensureLoop() { if (!raf) { lastTs = 0; raf = requestAnimationFrame(loop); } }

  // ---------------------------------------------------------------- 入力
  const raycaster = new THREE.Raycaster();
  const ndc = new THREE.Vector2();
  function castFrom(evt) {
    const rect = canvas.getBoundingClientRect();
    ndc.set(((evt.clientX - rect.left) / rect.width) * 2 - 1, -(((evt.clientY - rect.top) / rect.height) * 2 - 1));
    raycaster.setFromCamera(ndc, camera);
  }
  function pointerToWorld(evt) {
    castFrom(evt);
    const hits = raycaster.intersectObject(ground, false);
    if (hits.length) return { x: hits[0].point.x, y: hits[0].point.z };
    return areaAt(player) ? { x: player.tx, y: player.ty } : { x: player.x, y: player.y };
  }
  function pickHit(pos) {
    return interactables.find((it) => {
      if (it.type === 'plot') return pos.x >= it.x - it.w / 2 && pos.x <= it.x + it.w / 2 && pos.y >= it.y - it.h / 2 && pos.y <= it.y + it.h / 2;
      return dist(pos, itemPos(it)) < it.r;
    });
  }
  function pointTo(rawPos) {
    const pos = clampToWorld(rawPos);
    player.tx = pos.x; player.ty = pos.y;
    const hit = pickHit(pos);
    if (hit) {
      selected = hit;
      if (dist(player, itemPos(hit)) < hit.r + 28) showPanel(hit);
      else hidePanel();
    } else { selected = null; hidePanel(); }
  }
  let pointerDown = false;
  canvas.addEventListener('pointerdown', (evt) => {
    if (state.view !== 'farm') return;
    pointerDown = true;
    canvas.setPointerCapture(evt.pointerId);
    castFrom(evt);
    const hits = raycaster.intersectObjects(pickables, false);
    if (hits.length) {
      const id = hits[0].object.userData.itemId;
      const it = interactables.find((x) => x.id === id);
      if (it) { pointTo(itemPos(it)); return; }
    }
    pointTo(pointerToWorld(evt));
  });
  canvas.addEventListener('pointermove', (evt) => {
    if (!pointerDown || state.view !== 'farm') return;
    const pos = clampToWorld(pointerToWorld(evt));
    player.tx = pos.x; player.ty = pos.y;
  });
  canvas.addEventListener('pointerup', () => { pointerDown = false; });
  canvas.addEventListener('pointerleave', () => { pointerDown = false; });
  window.addEventListener('keydown', (evt) => {
    if (state.view !== 'farm') return;
    if (['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement.tagName)) return;
    const key = evt.key.length === 1 ? evt.key.toLowerCase() : evt.key;
    if (keyDirs[key]) { keys.add(key); evt.preventDefault(); }
  });
  window.addEventListener('keyup', (evt) => {
    const key = evt.key.length === 1 ? evt.key.toLowerCase() : evt.key;
    keys.delete(key);
  });
  window.addEventListener('resize', () => {
    const rect = canvas.getBoundingClientRect();
    aspect = (rect.width || 960) / (rect.height || 540);
    camera.left = -VIEW_H * aspect / 2; camera.right = VIEW_H * aspect / 2;
    camera.top = VIEW_H / 2; camera.bottom = -VIEW_H / 2;
    camera.updateProjectionMatrix();
  });

  // 釣りは水辺にいるときだけ実行する（湖はボート上でも可）
  async function fish(spot) {
    if (state.view !== 'farm' || !state.account) return;
    const riding = hasBoat && isInLake(player, -4);
    const here = fishingSpotAt(player, riding);
    if (!here) {
      say(player.x, player.y - 30, '🎣 川や 湖の ほとりへ いってね', 'pink');
      return;
    }
    if (spot && spot !== here) {
      say(player.x, player.y - 30, `${spot === 'river' ? '川' : '湖'}の ほとりで つってね`, 'pink');
      return;
    }
    fishingAnim = 1.4;
    player.wave = 0.7;
    ensureLoop();
    const result = await farmPost('/api/farm/fish', {
      account_id: state.account.id, spot: here, on_boat: riding,
    });
    if (result && result.fishing_result && result.fishing_result.success) {
      burst(player.x, player.y - 22, ['🐟', '💧', '✨'], 6);
      say(player.x, player.y - 34, '🎣 とれた！', 'happy');
      player.cheer = 0.7;
    }
  }

  // ---------------------------------------------------------------- 公開 API
  function travelTo(areaKey) {
    const target = AREA_TARGETS[areaKey];
    if (!target) return;
    player.x = player.tx = target.x; player.y = player.ty = target.y;
    player.moving = false; selected = null; hidePanel();
    camCenter.x = target.x; camCenter.z = target.y;
    updateCamera(1);
    const zone = ZONES.find((z) => z.key === areaKey);
    if (zone) say(player.x, player.y - 34, `${zone.name} へ！`, 'happy');
    player.cheer = 0.5;
    refreshArea();
    ensureLoop();
  }
  function updateFromFarm(data) {
    hasBoat = (data.blueprints || []).some(b => b.key === 'boat' && b.owned);
    followBond = Number(data.catalog?.follow_bond || FOLLOW_BOND_FALLBACK);
    applyWeather(data.weather);
    buildInteractables(data); syncDynamic(); ensureLoop();
  }
  function getSelectedPlot() {
    if (!selected || selected.type !== 'plot') return null;
    return selected.plot ? selected.plot.index : null;
  }
  function reactToAction(path, payload, result, before) {
    const labels = {
      '/api/farm/plant': ['🌱 うえたよ！', '🌱'], '/api/farm/harvest': ['とれたよ！', '✨'],
      '/api/farm/gather': ['あつめたよ！', '💪'], '/api/farm/collect-animal': ['とれたよ！', '🎉'],
      '/api/farm/feed-animal': ['たべるよ〜', '🍽️'], '/api/farm/buy-animal': ['あそぼ！', '🐾'],
      '/api/farm/collect-worker': ['おつかれさま！', '👏'], '/api/farm/hire-worker': ['よろしくね！', '🤝'],
      '/api/farm/buy-building': ['できたよ！', '🏠'], '/api/farm/buy-tool': ['手に入れた！', '🛠️'],
      '/api/farm/develop-tool': ['開発できた！', '🔧'], '/api/farm/expand': ['ひろがった！', '🌻'],
      '/api/farm/convert-feed': ['飼料にしたよ', '🌾'], '/api/farm/eat': ['おいしい！', '😋'],
      '/api/farm/fish': ['釣れた！', '🎣'], '/api/farm/tool-action': ['やった！', '🔧'],
      '/api/farm/shop/buy': ['買えたよ！', '🛒'],
      '/api/farm/gift-worker': ['きずなが ふかまった', '💛'], '/api/farm/gift-animal': ['なかよし度 UP！', '💛'],
      '/api/farm/gift-visitor': ['よろこんでるよ！', '💛'], '/api/farm/invite-visitor': ['牧場の仲間だよ！', '🐾'],
    };
    let [text, emoji] = labels[path] || ['よし！', '✨'];
    if (result?.event?.can_follow
      && ['/api/farm/gift-animal', '/api/farm/gift-visitor', '/api/farm/feed-animal'].includes(path)) {
      text = '🐾 ついてくるよ！'; emoji = '💛';
    }
    if (path === '/api/farm/develop-tool' && payload.tool === 'boat') {
      text = 'ボートが できた！ 湖へ いけるよ'; emoji = '🛶';
    } else if (path === '/api/farm/develop-tool' && result) {
      const bp = (result.blueprints || []).find(b => b.key === payload.tool);
      if (bp) { text = `${bp.name} を 開発！`; emoji = bp.emoji || '🔧'; }
    }
    if (path === '/api/farm/harvest' && before) {
      const plot = (before.plots || []).find((p) => p.index === payload.plot);
      if (plot && plot.emoji) text = `${plot.emoji} とれたよ！`;
    } else if (path === '/api/farm/collect-animal' && before) {
      const a = (before.animals || []).find((x) => x.id === payload.animal_id);
      if (a) text = `${a.product_emoji || '✨'} とれたよ！`;
    } else if (path === '/api/farm/gather' && before) {
      const g = (before.gathers || []).find((x) => x.key === payload.spot);
      if (g) text = `${g.emoji} あつめたよ！`;
    }
    say(player.x, player.y - 34, `${emoji} ${text}`, 'happy');
    player.cheer = 0.7;
    burst(player.x, player.y - 20, ['✨', '💫', '♪'], 5);
    const targetId = path === '/api/farm/plant' || path === '/api/farm/harvest' ? `plot-${payload.plot}`
      : path === '/api/farm/gather' ? `gather-${payload.spot}`
        : ['/api/farm/feed-animal', '/api/farm/collect-animal', '/api/farm/gift-animal'].includes(path) ? `animal-${payload.animal_id}`
          : ['/api/farm/gift-visitor', '/api/farm/invite-visitor'].includes(path) ? `visitor-${payload.visitor_id}`
            : path === '/api/farm/hire-worker' || path === '/api/farm/collect-worker' ? `worker-${payload.worker_key}` : null;
    const it = targetId && interactables.find((x) => x.id === targetId);
    if (it) {
      const pos = itemPos(it);
      if (path === '/api/farm/plant') burst(pos.x, pos.y, ['🌱', '✨'], 4);
      if (path === '/api/farm/harvest') burst(pos.x, pos.y, ['🍃', '✨'], 5);
      if (path === '/api/farm/gather') burst(pos.x, pos.y, ['💨', '✨'], 5);
      if (path === '/api/farm/feed-animal') burst(pos.x, pos.y, ['🍃', '💛'], 4);
      if (path === '/api/farm/collect-animal') {
        say(pos.x, pos.y, `${it.animal.product_emoji || '🥚'} どうぞ！`, 'pink');
        const st = anim.get(targetId); if (st) st.happy = 1.2;
      }
      if (path === '/api/farm/hire-worker' || path === '/api/farm/collect-worker') {
        say(pos.x, pos.y, path === '/api/farm/hire-worker' ? 'よろしくね！' : 'おつかれさま！', 'happy');
        burst(pos.x, pos.y, ['✨', '👏', '🤝'], 5);
        const st = anim.get(targetId); if (st) { st.happy = 1.3; st.wave = 1.4; }
      }
      if (path === '/api/farm/gift-animal' || path === '/api/farm/gift-visitor') {
        say(pos.x, pos.y, result?.event?.message || 'ありがとう！', 'pink');
        burst(pos.x, pos.y, ['💛', '🍽️', '✨'], 6);
        const st = anim.get(targetId); if (st) st.happy = 1.4;
      }
      if (path === '/api/farm/invite-visitor') {
        say(pos.x, pos.y, 'ずっと いっしょだよ！', 'happy');
        burst(pos.x, pos.y, ['🐾', '💛', '🎉'], 7);
        const st = anim.get(targetId); if (st) { st.happy = 1.5; st.wave = 1.4; }
      }
    }
  }
  function onEnter() {
    say(player.x, player.y - 34, '🏡 ただいま！', 'happy');
    burst(player.x, player.y - 20, ['✨', '🍀'], 4);
    ensureLoop();
  }

  return {
    updateFromFarm, hidePanel, getSelectedPlot, reactToAction, onEnter, fish,
    travelTo, setAreaListener(fn) { areaListener = fn; refreshArea(); },
    setWorkshopListener(fn) { workshopListener = fn; },
    setHouseListener(fn) { houseListener = fn; },
  };
}
