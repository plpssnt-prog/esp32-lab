// Widget «scan3d»: nuvola di punti 3D del progetto Scanner 3D.
// Riceve dalla scheda: 'scan' {modo, passo, R, hs, n, id} all'inizio e {fine, punti} alla fine,
// 'p3d' [[az*10, el*10, mm, 0xRRGGBB | -1], ...] una colonna alla volta, 'progresso' (%),
// 'foto3d' {i, az, k, n, d} foto JPEG a pezzi (base64) per la ricostruzione densa con l'AI (scan3d-ai.js).
// La trasformazione in 3D si fa qui; visore WebGL senza librerie, export PLY/OBJ, archivio online.
import { h } from './widgets.js';
import { isApp } from './native.js';
import { densa } from './scan3d-ai.js';

const LOCALE = 'scan3d-ultima';
let corrente = null;               // { meta, raw: [az10, el10, mm, rgb, ...], foto: [{az, b64}], nome, fonte, ai }

const vuota = (meta = { modo: 'stanza', passo: 5, R: 200, hs: 80 }) => ({ meta, raw: [], foto: [], nome: '', fonte: 'scheda', ai: null });

function leggiLocale() {
  try { const s = JSON.parse(localStorage.getItem(LOCALE)); if (s && Array.isArray(s.raw)) return s; } catch (e) { /* */ }
  return null;
}
function salvaLocale(s) {
  const { ai, ...resto } = s;            // la nuvola AI si ricalcola dalle foto
  try { localStorage.setItem(LOCALE, JSON.stringify(resto)); return; } catch (e) { /* troppo grande */ }
  try { localStorage.setItem(LOCALE, JSON.stringify({ ...resto, foto: [] })); } catch (e) { /* spazio pieno: pazienza */ }
}

// ---------------------------------------------------------------- geometria
// Restituisce i punti in metri, asse y verso l'alto: { pos: Float32Array, rgb: Float32Array(-1 = senza colore), n }
export function nuvola(s, specchio = false) {
  const { meta, raw } = s;
  const N = raw.length / 4;
  const pos = new Float32Array(N * 3), rgb = new Float32Array(N * 3);
  const R = (meta.R || 200) / 1000, hs = (meta.hs || 80) / 1000;
  const oggetto = meta.modo === 'oggetto';
  const rmax = R * 0.8;
  let n = 0;
  for (let i = 0; i < raw.length; i += 4) {
    const az = raw[i] / 10 * Math.PI / 180, el = raw[i + 1] / 10 * Math.PI / 180, d = raw[i + 2] / 1000, c = raw[i + 3];
    let x, y, z;
    if (oggetto) {
      if (d < 0.03) continue;
      const wy = hs + d * Math.sin(el), wz = R - d * Math.cos(el);   // punto visto dal sensore fermo
      if (Math.abs(wz) > rmax || wy < 0.004) continue;                // sfondo oltre il piatto o il piatto stesso
      x = -wz * Math.sin(az); y = wy; z = wz * Math.cos(az);           // ruoto indietro insieme al piatto
    } else {
      if (d < 0.05 || d > 6) continue;
      x = d * Math.cos(el) * Math.sin(az); y = d * Math.sin(el); z = d * Math.cos(el) * Math.cos(az);
    }
    if (specchio) x = -x;
    pos[n * 3] = x; pos[n * 3 + 1] = y; pos[n * 3 + 2] = z;
    if (c >= 0) { rgb[n * 3] = (c >> 16 & 255) / 255; rgb[n * 3 + 1] = (c >> 8 & 255) / 255; rgb[n * 3 + 2] = (c & 255) / 255; }
    else rgb[n * 3] = -1;
    n++;
  }
  return { pos: pos.subarray(0, n * 3), rgb: rgb.subarray(0, n * 3), n, oggetto };
}

function limiti(pos) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < pos.length; i += 3) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], pos[i + k]); hi[k] = Math.max(hi[k], pos[i + k]); }
  return pos.length ? { lo, hi } : { lo: [-1, -1, -1], hi: [1, 1, 1] };
}

