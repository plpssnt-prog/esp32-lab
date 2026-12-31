import test from 'node:test';
import assert from 'node:assert/strict';
import { leggi, valuta, errore, pausa, presenza, pulisciCfg, riassunto, sempre, soloFissi, accordo, accese, lampada, durata, notte, CFG_BASE, domanda } from '../src/cucina.js';

const M = 60000;
const T0 = Date.UTC(2027, 0, 15, 9);          // le 10 di mattina in Italia
const vista = (o = {}) => ({ persone: 0, terra: 'no', fumo: 'no', incendio: 'no', visibile: 'bene', insolito: '', scena: 'cucina', ...o });
// fa scorrere una lista di [minuto, vista] e raccoglie tutto
const FUOCO = { ...CFG_BASE, fuoco: true };
function scorri(passi, cfg = FUOCO, st = {}, t0 = T0) {
  const avvisi = []; const eventi = []; let conferma;
  for (const [min, o] of passi) {
    const r = valuta(st, vista(o), cfg, t0 + min * M);
    st = r.st; conferma = r.conferma;
    avvisi.push(...r.avvisi.map((a) => ({ ...a, min }))); eventi.push(...r.eventi);
  }
  return { st, avvisi, eventi, conferma };
}
const uno = { persone: 1 };

test('legge la risposta anche dentro ```json e con valori strani', () => {
  const v = leggi('```json\n{"persone": "2", "a_terra": "NO", "fumo": "sì", "incendio": "boh", "scena": "x"}\n```');
  assert.equal(v.persone, 2); assert.equal(v.terra, 'no'); assert.equal(v.fumo, 'si'); assert.equal(v.incendio, 'incerto');
  assert.equal(leggi('non lo so'), null);
  assert.equal(leggi('{"altro":1}'), null);
});

test('entrata subito, uscita dopo due foto vuote, con la durata', () => {
  const r = scorri([[0, {}], [5, uno], [7, uno], [9, { persone: 2 }], [35, uno], [36, {}], [37, {}]]);
  assert.deepEqual(r.eventi, ['È entrato qualcuno', 'Ora sono in 2', 'Non c’è più nessuno: qualcuno c’è stato per 30 minuti']);
  assert.equal(r.st.dentro, 0);
  assert.deepEqual(presenza(r.st, T0 + 40 * M), { n: 1, ms: 30 * M });
  assert.equal(r.avvisi.length, 0);           // gli avvisi di entrata sono spenti finche' non si scelgono
});

test('una sola foto vuota non chiude la visita, il buio neanche', () => {
  const r = scorri([[0, uno], [1, {}], [2, uno], [3, { visibile: 'no' }], [4, { visibile: 'no' }], [5, { visibile: 'no' }]]);
  assert.equal(r.st.dentro, T0); assert.equal(r.eventi.length, 1);
});

test('presenza: conta anche la visita in corso e a mezzanotte riparte', () => {
  const r = scorri([[0, uno], [10, uno]]);
  assert.deepEqual(presenza(r.st, T0 + 10 * M), { n: 1, ms: 10 * M });
  const d = scorri([[0, uno], [1, {}], [2, {}]]).st;
  assert.deepEqual(presenza(d, T0 + 24 * 60 * M), { n: 0, ms: 0 });
});

test('avviso di entrata: sempre, solo di notte, e non a raffica', () => {
  const giro = [[0, uno], [1, {}], [2, {}], [3, uno], [4, {}], [5, {}], [15, uno]];
  assert.deepEqual(scorri(giro, { ...CFG_BASE, entra: 'sempre' }).avvisi.map((a) => a.min), [0, 15]);
  assert.equal(scorri([[0, uno]], { ...CFG_BASE, entra: 'notte' }).avvisi.length, 0);
  assert.equal(scorri([[0, uno]], { ...CFG_BASE, entra: 'notte' }, {}, T0 + 13 * 60 * M).avvisi.length, 1);
});

test('notte in ora italiana, inverno ed estate', () => {
  assert.equal(notte(Date.UTC(2027, 0, 15, 21)), true); assert.equal(notte(Date.UTC(2027, 0, 15, 20, 59)), false);
  assert.equal(notte(Date.UTC(2027, 6, 15, 20)), true); assert.equal(notte(Date.UTC(2027, 6, 15, 5)), false);
});

test('nessuno da N ore: un avviso solo, poi si riarma', () => {
  const cfg = { ...CFG_BASE, nessuno: 3 }; const passi = [[0, uno], [1, {}], [2, {}]];
  for (let m = 10; m <= 400; m += 10) passi.push([m, {}]);
  passi.push([410, uno], [411, {}], [412, {}], [600, {}]);
  const r = scorri(passi, cfg);
  assert.deepEqual(r.avvisi.map((a) => a.min), [180, 600]);
  assert.ok(r.eventi.includes('Rivedo qualcuno'));
  assert.equal(scorri([[0, {}], [100, {}]], cfg).avvisi.length, 0);     // appena accesa: conta da quando guarda
  assert.equal(scorri(passi).avvisi.length, 0);
});

