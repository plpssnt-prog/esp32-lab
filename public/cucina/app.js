// Occhio in cucina: app separata da ESP32 Lab, ma con lo stesso ponte Internet e gli stessi avvisi
// Telegram. Il codice della scheda e' in localStorage «cucina:net»; se manca vale quello di ESP32 Lab
// («lab:net»), che puo' anche essere di un'altra scheda.
import { Conn, support } from '../js/conn.js';

const $ = (id) => document.getElementById(id);
const PROGETTO = { id: 'occhio_cucina', title: 'Occhio in cucina' };
const VER = 9;                  // come VER in scheda.py
const BASE = '1.9.5';           // runtime (board/main.py) consigliato
const conn = new Conn();        // via Internet: stato, foto, video
const vicina = new Conn();      // cavo USB o Bluetooth: solo per installare
const attiva = () => (vicina.kind ? vicina : conn);
let net = null;
let stato = null;
let scarto = 0;                 // differenza tra l'orologio del ponte e quello del telefono
let imgts = 0;
let da = 0;                     // primo evento della pagina mostrata in «Cosa è successo»

for (const k of ['lab:net', 'cucina:net']) try { net = JSON.parse(localStorage.getItem(k)) || net; } catch (e) { /* */ }

// «dev:chiave», anche dentro il link del codice QR
function leggiCodice(testo) {
  const m = String(testo).trim().toLowerCase().match(/(?:^|codice=)([0-9a-f]{8,64})[:\s-]+([0-9a-f]{32,64})$/);
  return m && { dev: m[1], key: m[2] };
}
function salvaCodice(n) {
  localStorage.setItem('cucina:net', JSON.stringify(n));
  if (!localStorage.getItem('lab:net')) localStorage.setItem('lab:net', JSON.stringify(n));
}
// aperta dal codice QR di un altro dispositivo: il codice sta dopo «#», quindi non arriva mai al server
function daLink() {
  if (!location.hash.startsWith('#codice=')) return false;
  const n = leggiCodice(location.hash);
  history.replaceState(null, '', location.pathname);
  if (!n || (net && n.dev === net.dev && n.key === net.key)) return false;
  if (net && !confirm('Questo dispositivo segue un’altra scheda. Passare alla scheda del codice QR?')) return false;
  salvaCodice(n);
  net = n;
  return true;
}
daLink();
window.addEventListener('hashchange', () => { if (daLink()) location.reload(); });

function messaggio(testo) {
  $('messaggio').textContent = testo;
  $('messaggio').hidden = false;
  clearTimeout(messaggio.t);
  messaggio.t = setTimeout(() => { $('messaggio').hidden = true; }, 6000);
}

const indirizzo = (path, extra = '') => `/api/${path}?dev=${net.dev}&key=${net.key}${extra}`;

async function api(path, dati, extra) {
  const r = await fetch(indirizzo(path, extra), dati ? { method: 'POST', body: JSON.stringify(dati) } : { cache: 'no-store' });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || j.error) {
    throw new Error(j.error === 'chiave errata' ? 'Il codice della scheda non è valido' : j.error || 'Il ponte Internet non risponde');
  }
  return j;
}

// ---------------------------------------------------------------- date
const ore = (ts) => new Date(ts).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' });
const oggi = (ts) => new Date(ts).toDateString() === new Date().toDateString();
const data = (ts) => (oggi(ts) ? ore(ts) : new Date(ts).toLocaleDateString('it-IT', { day: 'numeric', month: 'short' }) + ' ' + ore(ts));
function fa(ts) {
  const min = Math.floor((Date.now() + scarto - ts) / 60000);
  if (min < 1) return 'adesso';
  if (min < 60) return min === 1 ? '1 minuto fa' : min + ' minuti fa';
  return data(ts);
}

function tempo(ms) {
  const min = Math.max(1, Math.round(ms / 60000));
  return min < 60 ? min + ' min' : Math.floor(min / 60) + ' h' + (min % 60 ? ' ' + (min % 60) + ' min' : '');
}