// colore secondo l'altezza: blu in basso, rosso in alto
function tinta(t) {
  const hh = (1 - Math.max(0, Math.min(1, t))) * 240 / 60, x = 1 - Math.abs(hh % 2 - 1);
  const [r, g, b] = hh < 1 ? [1, x, 0] : hh < 2 ? [x, 1, 0] : hh < 3 ? [0, 1, x] : [0, x, 1];
  return [r * 0.85 + 0.05, g * 0.85 + 0.05, b * 0.85 + 0.05];
}

export function colori(nv, modo, lim) {
  const out = new Float32Array(nv.n * 3);
  const y0 = lim.lo[1], dy = Math.max(1e-6, lim.hi[1] - lim.lo[1]);
  for (let i = 0; i < nv.n; i++) {
    const c = nv.rgb[i * 3] < 0 || modo === 'altezza' ? tinta((nv.pos[i * 3 + 1] - y0) / dy) : [nv.rgb[i * 3], nv.rgb[i * 3 + 1], nv.rgb[i * 3 + 2]];
    out.set(c, i * 3);
  }
  return out;
}

// ---------------------------------------------------------------- export
export function ply(nv, col) {
  const righe = ['ply', 'format ascii 1.0', 'comment ESP32 Lab - Scanner 3D (metri)', 'element vertex ' + nv.n,
    'property float x', 'property float y', 'property float z', 'property uchar red', 'property uchar green', 'property uchar blue', 'end_header'];
  for (let i = 0; i < nv.n; i++) {
    const p = nv.pos, k = i * 3;
    righe.push(`${p[k].toFixed(4)} ${p[k + 1].toFixed(4)} ${p[k + 2].toFixed(4)} ${Math.round(col[k] * 255)} ${Math.round(col[k + 1] * 255)} ${Math.round(col[k + 2] * 255)}`);
  }
  return righe.join('\n') + '\n';
}

export function obj(nv, col) {
  const righe = ['# ESP32 Lab - Scanner 3D (metri, colori per vertice)', 'o scansione'];
  for (let i = 0; i < nv.n; i++) {
    const p = nv.pos, k = i * 3;
    righe.push(`v ${p[k].toFixed(4)} ${p[k + 1].toFixed(4)} ${p[k + 2].toFixed(4)} ${col[k].toFixed(3)} ${col[k + 1].toFixed(3)} ${col[k + 2].toFixed(3)}`);
  }
  righe.push('p ' + Array.from({ length: nv.n }, (_, i) => i + 1).join(' '));
  return righe.join('\n') + '\n';
}

async function scarica(nome, testo, tipo) {
  const blob = new Blob([testo], { type: tipo });
  if (isApp && navigator.canShare) {
    const f = new File([blob], nome, { type: tipo });
    if (navigator.canShare({ files: [f] })) { await navigator.share({ files: [f], title: nome }); return; }
  }
  const a = h('a', { href: URL.createObjectURL(blob), download: nome });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

// ---------------------------------------------------------------- matrici 4x4 (colonne, come WebGL)
const mul = (a, b) => {
  const o = new Float32Array(16);
  for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
    let s = 0;
    for (let k = 0; k < 4; k++) s += a[k * 4 + j] * b[i * 4 + k];
    o[i * 4 + j] = s;
  }
  return o;
};
const prospettiva = (fov, asp, n, f) => {
  const t = 1 / Math.tan(fov / 2);
  return new Float32Array([t / asp, 0, 0, 0, 0, t, 0, 0, 0, 0, (f + n) / (n - f), -1, 0, 0, 2 * f * n / (n - f), 0]);
};
const guarda = (e, c, u) => {
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const norm = (v) => { const l = Math.hypot(...v) || 1; return v.map((x) => x / l); };
  const cr = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const z = norm(sub(e, c)), x = norm(cr(u, z)), y = cr(z, x);
  return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, e), -dot(y, e), -dot(z, e), 1]);
};