test('persona a terra: serve la conferma, si può spegnere', () => {
  const t = { persone: 1, terra: 'si' };
  assert.equal(scorri([[0, t]]).conferma, true); assert.equal(scorri([[0, t]]).avvisi.length, 0);
  assert.equal(scorri([[0, t], [0.5, t]]).avvisi[0].titolo, 'Occhio: vedo una persona a terra!');
  assert.equal(scorri([[0, t], [0.5, uno]]).eventi.at(-1), 'Falso allarme: nessuno a terra');
  assert.equal(scorri([[0, t], [0.5, t]], { ...CFG_BASE, terra: false }).avvisi.length, 0);
  assert.equal(scorri([[0, { fumo: 'si' }], [0.5, t]]).avvisi.length, 0);   // un sospetto non ne conferma un altro
});

test('fumo: prima chiede conferma, poi avvisa, poi ripete ogni 5 minuti', () => {
  const f = { fumo: 'si' };
  assert.equal(scorri([[0, f]]).avvisi.length, 0); assert.equal(scorri([[0, f]]).conferma, true);
  assert.deepEqual(scorri([[0, f], [0.2, f], [2, f], [5.3, f]]).avvisi.map((a) => a.min), [0.2, 5.3]);
  assert.equal(scorri([[0, f], [0.2, { incendio: 'si' }]]).avvisi.length, 1);
  assert.equal(scorri([[0, f], [10, f]]).avvisi.length, 0);
  assert.equal(scorri([[0, f], [0.2, {}]]).eventi.at(-1), 'Falso allarme: niente fumo o fuoco');
});

test('AI muta: un solo avviso, poi si riparte', () => {
  let st = {}; let n = 0;
  for (let i = 0; i < 9; i++) { const r = errore(st, 'x', T0); st = r.st; n += r.avvisi.length; }
  assert.equal(n, 1);
  const r = valuta(st, vista(), CFG_BASE, T0);
  assert.equal(r.st.avvisoErrori, false); assert.equal(r.st.errori, 0);
});

test('pausa: chiude la visita e il conto di «nessuno» riparte dalla fine', () => {
  const { st } = scorri([[0, uno], [20, uno]]);
  const p = pausa(st, T0 + 300 * M, T0 + 21 * M);
  assert.equal(p.dentro, 0); assert.deepEqual(presenza(p, T0 + 21 * M), { n: 1, ms: 20 * M });
  const cfg = { ...CFG_BASE, nessuno: 3 };
  assert.equal(valuta(p, vista(), cfg, T0 + 310 * M).avvisi.length, 0);
  assert.equal(valuta(p, vista(), cfg, T0 + 481 * M).avvisi.length, 1);
});

test('impostazioni: valori ammessi, e quelle vecchie sul fornello spariscono', () => {
  assert.deepEqual(pulisciCfg({ assenza: 10, fornello: true, massimo: 300, spazio: 50 }), { ...CFG_BASE, luogo: 'Cucina', massimo: 300, spazio: 50 });
  assert.deepEqual(pulisciCfg(undefined), CFG_BASE);
  assert.deepEqual(pulisciCfg(undefined, { entra: 'x', nessuno: 5, spazio: 9999, massimo: 99999, terra: 0 }), { ...CFG_BASE, massimo: 1500, terra: false });
  assert.deepEqual(pulisciCfg(undefined, { entra: 'notte', nessuno: 6, spazio: 0 }), { ...CFG_BASE, entra: 'notte', nessuno: 6, spazio: 0 });
});

test('ogni quanto guardare', () => {
  assert.equal(sempre({}), 600); assert.equal(sempre({ dentro: 1 }), 60);
  assert.equal(sempre({ dentro: 1, vuote: 1 }), 45); assert.equal(sempre({ dentro: 1, pericolo: 1 }), 30);
});

test('frasi', () => {
  const dice = (passi, min = 0, cfg) => riassunto(scorri(passi, cfg).st, cfg || CFG_BASE, T0 + min * M);
  assert.equal(riassunto({}, CFG_BASE, T0).livello, 'muto');
  assert.equal(dice([[0, {}]]).testo, 'Non c’è nessuno');
  assert.equal(dice([[0, uno]]).testo, 'C’è una persona');
  assert.equal(dice([[0, { persone: 3 }]]).testo, 'Ci sono 3 persone');
  assert.equal(dice([[0, { persone: 1, terra: 'si' }], [0.5, { persone: 1, terra: 'si' }]]).livello, 'allarme');
  assert.equal(durata(0), 'meno di un minuto'); assert.equal(durata(61 * M), '1 ora e 1 minuto'); assert.equal(durata(120 * M), '2 ore');
  // stato salvato dalla versione che guardava il fornello
  const vecchio = { v: { persone: 0, fornello: 'spento', fumo: 'no', incendio: 'no', visibile: 'bene', scena: 'x' }, ts: T0 - M, persona: T0 - 5 * M, accesoDa: 0 };
  assert.equal(riassunto(vecchio, CFG_BASE, T0).testo, 'Non c’è nessuno');
  assert.equal(valuta(vecchio, vista(uno), CFG_BASE, T0).eventi[0], 'È entrato qualcuno');
});

