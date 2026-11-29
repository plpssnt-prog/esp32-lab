// Ricostruzione densa con l'AI per lo Scanner 3D.
// Per ogni foto il modello Depth Anything V2 (gira nel telefono con transformers.js) stima una profondità
// relativa per ogni pixel; i punti del laser che cadono nella foto danno la scala vera (in metri).
// Risultato: migliaia di punti colorati per foto invece di qualche decina per colonna.

const TJS = 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2';
const MODELLO = 'onnx-community/depth-anything-v2-small';
const rad = (g) => g * Math.PI / 180;

// ---------------------------------------------------------------- modello
let pipe = null;
export async function caricaModello(stato = () => {}) {
  if (pipe) return pipe;
  stato('Carico la libreria AI…');
  const T = await import(TJS);
  const prove = [];
  if (navigator.gpu) {
    try {
      const ad = await navigator.gpu.requestAdapter();
      if (ad) prove.push({ device: 'webgpu', dtype: ad.features.has('shader-f16') ? 'fp16' : 'fp32' });
    } catch (e) { /* niente WebGPU */ }
  }
  prove.push({ device: 'wasm', dtype: 'q8' });
  let ultimo = null;
  for (const opz of prove) {
    try {
      const p = await T.pipeline('depth-estimation', MODELLO, {
        ...opz,
        progress_callback: (e) => {
          if (e.status === 'progress' && e.total > 1e6) stato(`Scarico il modello (solo la prima volta)… ${Math.round(e.progress)}%`);
        },
      });
      stato('Modello pronto (' + (opz.device === 'webgpu' ? 'scheda grafica' : 'processore') + ')');
      pipe = p;
      return p;
    } catch (e) { ultimo = e; }
  }
  throw ultimo || new Error('modello non disponibile');
}

// stimatore predefinito: canvas -> { data: Float32Array (disparità, più grande = più vicino), width, height }
async function stimaAI(canvas, stato) {
  const p = await caricaModello(stato);
  const out = await p(canvas);
  const t = out.predicted_depth;
  const [h, w] = t.dims.slice(-2);
  return { data: t.data, width: w, height: h };
}

// ---------------------------------------------------------------- foto
export async function apriFoto(b64) {
  const bin = atob(b64);
  const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  const bmp = await createImageBitmap(new Blob([u8], { type: 'image/jpeg' }));
  const cv = document.createElement('canvas');
  cv.width = bmp.width; cv.height = bmp.height;
  const g = cv.getContext('2d', { willReadFrequently: true });
  g.drawImage(bmp, 0, 0);
  return { canvas: cv, px: g.getImageData(0, 0, cv.width, cv.height).data, W: cv.width, H: cv.height };
}

// ---------------------------------------------------------------- calibrazione: 1/Z = a·D + b
// Se i punti del laser sono tutti alla stessa profondità (un muro di fronte) le due incognite non si
// possono separare: allora uso rapporto = b/a preso dalle altre foto e trovo solo a.
export function calibra(coppie, rapporto = null) {
  if (rapporto !== null) return calibraScala(coppie, rapporto);
  let usa = coppie.slice();
  let a = 0, b = 0;
  for (let giro = 0; giro < 4; giro++) {
    if (usa.length < 6) return null;
    let sx = 0, sy = 0, sxx = 0, sxy = 0;
    for (const [D, Z] of usa) { const y = 1 / Z; sx += D; sy += y; sxx += D * D; sxy += D * y; }
    const n = usa.length, den = n * sxx - sx * sx;
    if (Math.abs(den) < 1e-12) return null;
    a = (n * sxy - sx * sy) / den; b = (sy - a * sx) / n;
    const errori = usa.map(([D, Z]) => { const iz = a * D + b; return iz > 0 ? Math.abs(1 / iz - Z) / Z : 9; });
    const ord = errori.slice().sort((x, y) => x - y);
    const soglia = Math.max(0.08, ord[Math.floor(ord.length * 0.7)] * 2);
    const tieni = usa.filter((_, i) => errori[i] <= soglia);
    if (tieni.length === usa.length) break;
    usa = tieni;
  }
  if (!(a > 0)) return null;
  const Ds = usa.map((c) => c[0]), mD = Ds.reduce((x, y) => x + y, 0) / Ds.length;
  if (Math.sqrt(Ds.reduce((x, y) => x + (y - mD) ** 2, 0) / Ds.length) < Math.abs(mD) * 0.03) return null;   // degenere
  const err = usa.map(([D, Z]) => Math.abs(1 / (a * D + b) - Z) / Z).sort((x, y) => x - y);
  return { a, b, err: err[Math.floor(err.length / 2)], n: usa.length };
}