// ---------------------------------------------------------------- visore WebGL
function visore(canvas) {
  const gl = canvas.getContext('webgl', { antialias: true, preserveDrawingBuffer: true });
  if (!gl) return null;
  const sh = (tipo, src) => {
    const s = gl.createShader(tipo); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    return s;
  };
  const prog = gl.createProgram();
  gl.attachShader(prog, sh(gl.VERTEX_SHADER, `attribute vec3 p;attribute vec3 c;uniform mat4 m;uniform float s;varying vec3 v;
    void main(){gl_Position=m*vec4(p,1.);gl_PointSize=max(1.5,s/gl_Position.w);v=c;}`));
  gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, `precision mediump float;varying vec3 v;uniform float tondo;
    void main(){if(tondo>.5){vec2 q=gl_PointCoord-.5;if(dot(q,q)>.25)discard;}gl_FragColor=vec4(v,1.);}`));
  gl.linkProgram(prog);
  gl.useProgram(prog);
  const L = { p: gl.getAttribLocation(prog, 'p'), c: gl.getAttribLocation(prog, 'c'), m: gl.getUniformLocation(prog, 'm'), s: gl.getUniformLocation(prog, 's'), t: gl.getUniformLocation(prog, 'tondo') };
  const buf = () => ({ p: gl.createBuffer(), c: gl.createBuffer(), n: 0 });
  const punti = buf(), griglia = buf();
  const carica = (b, pos, col) => {
    gl.bindBuffer(gl.ARRAY_BUFFER, b.p); gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, b.c); gl.bufferData(gl.ARRAY_BUFFER, col, gl.STATIC_DRAW);
    b.n = pos.length / 3;
  };
  const vista = { yaw: 0.7, pitch: 0.55, dist: 3, base: 3, t: [0, 0, 0], px: 3 };
  let sporco = true;
  const disegna = () => {
    sporco = false;
    const dpr = window.devicePixelRatio || 1;
    const W = Math.max(1, Math.round(canvas.clientWidth * dpr)), H = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
    gl.viewport(0, 0, W, H);
    gl.clearColor(0.973, 0.98, 0.988, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    const cp = Math.cos(vista.pitch), e = [vista.t[0] + vista.dist * cp * Math.sin(vista.yaw), vista.t[1] + vista.dist * Math.sin(vista.pitch), vista.t[2] + vista.dist * cp * Math.cos(vista.yaw)];
    const m = mul(prospettiva(0.9, W / H, vista.dist / 200, vista.dist * 20), guarda(e, vista.t, [0, 1, 0]));
    gl.uniformMatrix4fv(L.m, false, m);
    gl.uniform1f(L.s, vista.px * dpr * vista.base);
    for (const [b, modo] of [[griglia, gl.LINES], [punti, gl.POINTS]]) {
      if (!b.n) continue;
      gl.uniform1f(L.t, modo === gl.POINTS ? 1 : 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, b.p); gl.enableVertexAttribArray(L.p); gl.vertexAttribPointer(L.p, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, b.c); gl.enableVertexAttribArray(L.c); gl.vertexAttribPointer(L.c, 3, gl.FLOAT, false, 0, 0);
      gl.drawArrays(modo, 0, b.n);
    }
  };
  const ridisegna = () => { if (!sporco) { sporco = true; requestAnimationFrame(disegna); } };
  sporco = false;

  // gesti: un dito ruota, due dita zoom e spostamento, rotella zoom, doppio tocco ricentra
  const dita = new Map();
  let prec = null;
  const stato = () => {
    const v = [...dita.values()];
    if (v.length === 1) return { x: v[0].x, y: v[0].y, d: 0 };
    return { x: (v[0].x + v[1].x) / 2, y: (v[0].y + v[1].y) / 2, d: Math.hypot(v[0].x - v[1].x, v[0].y - v[1].y) };
  };
  const sposta = (dx, dy) => {
    const k = vista.dist * 0.9 / canvas.clientHeight;
    const rx = [Math.cos(vista.yaw), 0, -Math.sin(vista.yaw)];
    const up = [-Math.sin(vista.pitch) * Math.sin(vista.yaw), Math.cos(vista.pitch), -Math.sin(vista.pitch) * Math.cos(vista.yaw)];
    for (let i = 0; i < 3; i++) vista.t[i] += (-dx * rx[i] + dy * up[i]) * k;
  };
  canvas.addEventListener('pointerdown', (e) => { canvas.setPointerCapture(e.pointerId); dita.set(e.pointerId, { x: e.clientX, y: e.clientY }); prec = stato(); });
  canvas.addEventListener('pointermove', (e) => {
    if (!dita.has(e.pointerId)) return;
    dita.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const s = stato();
    if (prec && dita.size === 1 && !e.shiftKey) {
      vista.yaw -= (s.x - prec.x) * 0.01;
      vista.pitch = Math.max(-1.5, Math.min(1.5, vista.pitch + (s.y - prec.y) * 0.01));
    } else if (prec && dita.size === 1) sposta(s.x - prec.x, s.y - prec.y);
    else if (prec && dita.size >= 2 && prec.d) {
      vista.dist = Math.max(vista.base / 50, Math.min(vista.base * 10, vista.dist * prec.d / Math.max(1, s.d)));
      sposta(s.x - prec.x, s.y - prec.y);
    }
    prec = s;
    ridisegna();
  });
  const su = (e) => { dita.delete(e.pointerId); prec = dita.size ? stato() : null; };
  canvas.addEventListener('pointerup', su);
  canvas.addEventListener('pointercancel', su);
  canvas.addEventListener('wheel', (e) => {
    e.preventDefault();
    vista.dist = Math.max(vista.base / 50, Math.min(vista.base * 10, vista.dist * Math.exp(e.deltaY * 0.001)));
    ridisegna();
  }, { passive: false });

  return {
    vista, ridisegna,
    punti(pos, col) { carica(punti, pos, col); ridisegna(); },
    griglia(pos, col) { carica(griglia, pos, col); ridisegna(); },
    inquadra(lim, oggetto) {
      vista.t = [0, 1, 2].map((k) => (lim.lo[k] + lim.hi[k]) / 2);
      const r = Math.max(oggetto ? 0.05 : 0.5, Math.hypot(lim.hi[0] - lim.lo[0], lim.hi[1] - lim.lo[1], lim.hi[2] - lim.lo[2]) / 2);
      vista.dist = vista.base = r * 2.2;
      vista.yaw = 0.7; vista.pitch = oggetto ? 0.35 : 0.8;
      ridisegna();
    },
  };
}

