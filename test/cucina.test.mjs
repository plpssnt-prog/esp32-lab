import test from 'node:test';
import assert from 'node:assert/strict';
import { leggi, valuta, errore, ciSono, pulisciCfg, riassunto, sempre, CFG_BASE, SEMPRE, SEMPRE_ACCESO } from '../src/cucina.js';

const M = 60000;
const T0 = 1_800_000_000_000;
const vista = (o = {}) => ({ persone: 0, fornello: 'spento', fumo: 'no', incendio: 'no', visibile: 'bene', insolito: '', scena: 'cucina', ...o });
// fa scorrere una lista di [minuto, vista] e raccoglie tutto
function scorri(passi, cfg = CFG_BASE, st = {}) {
  const avvisi = []; const eventi = []; let conferma;
  for (const [min, o] of passi) {
    const r = valuta(st, vista(o), cfg, T0 + min * M);
    st = r.st; conferma = r.conferma;
    avvisi.push(...r.avvisi.map((a) => ({ ...a, min }))); eventi.push(...r.eventi);
  }
  return { st, avvisi, eventi, conferma };
}
const acceso = { fornello: 'acceso' };

test('legge la risposta anche dentro ```json e con valori strani', () => {
  const v = leggi('```json\n{"persone": "2", "fornello": "ACCESO", "fumo": "sì", "incendio": "boh", "scena": "x"}\n```');
  assert.equal(v.persone, 2); assert.equal(v.fornello, 'acceso'); assert.equal(v.fumo, 'si'); assert.equal(v.incendio, 'incerto');
  assert.equal(leggi('non lo so'), null);
  assert.equal(leggi('{"altro":1}'), null);
});

test('fornello acceso senza nessuno: avvisa dopo i minuti impostati e poi ogni 15', () => {
  const passi = []; for (let m = 0; m <= 28; m += 2) passi.push([m, acceso]);
  const r = scorri(passi);
  assert.deepEqual(r.avvisi.map((a) => a.min), [10, 26]);
});

test('se c’è qualcuno non avvisa; il conto parte da quando esce', () => {
  const r = scorri([[0, { ...acceso, persone: 1 }], [8, { ...acceso, persone: 1 }], [12, acceso], [16, acceso], [18, acceso]]);
  assert.deepEqual(r.avvisi.map((a) => a.min), [18]);
});

test('un solo «acceso» sbagliato non basta per avvisare', () => {
  assert.equal(scorri([[0, acceso], [3, {}], [5, {}], [20, {}]]).avvisi.length, 0);
});

test('un solo «spento» sbagliato non azzera il conto', () => {
  assert.equal(scorri([[0, acceso], [2, acceso], [4, {}], [6, acceso], [10, acceso]]).avvisi.length, 1);
});

test('«incerto» ripetuto a cucina vuota chiude il fornello, con una persona davanti no', () => {
  const inc = { fornello: 'incerto' };
  assert.equal(scorri([[0, acceso], [1, acceso], [2, inc], [3, inc], [4, inc]]).st.accesoDa, 0);
  const p = { ...inc, persone: 1 };
  assert.ok(scorri([[0, acceso], [1, acceso], [2, p], [3, p], [4, p]]).st.accesoDa);
});

test('fumo: prima chiede conferma, poi avvisa, poi ripete ogni 5 minuti', () => {
  const f = { fumo: 'si' };
  const uno = scorri([[0, f]]);
  assert.equal(uno.avvisi.length, 0); assert.equal(uno.conferma, true);
  const r = scorri([[0, f], [0.2, f], [2, f], [5.3, f]]);
  assert.deepEqual(r.avvisi.map((a) => a.min), [0.2, 5.3]);
});

test('fumo non confermato: falso allarme, nessun avviso', () => {
  const r = scorri([[0, { fumo: 'si' }], [0.2, {}], [30, { fumo: 'si' }]]);
  assert.equal(r.avvisi.length, 0);
  assert.ok(r.eventi.some((e) => e.startsWith('Falso allarme')));
});

test('due sospetti lontani tra loro non si confermano a vicenda', () => {
  assert.equal(scorri([[0, { fumo: 'si' }], [10, { fumo: 'si' }]]).avvisi.length, 0);
});

test('l’avviso del fornello si può spegnere, quello del fuoco no', () => {
  const cfg = { ...CFG_BASE, fornello: false };
  assert.equal(scorri([[0, acceso], [2, acceso], [30, acceso]], cfg).avvisi.length, 0);
  assert.equal(scorri([[0, { incendio: 'si' }], [0.1, { incendio: 'si' }]], cfg).avvisi.length, 1);
});

test('«ci sono io» fa ripartire il conto', () => {
  const { st } = scorri([[0, acceso], [2, acceso], [10, acceso]]);
  const dopo = ciSono(st, T0 + 11 * M);
  assert.equal(valuta(dopo, vista(acceso), CFG_BASE, T0 + 15 * M).avvisi.length, 0);
  assert.equal(valuta(dopo, vista(acceso), CFG_BASE, T0 + 21 * M).avvisi.length, 1);
});

test('AI muta: un solo avviso, poi si riparte', () => {
  let st = {}; let n = 0;
  for (let i = 0; i < 9; i++) { const r = errore(st, 'x', T0); st = r.st; n += r.avvisi.length; }
  assert.equal(n, 1);
  const r = valuta(st, vista(), CFG_BASE, T0);
  assert.equal(r.st.avvisoErrori, false); assert.equal(r.st.errori, 0);
});

test('impostazioni nei limiti e controlli più fitti a fornello acceso', () => {
  assert.deepEqual(pulisciCfg({}, { assenza: 1, massimo: 99999, fornello: 0, altro: 5 }), { assenza: 3, massimo: 1500, fornello: false, spazio: 200 });
  assert.deepEqual(pulisciCfg({}, { assenza: 'x', spazio: 9999 }), CFG_BASE);
  assert.equal(pulisciCfg({}, { spazio: 0 }).spazio, 0);
  assert.equal(sempre({}), SEMPRE); assert.equal(sempre({ pericolo: 1, accesoDa: 1 }), 30); assert.equal(sempre({ accesoDa: 1 }), SEMPRE_ACCESO);
});

test('riassunto', () => {
  assert.equal(riassunto({}, CFG_BASE, T0).livello, 'muto');
  assert.equal(riassunto(scorri([[0, {}]]).st, CFG_BASE, T0).testo, 'Fornello spento, nessuno in vista');
  const { st } = scorri([[0, acceso], [2, acceso]]);
  assert.equal(riassunto(st, CFG_BASE, T0 + 3 * M).livello, 'attenzione');
  assert.equal(riassunto(st, CFG_BASE, T0 + 12 * M).livello, 'allarme');
  assert.equal(riassunto({ ...st, pausaFino: T0 + 99 * M }, CFG_BASE, T0).testo, 'In pausa');
});