// ---------------------------------------------------------------- schermata
function disegna() {
  const s = stato;
  if (!s) return;
  const muta = !s.online;
  $('rete').textContent = muta ? 'Scheda scollegata' : 'Scheda collegata';
  $('rete').className = 'rete ' + (muta ? 'no' : 'si');

  // a scheda spenta quello che si vedeva prima non vale piu'
  const pausa = s.pausaFino > 0;
  $('stato').className = 'stato ' + (muta ? 'attenzione' : s.riassunto.livello);
  $('frase').textContent = muta ? 'La scheda è scollegata: cucina non controllata' : pausa ? 'In pausa fino alle ' + ore(s.pausaFino) : s.riassunto.testo;
  $('scena').textContent = muta ? (s.ts ? 'Ultimo controllo: ' + fa(s.ts) + '. Powerbank scarico o Wi-Fi assente?' : 'Se su un altro dispositivo funziona, qui c’è il codice di un’altra scheda: cambialo dalla sezione «Scheda». Altrimenti accendi la scheda e installa il programma.')
    : pausa ? 'La telecamera non scatta foto.' : s.visto ? s.visto.scena : '';

  $('personaT').textContent = s.dentro ? 'Qualcuno in cucina dalle' : 'Ultima persona vista';
  $('persona').textContent = s.dentro ? data(s.dentro) : s.persona ? fa(s.persona) : '–';
  $('presenza').textContent = s.presenza.n ? (s.presenza.n === 1 ? '1 volta' : s.presenza.n + ' volte') + ', ' + tempo(s.presenza.ms) : 'Nessuno';
  $('controllo').textContent = s.ts ? fa(s.ts) : '–';
  $('oggi').textContent = s.oggi;
  $('guarda').disabled = muta || pausa;
  $('riprendi').hidden = !pausa;
  $('pausa').hidden = pausa;

  if (s.imgts && s.imgts !== imgts) {
    imgts = s.imgts;
    $('foto').src = indirizzo('img', '&ts=' + imgts);
  }
  riquadro();
  $('video').disabled = muta || pausa;
  if (video.fino && (muta || pausa)) videoSpento();
  if (!video.fino) $('quando').textContent = s.imgts ? 'Foto: ' + fa(s.imgts) : '';

  $('eventi').replaceChildren(...(s.eventi.length ? s.eventi.map((e) => {
    const li = document.createElement('li');
    const t = document.createElement('time');
    t.textContent = data(e.ts);
    const p = document.createElement('span');
    p.textContent = e.testo;
    if (/^(ALLARME|AVVISO)/.test(e.testo)) p.className = 'grave';
    li.append(t, p);
    return li;
  }) : [Object.assign(document.createElement('li'), { textContent: 'Ancora niente.' })]));
  da = s.da || 0;
  $('pagine').hidden = !(s.quanti > s.eventi.length);
  $('pagina').textContent = `${da + 1}–${da + s.eventi.length} di ${s.quanti}`;
  $('recenti').disabled = !da;
  $('vecchi').disabled = da + s.eventi.length >= s.quanti;

  if (!document.activeElement || !document.activeElement.id.startsWith('cfg')) {
    $('cfgEntra').value = s.cfg.entra;
    $('cfgNessuno').value = s.cfg.nessuno;
    $('cfgTerra').checked = s.cfg.terra;
    $('cfgMassimo').value = s.cfg.massimo;
    $('cfgSpazio').value = s.cfg.spazio;
    etichette();
  }
  const a = s.archivio;
  $('spazio').textContent = a.n ? `${a.n === 1 ? '1 foto' : a.n + ' foto'}, ${(a.byte / 1e6).toLocaleString('it-IT', { maximumFractionDigits: 1 })} MB` + (s.cfg.spazio ? ` su ${s.cfg.spazio}` : '. Le nuove non vengono conservate.')
    : s.cfg.spazio ? 'Ancora vuoto: qui trovi le foto guardate dall’AI.' : 'Le foto non vengono conservate: puoi attivarle nelle impostazioni.';
  $('svuota').disabled = !a.n;
}