test('luogo: nei messaggi e nella domanda, ripulito; chi viene dalla versione «cucina» lo tiene', () => {
  const cfg = pulisciCfg({ luogo: '', entra: 'sempre' }, { luogo: '  Camera "di"\n Anna{} ' });
  assert.equal(cfg.luogo, 'Camera di Anna');
  assert.equal(scorri([[0, uno]], cfg).avvisi[0].titolo, 'Camera di Anna: è entrato qualcuno');
  assert.equal(scorri([[0, uno]], { ...cfg, luogo: '' }).avvisi[0].titolo, 'Occhio: è entrato qualcuno');
  assert.match(domanda('Garage'), /posto: Garage/); assert.doesNotMatch(domanda(''), /posto|cucina/i);
  assert.equal(pulisciCfg({ entra: 'no' }).luogo, 'Cucina'); assert.equal(pulisciCfg({ luogo: '' }).luogo, '');
  assert.equal(pulisciCfg(cfg, { luogo: 'x'.repeat(99) }).luogo.length, 30); assert.equal(pulisciCfg(cfg, { luogo: 5 }).luogo, 'Camera di Anna');
});

test('al buio non si insiste: una foto nera non dice se chi c’era e’ uscito', () => {
  const cfg = pulisciCfg({ luogo: 'Cucina' });
  const v = (o) => ({ persone: 0, terra: 'no', fumo: 'no', incendio: 'no', insolito: '', visibile: 'bene', scena: '', ...o });
  const buio = v({ visibile: 'no' });
  const ora = Date.UTC(2026, 11, 30, 17);
  const dentro = valuta({}, v({ persone: 1 }), cfg, ora).st;
  assert.equal(sempre(valuta(dentro, buio, cfg, ora + 60000).st), 600);        // esce e spegne la luce
  const vuota = valuta(dentro, v(), cfg, ora + 60000).st;
  assert.equal(sempre(vuota), 45);
  const spenta = valuta(vuota, buio, cfg, ora + 105000).st;
  assert.equal(sempre(spenta), 600);                                           // luce spenta prima della conferma
  assert.ok(spenta.dentro);
  assert.equal(valuta(spenta, v(), cfg, ora + 7200000).st.dentro, 0);          // torna la luce: vale come conferma
  assert.equal(sempre(valuta(spenta, v({ persone: 1 }), cfg, ora + 7200000).st), 60);
  assert.equal(sempre({ ...spenta, pericolo: ora }), 30);                      // un sospetto si ricontrolla comunque
});

test('con qualcuno gia’ visto bastano i controlli fissi, negli altri casi no', () => {
  assert.equal(soloFissi(scorri([[0, uno]]).st), true);
  assert.equal(soloFissi(scorri([[0, {}]]).st), false);                                   // stanza vuota: chi entra si vede subito
  assert.equal(soloFissi(scorri([[0, uno], [2, {}]]).st), false);                         // forse e' uscito: da confermare
  assert.equal(soloFissi(scorri([[0, uno], [2, { visibile: 'no' }]]).st), false);         // al buio: se torna la luce si guarda
  assert.equal(soloFissi(scorri([[0, { persone: 1, terra: 'si' }]]).st), false);          // sospetto aperto
  assert.equal(soloFissi(errore(scorri([[0, uno]]).st, 'x', T0 + M, CFG_BASE).st), false); // l'AI non ha risposto: riprova presto
  assert.equal(soloFissi(pausa(scorri([[0, uno]]).st, T0 + 30 * M, T0 + M)), false);
  assert.equal(soloFissi({}), false);
});

test('la domanda dice che le luci accese non sono un incendio', () => {
  assert.match(domanda('Cucina'), /luci accese NON sono un incendio: faretti e lampade/);
  assert.match(domanda('Cucina'), /incendio: "si" solo se si vedono fiamme vere/);
});

