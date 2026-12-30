// Occhio in cucina: app separata da ESP32 Lab, ma con lo stesso ponte Internet, lo stesso codice
// della scheda (localStorage «lab:net») e gli stessi avvisi Telegram.
import { Conn } from '../js/conn.js';

const $ = (id) => document.getElementById(id);
const PROGETTO = { id: 'occhio_cucina', title: 'Occhio in cucina' };
const conn = new Conn();
let net = null;
let stato = null;
let scarto = 0;                 // differenza tra l'orologio del ponte e quello del telefono
let imgts = 0;

try { net = JSON.parse(localStorage.getItem('lab:net')); } catch (e) { /* */ }

function messaggio(testo) {
  $('messaggio').textContent = testo;
  $('messaggio').hidden = false;
  clearTimeout(messaggio.t);
  messaggio.t = setTimeout(() => { $('messaggio').hidden = true; }, 6000);
}

const indirizzo = (path, extra = '') => `/api/${path}?dev=${net.dev}&key=${net.key}${extra}`;

async function api(path, dati) {
  const r = await fetch(indirizzo(path), dati ? { method: 'POST', body: JSON.stringify(dati) } : { cache: 'no-store' });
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
  $('scena').textContent = muta ? (s.ts ? 'Ultimo controllo: ' + fa(s.ts) + '. Powerbank scarico o Wi-Fi assente?' : 'Accendi la scheda e installa il programma dalla sezione «Scheda».')
    : pausa ? 'La telecamera non scatta foto.' : s.visto ? s.visto.scena : '';

  $('fornello').textContent = s.accesoDa ? 'Acceso dalle ' + data(s.accesoDa) : s.visto ? { acceso: 'Forse acceso', spento: 'Spento', incerto: 'Non si vede' }[s.visto.fornello] : '–';
  $('persona').textContent = s.persona ? fa(s.persona) : '–';
  $('controllo').textContent = s.ts ? fa(s.ts) : '–';
  $('oggi').textContent = s.oggi;
  $('guarda').disabled = muta || pausa;
  $('riprendi').hidden = !pausa;
  $('pausa').hidden = pausa;

  if (s.imgts && s.imgts !== imgts) {
    imgts = s.imgts;
    $('foto').src = indirizzo('img', '&ts=' + imgts);
    $('foto').hidden = false;
    $('senzaFoto').hidden = true;
  }
  $('quando').textContent = s.imgts ? 'Foto: ' + fa(s.imgts) : '';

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

  if (!document.activeElement || !document.activeElement.id.startsWith('cfg')) {
    $('cfgFornello').checked = s.cfg.fornello;
    $('cfgAssenza').value = s.cfg.assenza;
    $('cfgMassimo').value = s.cfg.massimo;
    etichette();
  }
}

function etichette() {
  $('outAssenza').textContent = $('cfgAssenza').value;
  $('outMassimo').textContent = $('cfgMassimo').value;
}

function programma() {
  const i = conn.info;
  $('programma').textContent = !i ? 'La scheda non è collegata.' : conn.state && conn.state.id === PROGETTO.id
    ? 'Il programma è installato' + (conn.state.run ? ' e funziona.' : ' ma è fermo: reinstallalo.')
    : `Sulla scheda ora c’è «${(conn.state && conn.state.app) || 'nessun progetto'}»: installando questo programma verrà sostituito.`;
  $('installa').disabled = !i || !i.cam;
  $('installa').textContent = conn.state && conn.state.id === PROGETTO.id ? 'Reinstalla il programma' : 'Installa il programma sulla scheda';
  if (i && !i.cam) $('programma').textContent = 'Questa scheda non ha la fotocamera nel firmware.';
}

function applica(s) { stato = s; scarto = s.ora - Date.now(); disegna(); }

async function aggiorna() {
  try { applica(await api('cucina')); } catch (e) {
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
});
conn.addEventListener('info', programma);
conn.addEventListener('progress', (e) => { $('avanza').value = 100 * e.detail.done / e.detail.total; });

// ---------------------------------------------------------------- comandi
const azione = (id, fn) => $(id).addEventListener('click', async () => {
  $(id).disabled = true;
  try { await fn(); } catch (e) { messaggio(e.message); }
  $(id).disabled = false;
  disegna(); programma();
});
const manda = async (nome, v) => applica(await api('cucina', { azione: nome, v }));

azione('guarda', async () => { await manda('guarda'); messaggio('Scatto una foto: tra pochi secondi la vedi qui.'); });
azione('ciSono', async () => { await manda('ci_sono'); messaggio('Va bene: il conto dei minuti senza nessuno riparte da adesso.'); });
azione('riprendi', () => manda('pausa', 0));
$('pausa').addEventListener('change', async (e) => {
  const v = Number(e.target.value);
  e.target.value = '';
  try { if (v) await manda('pausa', v); } catch (err) { messaggio(err.message); }
});
for (const id of ['cfgAssenza', 'cfgMassimo']) $(id).addEventListener('input', etichette);
for (const id of ['cfgAssenza', 'cfgMassimo', 'cfgFornello']) {
  $(id).addEventListener('change', async () => {
    try {
      await manda('cfg', { assenza: Number($('cfgAssenza').value), massimo: Number($('cfgMassimo').value), fornello: $('cfgFornello').checked });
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

azione('installa', async () => {
  const r = await fetch('scheda.py', { cache: 'no-store' });
  if (!r.ok) throw new Error('Non riesco a scaricare il programma');
  $('avanza').hidden = false;
  try { await conn.uploadProject(PROGETTO, await r.text()); } finally { $('avanza').hidden = true; }
  messaggio('Programma installato: la prima foto arriva tra poco.');
});

$('formCodice').addEventListener('submit', (e) => {
  e.preventDefault();
  const m = $('codice').value.trim().toLowerCase().match(/^([0-9a-f]{8,64})[:\s-]+([0-9a-f]{32,64})$/);
  if (!m) { messaggio('Codice non valido: deve essere quello copiato da ESP32 Lab.'); return; }
  net = { dev: m[1], key: m[2] };
  localStorage.setItem('lab:net', JSON.stringify(net));
  avvia();
});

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