function etichette() {
  $('outMassimo').textContent = $('cfgMassimo').value;
}

function programma() {
  const c = attiva();
  const i = c.info;
  const vecchio = c.state && c.state.id === PROGETTO.id && stato && stato.ver < VER;
  $('programma').textContent = !i ? (c === vicina ? 'Collegata, ma il programma di base non risponde: aggiornalo.' : 'La scheda non è collegata a Internet: collegala con il cavo USB o via Bluetooth.') : vecchio ? 'C’è una versione nuova del programma: reinstallalo.' : c.state && c.state.id === PROGETTO.id
    ? 'Il programma è installato' + (c.state.run ? ' e funziona.' : ' ma è fermo: reinstallalo.')
    : `Sulla scheda ora c’è «${(c.state && c.state.app) || 'nessun progetto'}»: installando questo programma verrà sostituito.`;
  $('installa').disabled = !i || !i.cam;
  $('installa').textContent = c.state && c.state.id === PROGETTO.id ? 'Reinstalla il programma' : 'Installa il programma sulla scheda';
  $('base').hidden = !((i && i.ver < BASE) || (!i && vicina.kind === 'usb'));
  $('usb').textContent = vicina.kind === 'usb' ? 'Scollega il cavo' : 'Collega con il cavo USB';
  $('ble').textContent = vicina.kind === 'ble' ? 'Scollega il Bluetooth' : 'Collega via Bluetooth';
  $('usb').hidden = vicina.kind === 'ble' || !(support.serial || support.usb);
  $('ble').hidden = vicina.kind === 'usb' || !support.ble;
  if (i && !i.cam) $('programma').textContent = 'Questa scheda non ha la fotocamera nel firmware.';
}

function applica(s) { stato = s; scarto = s.ora - Date.now(); disegna(); programma(); }

async function aggiorna(vai) {
  const giro = aggiorna.giro = (aggiorna.giro || 0) + 1;
  if (typeof vai === 'number') da = vai;
  try {
    const s = await api('cucina', null, '&da=' + da);
    if (giro === aggiorna.giro) applica(s);          // una risposta in ritardo non riporta alla pagina di prima
  } catch (e) {
    $('rete').textContent = 'Senza Internet';
    $('rete').className = 'rete no';
    if (!stato) { $('frase').textContent = 'Non riesco a leggere lo stato'; $('scena').textContent = e.message; }
  }
}

// ---------------------------------------------------------------- collegamento in diretta
async function collega() {
  if (conn.kind || collega.in || document.hidden) return;
  collega.in = true;
  try { await conn.connectNet(net); } catch (e) { /* riprovo al prossimo giro */ } finally { collega.in = false; }
  programma();
}
conn.addEventListener('msg', (e) => {
  if (e.detail.t === 'cucina' || e.detail.t === 'net' || e.detail.t === 'img') aggiorna();
  if (e.detail.t === 'state') programma();
  if (e.detail.t === 'cucina' && $('archivio').open && !$('grande').open && archivio.foto.length <= 24) archivioCarica(true).catch(() => {});
});
conn.addEventListener('info', programma);
vicina.addEventListener('info', programma);
vicina.addEventListener('status', programma);
vicina.addEventListener('msg', (e) => { if (e.detail.t === 'state') programma(); });
for (const c of [conn, vicina]) c.addEventListener('progress', (e) => { $('avanza').value = 100 * e.detail.done / e.detail.total; });

// ---------------------------------------------------------------- video in diretta
const video = { fino: 0, ultimo: 0, n: 0, url: '', ws: null };

// nel riquadro c'e' una cosa sola: il video se sta arrivando, altrimenti l'ultima foto
function riquadro() {
  const diretta = !!(video.fino && video.n);
  $('diretta').hidden = !diretta;
  $('foto').hidden = diretta || !imgts;
  $('senzaFoto').hidden = diretta || !!imgts;
}