test('fumo e fuoco: con un sospetto aperto servono tutti e due i modelli', () => {
  const f = vista({ incendio: 'si' }); const s = vista({ fumo: 'si' }); const n = vista(uno);
  assert.equal(accordo(f, n).incendio, 'incerto'); assert.equal(accordo(n, f).incendio, 'no'); assert.equal(accordo(s, n).fumo, 'incerto');
  assert.equal(accordo(f, f).incendio, 'si'); assert.equal(accordo(f, s).incendio, 'si');   // uno vede fumo e l'altro fuoco: vale
  assert.equal(accordo(null, f), f); assert.equal(accordo(f, null), f); assert.equal(accordo(null, null), null);   // uno non risponde: decide l'altro
  assert.equal(accordo(vista({ persone: 1, terra: 'si' }), vista()).terra, 'si');           // persona a terra: come prima
  const st = scorri([[0, f], [0.5, f]]).st;                                                 // allarme aperto dai faretti
  const r = valuta(st, accordo(f, n), CFG_BASE, T0 + M);
  assert.equal(r.st.pericolo, 0); assert.equal(r.avvisi.length, 0);
});

test('lampada nota: si impara, chiude il falso allarme e non tocca la persona a terra', () => {
  const luci = '0'.repeat(70) + '00ff00'; const altra = '1'.repeat(76);
  assert.equal(accese(luci), true); assert.equal(accese('0'.repeat(76)), false); assert.equal(accese('zz'), false); assert.equal(accese(undefined), false);
  const fuoco = scorri([[0, { incendio: 'si' }], [0.5, { incendio: 'si' }]]).st;
  const st = lampada(fuoco, luci);
  assert.deepEqual(st.lampade, [luci]); assert.equal(st.pericolo, 0); assert.equal(st.pericoloOk, false);
  assert.deepEqual(lampada(lampada(st, altra), luci).lampade, [altra, luci]);              // niente doppioni
  assert.equal(['a', 'b', 'c', 'd', 'e'].reduce((s, x) => lampada(s, x.repeat(76)), {}).lampade.length, 4);
  const terra = scorri([[0, { persone: 1, terra: 'si' }]]).st;
  assert.ok(lampada(terra, luci).pericolo);
  const f = vista({ incendio: 'si' });
  assert.equal(accordo(vista(), f, 1).incendio, 'si'); assert.equal(accordo(f, vista(), 1).incendio, 'si'); assert.equal(accordo(vista(), vista(), 1).incendio, 'no');
  assert.match(domanda('', 1), /macchia grigia/); assert.doesNotMatch(domanda(''), /macchia grigia/);
  assert.match(domanda(''), /fiamme gialle, arancioni o rosse/);
});

test('controllo di fumo e fuoco spento: niente sospetti, il resto continua', () => {
  assert.equal(pulisciCfg({ luogo: 'Cucina', terra: true }).fuoco, false);            // anche per chi usa gia' l'app
  assert.equal(pulisciCfg({ luogo: '' }, { fuoco: 1 }).fuoco, true);
  const r = scorri([[0, { incendio: 'si', fumo: 'si' }], [0.5, { incendio: 'si' }]], CFG_BASE);
  assert.equal(r.avvisi.length, 0); assert.deepEqual(r.eventi, []); assert.ok(!r.st.pericolo);
  assert.equal(scorri([[0, { persone: 1, terra: 'si' }], [0.5, { persone: 1, terra: 'si' }]], CFG_BASE).avvisi.length, 1);
  const aperto = scorri([[0, { incendio: 'si' }], [0.5, { incendio: 'si' }]]).st;       // allarme aperto quando lo si spegne
  assert.equal(valuta(aperto, vista({ incendio: 'si' }), CFG_BASE, T0 + M).st.pericolo, 0);
  assert.doesNotMatch(domanda('', 0, false), /incendio|"fumo"/); assert.match(domanda('', 0, false), /luci che abbagliano/);
  assert.match(domanda('', 0, false), /a_terra: "si"/); assert.match(domanda('', 0, false), /insolito: una frase/);
  assert.equal(leggi('{"persone":1,"a_terra":"no"}').incendio, 'incerto');
});

test('frequenza delle foto scelta dall’utente', () => {
  const cfg = pulisciCfg({ luogo: '' }, { gente: '20', vuota: 120 });
  assert.equal(cfg.gente, 20); assert.equal(cfg.vuota, 120);
  assert.equal(sempre({ dentro: 1 }, cfg), 20); assert.equal(sempre({ dentro: 1, vuote: 1 }, cfg), 20); assert.equal(sempre({}, cfg), 120);
  assert.equal(sempre({ dentro: 1, v: { visibile: 'no' } }, cfg), 120); assert.equal(sempre({ pericolo: 1 }, cfg), 30);
  assert.deepEqual([pulisciCfg(cfg, { gente: 1, vuota: 99999 })].map((c) => [c.gente, c.vuota])[0], [10, 600]);
  assert.equal(pulisciCfg(cfg, { gente: 'x' }).gente, 20); assert.equal(pulisciCfg({ luogo: 'Cucina' }).gente, 60);
});