function calibraScala(coppie, k) {
  // 1/Z = a·(D + k): media robusta di a
  const as = coppie.map(([D, Z]) => 1 / (Z * (D + k))).filter((x) => x > 0 && isFinite(x)).sort((x, y) => x - y);
  if (as.length < 3) return null;
  const a = as[as.length >> 1], b = a * k;
  const err = coppie.map(([D, Z]) => Math.abs(1 / (a * D + b) - Z) / Z).sort((x, y) => x - y);
  return { a, b, err: err[err.length >> 1], n: as.length, solo_scala: true };
}

// ---------------------------------------------------------------- geometria della fotocamera
// stanza: fotocamera sull'asse, guarda verso l'azimut A, orizzontale. s = ±1 dice da che parte cresce l'azimut nella foto.
function baseStanza(A, s) {
  const a = rad(A);
  return { C: [0, 0, 0], F: [Math.sin(a), 0, Math.cos(a)], U: [0, 1, 0], R: [-s * Math.cos(a), 0, s * Math.sin(a)] };
}
// oggetto: fotocamera ferma nel punto del sensore (0, hs, R), guarda verso l'asse del piatto
function baseOggetto(meta) {
  return { C: [0, (meta.hs || 80) / 1000, (meta.R || 200) / 1000], F: [0, 0, -1], U: [0, 1, 0], R: [1, 0, 0] };
}

function puntiLaser(raw) {
  const out = [];
  for (let i = 0; i < raw.length; i += 4) out.push({ az: raw[i] / 10, el: raw[i + 1] / 10, d: raw[i + 2] / 1000 });
  return out;
}

// coppie (disparità, Z vera) dai punti laser che cadono nella foto
function coppie(meta, foto, dep, base, laser, f) {
  const { W, H } = foto, cx = W / 2, cy = H / 2;
  const out = [];
  const oggetto = meta.modo === 'oggetto';
  for (const p of laser) {
    let xc, yc, zc;
    if (oggetto) {
      if (Math.abs(p.az - foto.az) > 0.05) continue;       // il piatto gira: valgono solo i punti di questa colonna
      xc = 0; yc = Math.sin(rad(p.el)); zc = Math.cos(rad(p.el));
    } else {
      const e = rad(p.el), z = rad(p.az);
      const dir = [Math.cos(e) * Math.sin(z), Math.sin(e), Math.cos(e) * Math.cos(z)];
      xc = dir[0] * base.R[0] + dir[2] * base.R[2];
      yc = dir[1];
      zc = dir[0] * base.F[0] + dir[2] * base.F[2];
    }
    if (zc < 0.3) continue;
    const u = Math.round(cx + f * xc / zc), v = Math.round(cy - f * yc / zc);
    if (u < 2 || v < 2 || u >= W - 2 || v >= H - 2) continue;
    const D = dep.data[Math.round(v * dep.height / H) * dep.width + Math.round(u * dep.width / W)];
    out.push([D, p.d * zc]);
  }
  return out;
}

