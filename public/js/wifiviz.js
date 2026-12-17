// Disegni per il sensore Wi-Fi (CSI): sagoma animata e cascata del segnale.
// La sagoma NON indica la posizione vera della persona (con una scheda sola non si puo'):
// mostra se c'e' qualcuno e quanto si muove, tra la scheda e il router.

const SC = 52;

function canvasHiDPI(w, h) {
  const c = document.createElement('canvas');
  const d = Math.min(2, window.devicePixelRatio || 1);
  c.width = w * d; c.height = h * d;
  c.style.width = '100%'; c.style.maxWidth = w + 'px'; c.style.display = 'block';
  c.getContext('2d').scale(d, d);
  return c;
}

// ------------------------------------------------------------------ sagoma
export function buildFigura(w, on, cleanups, h) {
  const W = 600, H = 250;
  const c = canvasHiDPI(W, H);
  const stato = h('b', {}, 'In attesa di dati…');
  const S = { mov: 0, soglia: 0, pres: null, ultimo: 0, liv: 0, x: 0.5, dir: 1, fase: 0, t0: performance.now() };

  on(w.mov || 'mov', (v) => { if (typeof v === 'number') { S.mov = v; S.ultimo = performance.now(); } });
  on(w.soglia || 'soglia', (v) => { if (typeof v === 'number') S.soglia = v; });
  on(w.pres || 'pres', (v) => { S.pres = !!v; });

  const g = c.getContext('2d');
  const scheda = (x, y) => {
    g.fillStyle = '#1f2937'; g.beginPath(); g.roundRect(x - 22, y - 30, 44, 60, 6); g.fill();
    g.fillStyle = '#93c5fd'; g.fillRect(x - 14, y - 22, 28, 16);
    g.fillStyle = '#fff'; g.font = '600 10px system-ui'; g.textAlign = 'center'; g.fillText('ESP32', x, y + 14);
    g.fillStyle = '#6b7280'; g.font = '12px system-ui'; g.fillText('scheda', x, y + 48);
  };
  const router = (x, y) => {
    g.strokeStyle = '#374151'; g.lineWidth = 3; g.lineCap = 'round';
    g.beginPath(); g.moveTo(x - 14, y - 12); g.lineTo(x - 20, y - 38); g.moveTo(x + 14, y - 12); g.lineTo(x + 20, y - 38); g.stroke();
    g.fillStyle = '#374151'; g.beginPath(); g.roundRect(x - 30, y - 12, 60, 26, 6); g.fill();
    g.fillStyle = '#22c55e'; for (let i = 0; i < 4; i++) { g.beginPath(); g.arc(x - 15 + i * 10, y + 1, 2.5, 0, 7); g.fill(); }
    g.fillStyle = '#6b7280'; g.font = '12px system-ui'; g.textAlign = 'center'; g.fillText('router', x, y + 32);
  };

  // omino: t = fase del passo, k = ampiezza del passo (0 fermo), lean = inclinazione in avanti
  const omino = (x, base, t, k, lean, dir, col, resp) => {
    const L1 = 31, L2 = 31, B1 = 24, B2 = 22;
    const bob = k ? Math.abs(Math.cos(t)) * 4 * Math.min(k, 1) : Math.sin(resp) * 1.2;
    const hip = [x, base - L1 - L2 + 2 - bob];
    const neck = [hip[0] + lean * dir * 12, hip[1] - 50];
    g.strokeStyle = col; g.fillStyle = col; g.lineWidth = 7; g.lineCap = 'round'; g.lineJoin = 'round';
    // gamba: a = angolo della coscia (positivo = in avanti); il ginocchio si piega quando la gamba e' indietro
    const gamba = (a) => {
      const piega = 0.08 + Math.max(0, -a) * 1.4 + (k ? Math.max(0, Math.sin(t)) * 0.2 : 0);
      const gi = [hip[0] + Math.sin(a) * L1 * dir, hip[1] + Math.cos(a) * L1];
      const pi = [gi[0] + Math.sin(a - piega) * L2 * dir, gi[1] + Math.cos(a - piega) * L2];
      g.beginPath(); g.moveTo(...hip); g.lineTo(...gi); g.lineTo(...pi); g.stroke();
    };
    const braccio = (a) => {
      const sp = [neck[0], neck[1] + 8];
      const go = [sp[0] + Math.sin(a) * B1 * dir, sp[1] + Math.cos(a) * B1];
      const b2 = a + 0.35 + k * 0.5;
      const ma = [go[0] + Math.sin(b2) * B2 * dir, go[1] + Math.cos(b2) * B2];
      g.beginPath(); g.moveTo(...sp); g.lineTo(...go); g.lineTo(...ma); g.stroke();
    };
    const amp = 0.25 + k * 0.35;
    const s1 = k ? Math.sin(t) * amp : 0.14, s2 = k ? -Math.sin(t) * amp : -0.14;
    const a1 = k ? -Math.sin(t) * amp * 1.2 : 0.22, a2 = k ? Math.sin(t) * amp * 1.2 : -0.22;
    g.globalAlpha = 0.5; gamba(s2); braccio(a2); g.globalAlpha = 1;   // lato lontano piu' chiaro
    gamba(s1);
    g.beginPath(); g.moveTo(...hip); g.lineTo(...neck); g.stroke();
    braccio(a1);
    g.beginPath(); g.arc(neck[0] + lean * dir * 4, neck[1] - 17, 14, 0, 7); g.fill();
  };

  let raf = 0, prima = performance.now();
  const frame = (now) => {
    const dt = Math.min(0.1, (now - prima) / 1000); prima = now;
    const fresco = now - S.ultimo < 5000;
    const rel = fresco && S.soglia > 0 ? S.mov / S.soglia : 0;      // 1 = soglia del movimento
    const obiettivo = rel < 0.8 ? 0 : Math.min(3, rel);
    S.liv += (obiettivo - S.liv) * Math.min(1, dt * 3);
    const presente = S.pres === null ? rel >= 1 : S.pres;
    const liv = S.liv;

    // stato in parole
    let testo, col;
    if (!fresco) { testo = 'In attesa di dati dalla scheda…'; col = '#9ca3af'; }
    else if (S.soglia <= 0) { testo = 'Calibrazione in corso o da fare'; col = '#9ca3af'; }
    else if (!presente && liv < 0.3) { testo = 'Nessuno'; col = '#9ca3af'; }
    else if (liv < 0.3) { testo = 'Qualcuno fermo'; col = '#16a34a'; }
    else if (liv < 1.8) { testo = 'Qualcuno cammina'; col = '#2563eb'; }
    else { testo = 'Movimento forte'; col = '#dc2626'; }
    if (stato.textContent !== testo) stato.textContent = testo;

    // posizione e passo (animazione, non la posizione vera)
    const passo = liv < 0.3 ? 0 : 0.5 + liv * 0.35;
    S.fase += dt * (liv < 0.3 ? 0 : 5 + liv * 4);
    S.x += S.dir * dt * liv * 0.09;
    if (S.x > 0.68) { S.x = 0.68; S.dir = -1; }
    if (S.x < 0.32) { S.x = 0.32; S.dir = 1; }

    g.clearRect(0, 0, W, H);
    const base = H - 34, ax = 70, bx = W - 70, ay = base - 70;
    g.fillStyle = '#eef2f7'; g.fillRect(0, base, W, H - base);
    g.strokeStyle = '#d1d5db'; g.lineWidth = 2; g.beginPath(); g.moveTo(0, base); g.lineTo(W, base); g.stroke();

    // onde Wi-Fi tra scheda e router: tremano di piu' quando qualcuno si muove
    const t = (now - S.t0) / 1000;
    const px = S.x * W;
    for (let r = 0; r < 4; r++) {
      const y0 = ay - 30 + r * 20;
      g.strokeStyle = `rgba(37,99,235,${0.18 + r * 0.06})`; g.lineWidth = 2; g.setLineDash([6, 6]);
      g.lineDashOffset = -t * 40;
      g.beginPath();
      for (let x = ax; x <= bx; x += 6) {
        const vicino = presente || liv > 0.3 ? Math.exp(-((x - px) ** 2) / 4000) : 0;
        const y = y0 + Math.sin(x / 22 + t * 4 + r) * (0.6 + liv * 2.5 + vicino * (2 + liv * 6));
        x === ax ? g.moveTo(x, y) : g.lineTo(x, y);
      }
      g.stroke();
    }
    g.setLineDash([]);
    scheda(ax, ay); router(bx, ay);

    if (fresco && (presente || liv > 0.3)) {
      omino(px, base, S.fase, passo, Math.min(1, liv / 2.5), S.dir, col, t * 1.6);
    } else {
      g.fillStyle = '#9ca3af'; g.font = '15px system-ui'; g.textAlign = 'center';
      g.fillText(fresco ? 'stanza vuota' : 'nessun dato', W / 2, base + 22);
    }
    raf = requestAnimationFrame(frame);
  };
  raf = requestAnimationFrame(frame);
  cleanups.push(() => cancelAnimationFrame(raf));

  return h('div', { class: 'w w-figura' },
    h('div', { class: 'w-label' }, w.label || 'Nella stanza', ' · ', stato), c,
    h('p', { class: 'hint' }, 'L’omino mostra se c’è qualcuno e quanto si muove, non dove si trova: con una sola scheda il Wi-Fi non dà la posizione.'));
}