function videoSpento(perche) {
  const era = video.fino;
  video.fino = 0;
  clearInterval(video.t);
  $('diretta').removeAttribute('src');
  URL.revokeObjectURL(video.url);
  riquadro();
  $('video').textContent = 'Video in diretta';
  if (era && perche) messaggio(perche);
}

function videoFerma(perche) {
  if (conn.kind) conn.send({ t: 'video', v: 0 }).catch(() => {});
  videoSpento(perche);
  disegna();
}

function videoGiro() {
  const resta = Math.round((video.fino - Date.now()) / 1000);
  if (resta <= 0) { videoFerma('Video spento dopo 5 minuti per non scaricare il powerbank.'); return; }
  if (Date.now() - video.ultimo > 45000) {
    videoFerma(stato && stato.ver < VER ? 'Per il video serve la versione nuova del programma: reinstallalo dalla sezione «Scheda».' : (video.n ? 'Il video si è fermato' : 'Il video non arriva') + ': la scheda non riesce a trasmettere. Riprova tra un minuto.');
    return;
  }
  $('quando').textContent = video.n ? `In diretta, si spegne tra ${Math.floor(resta / 60)}:${String(resta % 60).padStart(2, '0')}` : 'Aspetto il video…';
}

function fotogramma(e) {
  if (typeof e.data === 'string' || !video.fino) return;
  const vecchia = video.url;
  video.url = URL.createObjectURL(new Blob([e.data.slice(1)], { type: 'image/jpeg' }));   // il primo byte e' il segno «V»
  $('diretta').src = video.url;
  if (vecchia) setTimeout(() => URL.revokeObjectURL(vecchia), 1000);
  video.ultimo = Date.now();
  if (!video.n++) { riquadro(); videoGiro(); }
}

conn.addEventListener('msg', (e) => {
  if (e.detail.t !== 'video') return;
  if (e.detail.errore) videoSpento(e.detail.errore);
  else if (e.detail.secondi && video.fino) video.fino = Date.now() + e.detail.secondi * 1000;
});
conn.addEventListener('status', () => { if (!conn.kind && video.fino) videoSpento('Collegamento caduto: riaccendi il video.'); });
// app in secondo piano: niente video inutile
document.addEventListener('visibilitychange', () => { if (document.hidden && video.fino) videoFerma(); });

// ---------------------------------------------------------------- archivio delle foto
const archivio = { foto: [], i: 0 };
const urlFoto = (ts) => indirizzo('cucina/foto', '&ts=' + ts);

async function archivioCarica(daCapo) {
  if (daCapo) archivio.foto = [];
  const ultima = archivio.foto.at(-1);
  const r = await fetch(indirizzo('cucina/foto', ($('quali').value ? `&${$('quali').value}=1` : '') + (ultima ? '&prima=' + ultima.ts : '')), { cache: 'no-store' });
  if (!r.ok) throw new Error('Non riesco a leggere l’archivio');
  const j = await r.json();
  archivio.foto.push(...j.foto);
  $('altre').hidden = !j.altre;
  archivioDisegna();
}

function archivioDisegna() {
  $('griglia').replaceChildren(...archivio.foto.map((f, i) => {
    const b = document.createElement('button');
    const img = Object.assign(document.createElement('img'), { loading: 'lazy', alt: f.testo || 'Foto', src: urlFoto(f.ts) });
    if (f.imp) b.className = 'grave';
    b.append(img, data(f.ts));
    b.addEventListener('click', () => { archivioApri(i); $('grande').showModal(); });
    return b;
  }));
}

function archivioApri(i) {
  const f = archivio.foto[i];
  if (!f) { $('grande').close(); return; }
  archivio.i = i;
  $('grandeFoto').src = urlFoto(f.ts);
  $('grandeFoto').alt = f.testo || 'Foto della cucina';
  $('grandeOra').textContent = data(f.ts);
  $('grandeTesto').textContent = f.testo;
  $('scarica').href = urlFoto(f.ts);
  const d = new Date(f.ts);
  const due = (n) => String(n).padStart(2, '0');
  $('scarica').download = `cucina-${d.getFullYear()}-${due(d.getMonth() + 1)}-${due(d.getDate())}-${due(d.getHours())}${due(d.getMinutes())}${due(d.getSeconds())}.jpg`;
  $('prima').disabled = i >= archivio.foto.length - 1;      // l'elenco va dalla piu' recente
  $('dopo').disabled = i <= 0;
}