// griglia sul pavimento (o sul piatto) e un segno dove sta lo scanner
function linee(lim, oggetto) {
  const passo = oggetto ? 0.02 : 0.5;
  const y = oggetto ? 0 : lim.lo[1];
  const x0 = Math.floor(Math.min(lim.lo[0], 0) / passo) * passo, x1 = Math.ceil(Math.max(lim.hi[0], 0) / passo) * passo;
  const z0 = Math.floor(Math.min(lim.lo[2], 0) / passo) * passo, z1 = Math.ceil(Math.max(lim.hi[2], 0) / passo) * passo;
  const p = [], c = [];
  const riga = (a, b, col) => { p.push(...a, ...b); c.push(...col, ...col); };
  const G = [0.82, 0.84, 0.88];
  for (let x = x0; x <= x1 + 1e-6; x += passo) riga([x, y, z0], [x, y, z1], G);
  for (let z = z0; z <= z1 + 1e-6; z += passo) riga([x0, y, z], [x1, y, z], G);
  const s = passo * 0.6, R = [0.86, 0.15, 0.15];
  if (oggetto) { riga([0, 0, 0], [0, Math.max(0.05, lim.hi[1]), 0], R); }      // asse del piatto
  else { riga([-s, 0, 0], [s, 0, 0], R); riga([0, -s, 0], [0, s, 0], R); riga([0, 0, -s], [0, 0, s * 2], R); } // scanner (verso l'avvio: +z)
  return [new Float32Array(p), new Float32Array(c)];
}

const misura = (m) => (m >= 1 ? m.toFixed(2).replace('.', ',') + ' m' : Math.round(m * 100) + ' cm');
const quando = (ts) => new Date(ts).toLocaleString('it-IT', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });

// ---------------------------------------------------------------- il widget
export function buildScan3d(w, ctx, on, cleanups) {
  if (!corrente) { corrente = leggiLocale() || vuota(); corrente.fonte = corrente.raw.length ? 'telefono' : 'scheda'; }
  const canvas = h('canvas', { class: 'scan3d-canvas', 'aria-label': 'Vista 3D della scansione' });
  const info = h('p', { class: 'hint' }, '');
  const barra = h('div', { class: 'bar', hidden: '' }, h('div'));
  const lista = h('div', { class: 'scan3d-lista', hidden: '' });
  const nome = h('input', { type: 'text', placeholder: 'Nome della scansione', maxlength: 60 });
  let modoColori = 'foto', specchio = false, nv = null, col = null, lim = null, timer = null, inquadrata = false, conAI = true, occupato = false;
  const pezzi = new Map();          // foto in arrivo: i -> {az, n, parti}
  const statoAI = h('p', { class: 'hint' }, '');

  let v = null;
  try { v = visore(canvas); } catch (e) { info.textContent = 'Errore WebGL: ' + e.message; }

  const aggiorna = (reinquadra) => {
    timer = null;
    nv = nuvola(corrente, specchio);
    lim = limiti(nv.pos);
    col = colori(nv, modoColori, lim);
    const ai = conAI && corrente.ai;
    if (ai && ai.n) {                      // unisco i punti dell'AI a quelli del laser
      const p = new Float32Array((nv.n + ai.n) * 3), c = new Float32Array((nv.n + ai.n) * 3);
      p.set(nv.pos); c.set(col);
      const q = ai.pos.slice();
      if (specchio) for (let i = 0; i < q.length; i += 3) q[i] = -q[i];
      p.set(q, nv.n * 3);
      const ca = modoColori === 'altezza' ? colori({ n: ai.n, pos: q, rgb: new Float32Array(ai.n * 3).fill(-1) }, 'altezza', lim) : ai.col;
      c.set(ca, nv.n * 3);
      nv = { pos: p, rgb: c, n: nv.n + ai.n, oggetto: nv.oggetto };
      col = c;
    }
    const m = corrente.meta;
    const dim = nv.n ? ` · ${misura(lim.hi[0] - lim.lo[0])} × ${misura(lim.hi[2] - lim.lo[2])} × alt. ${misura(lim.hi[1] - lim.lo[1])}` : '';
    const nf = (corrente.foto || []).length;
    info.textContent = (corrente.nome ? corrente.nome + ' · ' : '') + `${nv.n} punti` + (nf ? ` · ${nf} foto` : '') + ` · ${m.modo === 'oggetto' ? 'oggetto' : 'stanza'} · passo ${m.passo || '?'}°` + dim
      + (nv.n ? '' : ' — premi «Avvia la scansione» o apri una scansione salvata.');
    if (!v) return;
    v.punti(nv.pos, col);
    v.griglia(...linee(lim, nv.oggetto));
    if (reinquadra || (!inquadrata && nv.n > 20)) { v.inquadra(lim, nv.oggetto); inquadrata = nv.n > 20; }
  };
  const presto = () => { if (!timer) timer = setTimeout(() => aggiorna(false), 250); };
  cleanups.push(() => clearTimeout(timer));

  on('scan', (m) => {
    if (!m || typeof m !== 'object') return;
    if (m.fine) {
      barra.hidden = true;
      corrente.nome = corrente.nome || (corrente.meta.modo === 'oggetto' ? 'Oggetto ' : 'Stanza ') + quando(Date.now());
      nome.value = corrente.nome;
      salvaLocale(corrente);
      aggiorna(true);
      return;
    }
    corrente = vuota({ modo: m.modo, passo: m.passo, R: m.R, hs: m.hs, n: m.n, id: m.id, fov: m.fov, foto_ogni: m.foto_ogni });
    pezzi.clear(); statoAI.textContent = '';
    inquadrata = false;
    barra.hidden = false; barra.firstChild.style.width = '0%';
    nome.value = '';
    aggiorna(true);
  });
  on('p3d', (pts) => {
    if (!Array.isArray(pts)) return;
    if (corrente.fonte !== 'scheda') { corrente = vuota(corrente.meta); inquadrata = false; }
    for (const p of pts) if (Array.isArray(p) && p.length >= 3) corrente.raw.push(p[0] | 0, p[1] | 0, p[2] | 0, p.length > 3 ? p[3] | 0 : -1);
    presto();
  });
  on('foto3d', (m) => {
    if (!m || typeof m.d !== 'string') return;
    let f = pezzi.get(m.i);
    if (!f) { f = { az: m.az / 10, n: m.n, parti: [] }; pezzi.set(m.i, f); }
    f.parti[m.k] = m.d;
    if (f.parti.filter((x) => x !== undefined).length === f.n) {
      pezzi.delete(m.i);
      corrente.foto = corrente.foto || [];
      corrente.foto.push({ az: f.az, b64: f.parti.join('') });
      presto();
    }
  });
  on('progresso', (x) => { barra.hidden = x >= 100; barra.firstChild.style.width = x + '%'; });

  const net = () => ctx.net && ctx.net();
  const api = (path, opt) => {
    const n = net();
    return fetch(`/api/${path}${path.includes('?') ? '&' : '?'}dev=${n.dev}&key=${n.key}`, opt).then(async (r) => {
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || 'errore ' + r.status);
      return j;
    });
  };
  const avviso = (t) => { info.textContent = t; };

  const btn = (t, f, cls = 'btn ghost small') => h('button', { class: cls, onclick: f }, t);
  const bColori = btn('Colori: foto', () => { modoColori = modoColori === 'foto' ? 'altezza' : 'foto'; bColori.textContent = 'Colori: ' + modoColori; aggiorna(false); });

  const mostraLista = async () => {
    if (!lista.hidden) { lista.hidden = true; return; }
    lista.hidden = false;
    lista.replaceChildren(h('p', { class: 'hint' }, 'Carico…'));
    const righe = [];
    const loc = leggiLocale();
    if (loc && loc.raw.length) {
      righe.push(h('div', { class: 'scan3d-voce' }, h('span', {}, h('b', {}, loc.nome || 'Ultima scansione'), h('small', {}, ` · ${loc.raw.length / 4} misure · su questo telefono`)),
        btn('Apri', () => { corrente = { ...loc, foto: loc.foto || [], ai: null }; corrente.fonte = 'telefono'; nome.value = loc.nome || ''; lista.hidden = true; aggiorna(true); })));
    }
    if (!net()) righe.push(h('p', { class: 'hint' }, 'Per l’archivio online attiva Internet nella pagina Scheda.'));
    else {
      try {
        const { scans } = await api('scans');
        if (!scans.length) righe.push(h('p', { class: 'hint' }, 'Nessuna scansione salvata online.'));
        for (const s of scans) {
          righe.push(h('div', { class: 'scan3d-voce' },
            h('span', {}, h('b', {}, s.name), h('small', {}, ` · ${quando(s.ts)} · ${s.n} misure · ${s.modo}`)),
            h('span', { class: 'btn-row' },
              btn('Apri', async () => {
                try {
                  const d = await api('scan?id=' + s.id);
                  corrente = { meta: { modo: d.modo, passo: d.passo, R: d.R, hs: d.hs, fov: d.fov, foto_ogni: d.foto_ogni }, raw: d.pts, foto: d.foto || [], nome: d.name, fonte: 'online', ai: null };
                  nome.value = d.name; lista.hidden = true; aggiorna(true);
                } catch (e) { avviso('Non riesco ad aprirla: ' + e.message); }
              }),
              btn('Elimina', async () => {
                if (!confirm('Eliminare «' + s.name + '» dall’archivio online?')) return;
                try { await api('scan/del', { method: 'POST', body: JSON.stringify({ id: s.id }) }); lista.hidden = true; mostraLista(); } catch (e) { avviso(e.message); }
              }))));
        }
      } catch (e) { righe.push(h('p', { class: 'hint' }, 'Archivio non raggiungibile: ' + e.message)); }
    }
    lista.replaceChildren(...righe);
  };

  const salvaOnline = async () => {
    if (!corrente.raw.length) { avviso('Non c’è ancora niente da salvare.'); return; }
    if (!net()) { avviso('Per salvare online attiva Internet nella pagina Scheda.'); return; }
    const m = corrente.meta;
    corrente.nome = nome.value.trim() || corrente.nome || 'Scansione ' + quando(Date.now());
    nome.value = corrente.nome;
    try {
      await api('scan', { method: 'POST', body: JSON.stringify({ name: corrente.nome, modo: m.modo, passo: m.passo, R: m.R, hs: m.hs, fov: m.fov, foto_ogni: m.foto_ogni, pts: corrente.raw, foto: corrente.foto || [] }) });
      salvaLocale(corrente);
      avviso('Salvata online: «' + corrente.nome + '» (' + nv.n + ' punti).');
    } catch (e) { avviso('Salvataggio non riuscito: ' + e.message); }
  };

  const file = (est) => {
    if (!nv || !nv.n) { avviso('Non c’è ancora niente da esportare.'); return; }
    const base = (nome.value.trim() || corrente.nome || 'scansione').replace(/[^\w\- àèéìòù]+/gi, '').trim().replace(/\s+/g, '-') || 'scansione';
    const testo = est === 'ply' ? ply(nv, col) : obj(nv, col);
    scarica(base + '.' + est, testo, est === 'ply' ? 'application/octet-stream' : 'text/plain').catch((e) => avviso(e.message));
  };

  const bMostra = btn('Mostra: laser + AI', () => { conAI = !conAI; bMostra.textContent = conAI ? 'Mostra: laser + AI' : 'Mostra: solo laser'; aggiorna(false); });
  const ricostruisci = async () => {
    if (occupato) return;
    if (!(corrente.foto || []).length) { statoAI.textContent = 'Nessuna foto: attiva «Foto per la ricostruzione con AI» e rifai la scansione.'; return; }
    if (!corrente.raw.length) { statoAI.textContent = 'Servono anche i punti del laser.'; return; }
    occupato = true;
    try {
      const r = await densa(corrente, { stato: (t) => { statoAI.textContent = t; } });
      corrente.ai = r;
      conAI = true; bMostra.textContent = 'Mostra: laser + AI';
      statoAI.textContent = r.testo;
      aggiorna(true);
    } catch (e) {
      statoAI.textContent = 'Ricostruzione AI non riuscita: ' + (e && e.message || e) + ' (serve Internet la prima volta, per scaricare il modello).';
    } finally { occupato = false; }
  };
  const el = h('div', { class: 'w w-scan3d' },
    w.label ? h('div', { class: 'w-label' }, w.label) : null,
    v ? canvas : h('p', { class: 'hint' }, 'Questo browser non supporta WebGL: puoi comunque esportare i file.'),
    barra, info,
    h('div', { class: 'btn-row' },
      btn('Ricentra', () => aggiorna(true)), bColori,
      btn('Punti −', () => { if (v) { v.vista.px = Math.max(1, v.vista.px - 1); v.ridisegna(); } }),
      btn('Punti +', () => { if (v) { v.vista.px = Math.min(12, v.vista.px + 1); v.ridisegna(); } }),
      btn('Specchia', () => { specchio = !specchio; aggiorna(false); })),
    h('div', { class: 'btn-row' }, btn('Ricostruzione densa (AI)', ricostruisci, 'btn small'), bMostra),
    statoAI,
    h('div', { class: 'row' }, nome),
    h('div', { class: 'btn-row' },
      btn('Scarica PLY', () => file('ply'), 'btn small'), btn('Scarica OBJ', () => file('obj'), 'btn small'),
      btn('Salva online', salvaOnline, 'btn small'), btn('Scansioni salvate', mostraLista)),
    lista,
    h('p', { class: 'hint' }, 'Un dito ruota, due dita ingrandiscono e spostano (sul PC: rotella e Maiusc + trascina). I file PLY e OBJ si aprono con MeshLab, Blender o CloudCompare.'),
  );
  nome.value = corrente.nome || '';
  if (v && typeof ResizeObserver !== 'undefined') {
    const ro = new ResizeObserver(() => v.ridisegna());
    ro.observe(canvas);
    cleanups.push(() => ro.disconnect());
  }
  requestAnimationFrame(() => aggiorna(true));
  return el;
}