// ------------------------------------------------------------------ cascata
// Ogni colonna = un quarto di secondo, ogni riga = una delle 52 frequenze (sottoportanti).
const MAPPA = [[255, 255, 255], [219, 234, 254], [96, 165, 250], [37, 99, 235], [124, 58, 237], [220, 38, 38]];
function colore(v) {          // v da 0 a 1
  v = Math.max(0, Math.min(1, v)) * (MAPPA.length - 1);
  const i = Math.min(MAPPA.length - 2, Math.floor(v)), f = v - i, a = MAPPA[i], b = MAPPA[i + 1];
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}

export function buildCascata(w, on, cleanups, h) {
  const COL = 240, RIGA = 3, PX = 2;                 // 60 secondi visibili
  const W = COL * PX, H = SC * RIGA;
  const c = document.createElement('canvas');
  c.width = W; c.height = H;
  c.style.width = '100%'; c.style.imageRendering = 'pixelated'; c.style.borderRadius = '8px';
  c.style.border = '1px solid #e5e7eb'; c.style.background = '#fff';
  const g = c.getContext('2d');
  g.fillStyle = '#fff'; g.fillRect(0, 0, W, H);
  const media = new Float32Array(SC);
  let pronta = false, modo = 'var';
  const sel = h('select', { onchange: () => { modo = sel.value; } },
    h('option', { value: 'var' }, 'Variazioni (chi si muove lascia le onde)'),
    h('option', { value: 'forma' }, 'Forma del segnale (chi sta fermo la cambia)'));

  on(w.key || 'csi', (hex) => {
    if (typeof hex !== 'string' || hex.length < SC * 2) return;
    const raw = new Float32Array(SC);
    for (let j = 0; j < SC; j++) raw[j] = parseInt(hex.substr(j * 2, 2), 16) / 64;
    // ordine dalla frequenza piu' bassa (-26) alla piu' alta (+26)
    const a = new Float32Array(SC);
    for (let j = 0; j < 26; j++) { a[j] = raw[26 + j]; a[26 + j] = raw[j]; }
    if (!pronta) { media.set(a); pronta = true; }
    g.drawImage(c, -PX, 0);
    const col = g.createImageData(PX, H);
    for (let j = 0; j < SC; j++) {
      const v = modo === 'var' ? Math.abs(a[j] - media[j]) / 0.25 : (a[j] - 0.3) / 1.6;
      const [r, gg, b] = colore(v);
      for (let y = 0; y < RIGA; y++) for (let x = 0; x < PX; x++) {
        const i = ((j * RIGA + y) * PX + x) * 4;
        col.data[i] = r; col.data[i + 1] = gg; col.data[i + 2] = b; col.data[i + 3] = 255;
      }
      media[j] += (a[j] - media[j]) * 0.05;          // media lenta (circa 5 secondi)
    }
    g.putImageData(col, W - PX, 0);
  });

  const scala = h('div', { class: 'cascata-scala' },
    h('span', {}, '60 s fa'), h('span', { class: 'cascata-grad' }), h('span', {}, 'adesso'));
  return h('div', { class: 'w w-cascata' },
    h('div', { class: 'w-label' }, w.label || 'Cascata del segnale'), sel, c, scala,
    h('p', { class: 'hint' }, 'Righe: le 52 frequenze del Wi-Fi, dalla più bassa (in alto) alla più alta. Con la stanza vuota resta quasi bianca; chi cammina lascia strisce colorate.'));
}
