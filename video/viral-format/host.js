// 3D-Moderator im dunklen Studio (eigene Figur, komplett aus Grundformen)
import * as T from 'three';
export function makeHost(canvas) {
  const r = new T.WebGLRenderer({canvas, antialias: true, preserveDrawingBuffer: true});
  r.setSize(1080, 1920, false); r.shadowMap.enabled = true; r.toneMapping = T.ACESFilmicToneMapping; r.toneMappingExposure = 1.15;
  const sc = new T.Scene(); sc.background = new T.Color(0x020203);
  const cam = new T.PerspectiveCamera(24, 1080/1920, .1, 60);
  const M = (c, o = {}) => new T.MeshStandardMaterial({color: c, roughness: .6, ...o});
  const skin = M(0xe9a47c, {roughness: .5}), hair = M(0x2b1a14, {roughness: .75}), hood = M(0x1c2350, {roughness: .85}),
        hood2 = M(0x151a3e, {roughness: .9}), white = M(0xffffff, {roughness: .2}), black = M(0x08080a, {roughness: .25}),
        rubber = M(0x101013, {roughness: .8}), steel = M(0x9a8f7c, {roughness: .3, metalness: .9}), lip = M(0x3a0f12), tongue = M(0xd6566a), wood = M(0x9a5a2c, {roughness: .55});
  const add = (p, g, m, x = 0, y = 0, z = 0, sx = 1, sy = sx, sz = sx) => { const o = new T.Mesh(g, m); o.position.set(x, y, z); o.scale.set(sx, sy, sz); o.castShadow = o.receiveShadow = true; p.add(o); return o; };
  const sph = new T.SphereGeometry(1, 48, 32), G = () => new T.Group();
  const limb = (p, a, b, rad, m) => { const A = new T.Vector3(...a), B = new T.Vector3(...b), d = B.clone().sub(A); const o = add(p, new T.CapsuleGeometry(rad, d.length(), 10, 24), m); o.position.copy(A).addScaledVector(d, .5); o.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), d.normalize()); return o; };
  const body = G(); sc.add(body);
  add(body, sph, hood, 0, -1.75, -.1, 1.28, 1.35, .72);
  add(body, sph, hood, -.92, -1.2, -.1, .55, .5, .52); add(body, sph, hood, .92, -1.2, -.1, .55, .5, .52);
  add(body, new T.TorusGeometry(.5, .17, 20, 48), hood2, 0, -.88, -.02, 1.12, 1, .9).rotation.x = 1.25;
  add(body, sph, white, 0, -1.0, .2, .36, .3, .34);
  add(body, new T.CylinderGeometry(.27, .3, .5, 32), skin, 0, -.82, .02);
  for (const s of [-1, 1]) limb(body, [s*.2, -1.2, .56], [s*.24, -1.7, .66], .022, white);
  // Kopf
  const head = G(); body.add(head);
  add(head, sph, skin, 0, 0, 0, .74, .8, .7); add(head, sph, skin, 0, -.28, .08, .6, .5, .58);
  for (const s of [-1, 1]) add(head, sph, skin, s*.74, -.06, -.02, .13, .19, .1);
  add(head, sph, skin, 0, -.12, .72, .115, .1, .12);
  add(head, sph, hair, 0, .24, -.16, .8, .72, .68);
  [[-.5,.6,.22,.27],[-.24,.74,.36,.3],[.06,.82,.4,.33],[.36,.76,.34,.3],[.58,.58,.2,.25],[.2,.94,.14,.32],[-.2,.88,.08,.32]].forEach(([x,y,z,k]) => add(head, sph, hair, x, y, z, k*1.15, k*.85, k));
  for (const s of [-1, 1]) add(head, sph, hair, s*.7, .14, .08, .1, .24, .2);
  const eyes = [], lids = [], brows = [];
  for (const s of [-1, 1]) {
    const e = G(); e.position.set(s*.27, .08, .585); head.add(e);
    add(e, sph, white, 0, 0, 0, .17, .2, .1);
    const p = add(e, sph, black, 0, 0, .075, .088, .105, .045); add(p, sph, new T.MeshBasicMaterial({color: 0xffffff}), .35, .4, .85, .26, .24, .2); eyes.push(p);
    lids.push(add(e, sph, skin, 0, .16, .02, .19, .1, .13));
    add(e, new T.TorusGeometry(.235, .022, 14, 48), black, 0, 0, .13);
    const b = add(head, new T.CapsuleGeometry(.036, .22, 8, 16), hair, s*.28, .4, .64); b.rotation.z = Math.PI/2 + -s*.1; brows.push(b);
    limb(head, [s*.5, .1, .7], [s*.72, .06, .05], .018, black);
  }
  limb(head, [-.045, .1, .73], [.045, .1, .73], .018, black);
  const mouth = add(head, sph, lip, 0, -.42, .6, .17, .05, .07), tg = add(head, sph, tongue, 0, -.47, .625, .1, .03, .045);
  const teeth = add(head, sph, white, 0, -.385, .628, .12, .022, .04);
  // Arme
  const arms = [-1, 1].map(s => { const g = G(); body.add(g); const up = limb(g, [s*1.05, -1.3, 0], [s*1.2, -2.2, .5], .3, hood);
    const fore = G(); fore.position.set(s*1.2, -2.2, .5); g.add(fore);
    limb(fore, [0, 0, 0], [-s*.62, .02, .72], .23, hood); limb(fore, [-s*.6, .02, .7], [-s*.7, .03, .82], .17, skin);
    const h = G(); h.position.set(-s*.76, .06, .92); fore.add(h); add(h, sph, skin, 0, 0, 0, .2, .16, .2);
    for (let i = 0; i < 4; i++) limb(h, [-s*(.02+i*.0), .1-i*.075, .1], [-s*.24, .13-i*.085, .24], .05, skin);
    limb(h, [-s*.02, .12, -.02], [-s*.1, .32, .04], .055, skin); return {fore, h, s}; });
  // Tisch und Mikrofon
  add(sc, new T.BoxGeometry(9, .2, 4), wood, 0, -2.52, 2.2);
  const mic = G(); mic.position.set(.1, -1.52, 1.5); mic.rotation.z = -.06; sc.add(mic);
  add(mic, new T.CapsuleGeometry(.17, .42, 16, 32), rubber, 0, .1, 0); add(mic, new T.CylinderGeometry(.15, .15, .5, 32), black, 0, -.42, 0); add(mic, new T.TorusGeometry(.155, .014, 10, 40), steel, 0, -.18, 0).rotation.x = Math.PI/2;
  limb(sc, [-1.6, -1.05, 1.35], [-.1, -1.72, 1.45], .042, black); limb(sc, [-1.6, -1.17, 1.35], [-.1, -1.82, 1.45], .022, steel); add(sc, sph, steel, -.12, -1.76, 1.47, .08);
  // Licht: warmes Hauptlicht, Kanten in den FormatFix-Farben
  const key = new T.SpotLight(0xfff0dd, 75, 20, .6, .8); key.position.set(2.2, 2.6, 5); key.castShadow = true; key.shadow.mapSize.set(1024, 1024); key.shadow.bias = -.002; key.shadow.radius = 6; key.target.position.set(0, -.6, 0); sc.add(key, key.target);
  const rim = (c, x, i) => { const l = new T.PointLight(c, i, 9); l.position.set(x, 1.1, -1.7); sc.add(l); }; rim(0x25d8ff, -2.5, 38); rim(0xff3fc0, 2.5, 34);
  sc.add(new T.HemisphereLight(0x7080b0, 0x201008, .3));
  const n = (t, a) => Math.sin(t*1.3+a)*.5 + Math.sin(t*2.17+a*2.3)*.3 + Math.sin(t*.71+a*3.1)*.2;
  return (t, m, {low = 0, zoom = 1, raise = 0} = {}) => {
    body.rotation.set(n(t, 5)*.02, n(t, 1)*.06, n(t, 2)*.02);
    head.rotation.set(n(t*1.5, 3)*.08 + m*.05, n(t*.9, 4)*.2, n(t, 6)*.06); head.position.y = n(t*2, 7)*.02;
    const open = .012 + m*.11; mouth.scale.set(.185 - m*.035, open, .07); mouth.position.y = -.41 - m*.03;
    tg.visible = teeth.visible = m > .3; tg.position.y = -.44 - m*.07;
    const k = (t + .4*Math.sin(t*.37)) % 3.3, bl = k < .14 ? Math.sin(k/.14*Math.PI) : 0;
    lids.forEach(l => { l.scale.y = .04 + bl*.2; l.position.y = .205 - bl*.165; l.position.z = .02 + bl*.03; });
    eyes.forEach(e => { e.position.x = n(t*.6, 9)*.02 - head.rotation.y*.1; });
    brows.forEach((b, i) => b.position.y = .41 + Math.max(0, n(t*1.7, 8))*.06);
    arms.forEach(({fore, h, s}) => { const up = s > 0 ? raise : 0; const w = .45 + m*.4;
      fore.rotation.set(-.1 - Math.max(0, n(t*1.6, s))*.22*w - up*1.0, n(t*1.2, s*2)*.14, s*n(t*1.8, s*3)*.08 + s*up*.12); fore.position.x = s*(1.2 + up*.3); h.rotation.set(n(t*2.4, s)*.25, n(t*2, s*4)*.25, up*.2); });
    cam.position.set(n(t*.25, 1)*.04, -.45, 13.6/zoom); cam.lookAt(0, -.62, 0); cam.setViewOffset(1080, 1920, 0, -150-low*190, 1080, 1920);
    r.render(sc, cam);
  };
}