$('archivio').addEventListener('toggle', () => { if ($('archivio').open) archivioCarica(true).catch((e) => messaggio(e.message)); });
$('quali').addEventListener('change', () => archivioCarica(true).catch((e) => messaggio(e.message)));
$('prima').addEventListener('click', () => archivioApri(archivio.i + 1));
$('dopo').addEventListener('click', () => archivioApri(archivio.i - 1));
$('chiudi').addEventListener('click', () => $('grande').close());

// ---------------------------------------------------------------- comandi
const azione = (id, fn) => $(id).addEventListener('click', async () => {
  $(id).disabled = true;
  try { await fn(); } catch (e) { messaggio(e.message); }
  $(id).disabled = false;
  disegna(); programma();
});
const manda = async (nome, v) => applica(await api('cucina', { azione: nome, v }));

azione('guarda', async () => { await manda('guarda'); messaggio('Scatto una foto: tra pochi secondi la vedi qui.'); });
azione('video', async () => {
  if (video.fino) { videoFerma(); return; }
  if (!conn.kind) await collega();
  if (!conn.kind) throw new Error('Non riesco a collegarmi al ponte Internet');
  if (video.ws !== conn._ws) { video.ws = conn._ws; video.ws.binaryType = 'arraybuffer'; video.ws.addEventListener('message', fotogramma); }
  Object.assign(video, { fino: Date.now() + 300000, ultimo: Date.now(), n: 0 });
  $('video').textContent = 'Ferma il video';
  video.t = setInterval(videoGiro, 1000);
  videoGiro();
  await conn.send({ t: 'video', v: 1 });
});
azione('altre', () => archivioCarica());
azione('cancella', async () => {
  const f = archivio.foto[archivio.i];
  if (!confirm('Cancellare questa foto?')) return;
  await manda('cancella', f.ts);
  archivio.foto.splice(archivio.i, 1);
  archivioDisegna();
  archivioApri(Math.min(archivio.i, archivio.foto.length - 1));
});
azione('svuota', async () => {
  if (!confirm('Cancellare tutte le foto dell’archivio? Non si possono recuperare.')) return;
  await manda('cancella', 'tutte');
  await archivioCarica(true);
});
$('cfgSpazio').addEventListener('change', async (e) => {
  const v = Number(e.target.value);
  if (v && stato && stato.archivio.byte > v * 1e6 && !confirm(`L’archivio occupa più di ${v} MB: le foto più vecchie verranno cancellate. Va bene?`)) { e.target.value = stato.cfg.spazio; return; }
  try { await manda('cfg', { spazio: v }); if ($('archivio').open) await archivioCarica(true); } catch (err) { messaggio(err.message); }
});
azione('riprendi', () => manda('pausa', 0));
$('pausa').addEventListener('change', async (e) => {
  const v = Number(e.target.value);
  e.target.value = '';
  try { if (v) await manda('pausa', v); } catch (err) { messaggio(err.message); }
});
$('cfgMassimo').addEventListener('input', etichette);
for (const id of ['cfgEntra', 'cfgNessuno', 'cfgTerra', 'cfgMassimo']) {
  $(id).addEventListener('change', async () => {
    try {
      await manda('cfg', { entra: $('cfgEntra').value, nessuno: Number($('cfgNessuno').value), terra: $('cfgTerra').checked, massimo: Number($('cfgMassimo').value) });
    } catch (e) { messaggio(e.message); }
  });
}