// ---------------------------------------------------------------- ricostruzione
// s: { meta, raw, foto: [{az, b64}] }  ->  { pos, col, n, testo }
export async function densa(s, { stato = () => {}, stima = null, maxPerFoto = 12000 } = {}) {
  const meta = s.meta, oggetto = meta.modo === 'oggetto';
  let fov = meta.fov || 42;
  const passoFoto = meta.foto_ogni || 30;
  const laser = puntiLaser(s.raw);
  const stimatore = stima || globalThis.__stimaProfondita || ((cv) => stimaAI(cv, stato));   // __stimaProfondita: solo per i test
  const foto = [];
  for (let k = 0; k < s.foto.length; k++) {
    stato(`Analizzo la foto ${k + 1} di ${s.foto.length}…`);
    const im = await apriFoto(s.foto[k].b64);
    im.az = s.foto[k].az;
    im.dep = await stimatore(im.canvas, stato);
    foto.push(im);
  }
  // verso della rotazione (solo stanza) e campo visivo vero della fotocamera: provo le combinazioni
  // e tengo quella in cui le foto si accordano meglio con il laser
  stato('Allineo le foto con il laser…');
  const prova = (sg, fv) => {
    let tot = 0, ok = 0;
    for (const im of foto) {
      const f = (im.H / 2) / Math.tan(rad(fv / 2));
      const c = calibra(coppie(meta, im, im.dep, oggetto ? baseOggetto(meta) : baseStanza(im.az, sg), laser, f));
      if (c) { tot += c.err; ok++; }
    }
    return ok ? tot / ok + (foto.length - ok) * 0.05 : 9;
  };
  let verso = 1, migliore = 9;
  for (const sg of oggetto ? [1] : [1, -1]) {
    for (let fv = 24; fv <= 90; fv += 2) {
      const e = prova(sg, fv);
      if (e < migliore - 1e-9 || (Math.abs(e - migliore) < 1e-9 && Math.abs(fv - fov) < 1)) { migliore = e; verso = sg; if (meta.fov_auto !== false) fov = fv; }
    }
  }
  if (meta.fov_auto === false) fov = meta.fov || 42;
  if (migliore >= 9) fov = meta.fov || 42;
  // prima passata: calibrazioni complete; poi le foto difficili con il rapporto b/a delle altre
  const cal = foto.map((im) => {
    const f = (im.H / 2) / Math.tan(rad(fov / 2));
    im.f = f;
    im.base = oggetto ? baseOggetto(meta) : baseStanza(im.az, verso);
    im.coppie = coppie(meta, im, im.dep, im.base, laser, f);
    return calibra(im.coppie);
  });
  const rapporti = cal.filter(Boolean).map((c) => c.b / c.a).sort((x, y) => x - y);
  const k = rapporti.length ? rapporti[rapporti.length >> 1] : 0;
  foto.forEach((im, i) => { if (!cal[i]) cal[i] = calibra(im.coppie, k); });
  const R = (meta.R || 200) / 1000, rmax = R * 0.8;
  const pos = [], col = [];
  const errori = [];
  let scartate = 0;
  for (const [ix, im] of foto.entries()) {
    const { W, H, px, dep, f, base } = im;
    const c = cal[ix];
    if (!c || c.err > 0.35) { scartate++; continue; }
    errori.push(c.err);
    const passo = Math.max(2, Math.ceil(Math.sqrt(W * H / maxPerFoto)));
    const banda = Math.tan(rad(passoFoto / 2 + 4));
    const th = rad(im.az), ct = Math.cos(th), st = Math.sin(th);
    const D = (u, v) => dep.data[Math.min(dep.height - 1, Math.round(v * dep.height / H)) * dep.width + Math.min(dep.width - 1, Math.round(u * dep.width / W))];
    for (let v = passo; v < H - passo; v += passo) {
      for (let u = passo; u < W - passo; u += passo) {
        const xn = (u - W / 2) / f, yn = -(v - H / 2) / f;
        if (!oggetto && Math.abs(xn) > banda) continue;           // le foto vicine coprono il resto
        const iz = c.a * D(u, v) + c.b;
        if (!(iz > 0)) continue;
        // bordi tra oggetti vicini e lontani: lì l'AI sbaglia, salto
        const g = Math.abs(c.a * (D(u + passo, v) - D(u - passo, v))) + Math.abs(c.a * (D(u, v + passo) - D(u, v - passo)));
        if (g > iz * 0.12) continue;
        const Z = 1 / iz;
        if (Z > (oggetto ? 1.5 : 7)) continue;
        const dx = xn * base.R[0] + yn * base.U[0] + base.F[0];
        const dy = xn * base.R[1] + yn * base.U[1] + base.F[1];
        const dz = xn * base.R[2] + yn * base.U[2] + base.F[2];
        let x = base.C[0] + Z * dx, y = base.C[1] + Z * dy, z = base.C[2] + Z * dz;
        if (oggetto) {
          if (Math.hypot(x, z) > rmax || y < 0.004) continue;     // sfondo o piatto
          const x2 = x * ct - z * st, z2 = x * st + z * ct;         // ruoto indietro con il piatto
          x = x2; z = z2;
        }
        const i = (v * W + u) * 4;
        pos.push(x, y, z);
        col.push(px[i] / 255, px[i + 1] / 255, px[i + 2] / 255);
      }
    }
  }
  const media = errori.length ? errori.reduce((a, b) => a + b, 0) / errori.length : 0;
  const testo = errori.length
    ? `AI: ${pos.length / 3} punti da ${errori.length} foto · scarto medio dal laser ${Math.round(media * 100)}% · campo visivo stimato ${fov}°` + (scartate ? ` · ${scartate} foto saltate (troppo pochi punti del laser)` : '')
    : 'AI: nessuna foto utilizzabile (servono punti del laser dentro le foto)';
  return { pos: new Float32Array(pos), col: new Float32Array(col), n: pos.length / 3, testo, verso, fov };
}