azione('prova', async () => {
  const r = await api('cucina', { azione: 'prova' });
  messaggio(r.telegram || r.inviate ? 'Prova mandata: controlla il telefono.' : 'Nessuno riceve ancora gli avvisi: crea il link di invito e aprilo.');
});
azione('invito', async () => {
  const r = await api('tg/invito', { nome: 'Occhio in cucina' });
  const a = Object.assign(document.createElement('a'), { href: r.link, textContent: r.link });
  $('link').replaceChildren('Apri questo link, o mandalo a chi deve ricevere gli avvisi (vale 7 giorni): ', a);
});
async function persone() {
  try {
    const r = await api('tg/persone');
    $('persone').textContent = !r.configurato ? 'Telegram non è ancora configurato sul server.'
      : r.persone.length ? 'Ricevono gli avvisi: ' + r.persone.map((p) => p.nome).join(', ') + '.' : 'Nessuno riceve ancora gli avvisi su Telegram.';
  } catch (e) { /* */ }
}

$('recenti').addEventListener('click', () => aggiorna(Math.max(0, da - stato.perPagina)));
$('vecchi').addEventListener('click', () => aggiorna(da + stato.perPagina));

async function collegaVicina(tipo) {
  if (vicina.kind) { await vicina.disconnect(); return; }
  try {
    await (tipo === 'usb' ? vicina.connectUSB() : vicina.connectBLE());
  } catch (e) {
    if (e.name === 'NotFoundError') return;                 // scelta annullata
    if (tipo === 'usb' && /open|access|claim/i.test(e.message)) {
      throw new Error('La porta USB è occupata o non accessibile: chiudi ESP32 Lab e le altre schede che la usano, stacca e riattacca il cavo e riprova.');
    }
    throw e;
  }
}
azione('usb', () => collegaVicina('usb'));
azione('ble', () => collegaVicina('ble'));
azione('aggiornaBase', async () => {
  const r = await fetch('../board/main.py', { cache: 'no-store' });
  if (!r.ok) throw new Error('Non riesco a scaricare il programma di base');
  $('avanza').hidden = false;
  try { await attiva().installRuntime(await r.text()); } finally { $('avanza').hidden = true; }
  messaggio('Programma di base aggiornato: la scheda si è riavviata. Adesso reinstalla il programma.');
});
azione('installa', async () => {
  const r = await fetch('scheda.py', { cache: 'no-store' });
  if (!r.ok) throw new Error('Non riesco a scaricare il programma');
  $('avanza').hidden = false;
  try { await attiva().uploadProject(PROGETTO, await r.text()); } finally { $('avanza').hidden = true; }
  messaggio('Programma installato: la prima foto arriva tra poco.');
});

$('formCodice').addEventListener('submit', (e) => {
  e.preventDefault();
  const n = leggiCodice($('codice').value);
  if (!n) { messaggio('Codice non valido: copialo dall’altro dispositivo, sezione «Scheda».'); return; }
  salvaCodice(n);
  location.reload();
});

azione('mostraQr', async () => {
  if (!$('qr').hidden) { $('qr').hidden = true; $('mostraQr').textContent = 'Usa su un altro telefono'; return; }
  const { default: qrcode } = await import('./qr.js');
  const q = qrcode(0, 'M');
  q.addData(`${location.origin}${location.pathname}#codice=${net.dev}:${net.key}`);
  q.make();
  $('qrImg').src = q.createDataURL(6, 24);
  $('qr').hidden = false;
  $('mostraQr').textContent = 'Nascondi il codice QR';
});
azione('copiaCodice', async () => { await navigator.clipboard.writeText(net.dev + ':' + net.key); messaggio('Codice copiato.'); });
azione('cambiaCodice', () => { $('vista').hidden = true; $('primo').hidden = false; $('annulla').hidden = false; $('codice').focus(); });
$('annulla').addEventListener('click', () => { $('vista').hidden = false; $('primo').hidden = true; });

function avvia() {
  $('vista').hidden = !net;
  $('primo').hidden = !!net;
  if (!net) { $('rete').textContent = 'Da collegare'; return; }
  aggiorna(); persone(); programma(); collega();
  if (avvia.t) return;
  avvia.t = setInterval(() => { if (!document.hidden) { collega(); aggiorna(); } }, 30000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) { collega(); aggiorna(); } });
}
avvia();
