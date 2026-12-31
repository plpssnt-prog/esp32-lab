// «Occhio» (nato per la cucina, da cui i nomi nel codice): domanda per l'AI, lettura della risposta e regole degli avvisi.
// Funzioni pure (niente rete ne' storage): si provano con «node --test test/*.test.mjs».

// entra: avviso quando arriva qualcuno (no | sempre | notte); nessuno: ore senza vedere nessuno (0 = mai)
// luogo: nome del posto controllato, scelto dall'utente («Cucina», «Ingresso»...); vuoto = non detto
// fuoco: controllo di fumo e fuoco; spento di base, perche' con una telecamera scarsa i faretti sembrano fiamme
export const CFG_BASE = { luogo: '', entra: 'no', nessuno: 0, terra: true, fuoco: false, massimo: 600, spazio: 200, gente: 60, vuota: 600 };
// gente, vuota: secondi tra due foto con qualcuno in stanza e a stanza vuota (oltre 10 minuti la scheda sembrerebbe muta)
const LIMITI = { massimo: [50, 1500], gente: [10, 600], vuota: [30, 600] };
const AMMESSI = { entra: ['no', 'sempre', 'notte'], nessuno: [0, 3, 6, 12, 24] };
const NOTTE = [22, 7];

export const SPAZI = [0, 50, 200, 500];   // MB per l'archivio delle foto (0 = non conservare le nuove)
export const GIORNI_FOTO = 30;
export const VIDEO = 300;                 // secondi di video in diretta, poi si spegne da solo
export const CONFERMA_USCITA = 45;         // secondi: appena non si vede piu' nessuno serve una seconda foto per crederci
export const PARTENZE = { corrente: 'Scheda riaccesa: era mancata la corrente', riavvio: 'Scheda riavviata', programma: 'Programma avviato' };
export const VEGLIA = 15;               // minuti di silenzio prima dell'avviso «non si fa sentire»
const RIPETI_ENTRA = 10 * 60000;
const RIPETI_PERICOLO = 5 * 60000;
const CONFERMA_ENTRO = 3 * 60000;
const ERRORI_AVVISO = 5;

export const GEMMA = '@cf/google/gemma-4-26b-a4b-it';
export const SCOUT = '@cf/meta/llama-4-scout-17b-16e-instruct';

// coperta: la scheda ha coperto di grigio una lampada nota (vedi lampada). Provato il 31/12/2026: nessuna frase, da sola,
// basta a far distinguere ai modelli un faretto che abbaglia da una fiammata
export const domanda = (luogo, coperta, fuoco = true) => 'Foto di una telecamera fissa' + (luogo ? ' (posto: ' + luogo + ')' : '') + '. Serve per sapere se ci sono persone e se stanno bene. ' +
  'Rispondi SOLO con un oggetto JSON, senza altro testo: {"persone": numero, "a_terra": "si|no|incerto", ' +
  (fuoco ? '"fumo": "si|no|incerto", "incendio": "si|no|incerto", ' : '') + '"insolito": "testo", "visibile": "bene|male|no", "scena": "testo"}. ' +
  'persone: quante persone vere ci sono nell’inquadratura. Conta anche chi si vede solo in parte (mani, braccia, gambe, schiena) o al bordo della foto. ' +
  'NON contare animali, quadri, fotografie, schermi, riflessi, vestiti appesi. ' +
  'a_terra: "si" solo se una persona è sdraiata o caduta sul pavimento; chi è seduto, chinato, in ginocchio, a letto o sul divano NON è a terra. ' +
  (fuoco ? 'fumo: "si" solo se c’è fumo vero; vapore, nebbia, aloni attorno alle luci, riflessi e la foto sfocata NON sono fumo. ' +
    'incendio: "si" solo se si vedono fiamme vere, con la forma irregolare del fuoco, che bruciano qualcosa che non dovrebbe bruciare; la fiamma normale di un fornello, di un camino, di una candela o di un barbecue NON è un incendio. ' +
    'Le luci accese NON sono un incendio: faretti e lampade (anche sotto la cappa o sopra i fuochi), i loro aloni, le macchie molto chiare, bianche, gialle o arancioni, e i riflessi su acciaio, pentole e piastrelle. ' +
    (coperta ? 'La macchia grigia uniforme è stata messa apposta per coprire una lampada: ignorala, non è fumo né un guasto. Se si vedono fiamme gialle, arancioni o rosse fuori da lì, è un incendio. '
      : 'Se si vedono fiamme gialle, arancioni o rosse che bruciano qualcosa, è un incendio. ')
    : 'Le macchie bianche molto chiare sono luci che abbagliano la telecamera: non sono fuoco né fumo e non vanno nominate. ') +
  'insolito: una frase breve solo per un possibile danno (per esempio acqua sul pavimento), altrimenti "". ' +
  'visibile: "no" se la foto è nera o illeggibile. ' +
  'scena: una frase breve in italiano su cosa fanno le persone; se non c’è nessuno, su quello che si nota. Non dire chi sono e non indicarne l’età. Descrivi solo quello che si vede davvero.';

const scegli = (v, ammessi, altrimenti) => {
  const s = String(v ?? '').trim().toLowerCase().replace('ì', 'i');
  return ammessi.includes(s) ? s : altrimenti;
};

export function leggi(testo) {
  const m = String(testo || '').match(/\{[\s\S]*\}/);
  if (!m) return null;
  let d;
  try { d = JSON.parse(m[0]); } catch (e) {
    try { d = JSON.parse(m[0].replace(/\r?\n/g, ' ')); } catch (e2) { return null; }
  }
  if (!('persone' in d)) return null;
  const persone = Math.max(0, Math.min(99, Math.round(Number(d.persone) || 0)));
  return {
    persone,
    terra: scegli(d.a_terra, ['si', 'no', 'incerto'], 'incerto'),
    fumo: scegli(d.fumo, ['si', 'no', 'incerto'], 'incerto'),
    incendio: scegli(d.incendio, ['si', 'no', 'incerto'], 'incerto'),
    visibile: scegli(d.visibile, ['bene', 'male', 'no'], 'bene'),
    insolito: String(d.insolito || '').trim().slice(0, 160),
    scena: String(d.scena || '').trim().slice(0, 200),
  };
}

// Lampade che abbagliano: le caselle bianchissime della foto (300 bit in esadecimale, dalla scheda). L'utente dice «e' solo
// una luce» e da allora la scheda copre quella macchia prima di mandare la foto all'AI.
export const LUCI = /^[0-9a-f]{76}$/;
export const LAMPADE = 4;
export const accese = (luci) => LUCI.test(luci || '') && !/^0+$/.test(luci);
export function lampada(prima, luci) {
  const st = { ...prima, lampade: [...(prima.lampade || []).filter((x) => x !== luci), luci].slice(-LAMPADE) };
  if (prima.pericolo && prima.tipo !== 'terra') Object.assign(st, { pericolo: 0, pericoloOk: false, avvisoPericolo: 0, tipo: '' });
  return st;
}

// con un sospetto aperto la foto la guardano due modelli: fumo o fuoco valgono solo se li vedono tutti e due (un modello
// solo puo' scambiare i faretti della cappa per un incendio, foto dopo foto). Per il resto vale il primo.
export function accordo(a, b, coperta) {
  if (!a || !b) return a || b;
  const brucia = (v) => v.incendio === 'si' || v.fumo === 'si';
  if (brucia(a) === brucia(b)) return a;
  if (coperta) return brucia(a) ? a : { ...a, incendio: b.incendio, fumo: b.fumo };   // la lampada non inganna piu': ne basta uno
  const dubbio = (x) => (x === 'si' ? 'incerto' : x);
  return { ...a, incendio: dubbio(a.incendio), fumo: dubbio(a.fumo) };
}

export function pulisciCfg(vecchia, nuova = {}) {
  const c = {};
  for (const k of Object.keys(CFG_BASE)) c[k] = vecchia && k in vecchia ? vecchia[k] : CFG_BASE[k];
  for (const k of Object.keys(LIMITI)) {
    const n = Math.round(Number(nuova[k]));
    if (k in nuova && Number.isFinite(n)) c[k] = Math.max(LIMITI[k][0], Math.min(LIMITI[k][1], n));
  }
  for (const k of Object.keys(AMMESSI)) if (AMMESSI[k].includes(nuova[k])) c[k] = nuova[k];
  if (SPAZI.includes(nuova.spazio)) c.spazio = nuova.spazio;
  // prima l'app guardava solo la cucina: chi ha impostazioni senza luogo viene da li'
  if (vecchia && !('luogo' in vecchia)) c.luogo = 'Cucina';
  if (typeof nuova.luogo === 'string') c.luogo = nuova.luogo.replace(/[^\p{L}\p{N} '’.-]/gu, '').replace(/\s+/g, ' ').trim().slice(0, 30);
  if ('terra' in nuova) c.terra = !!nuova.terra;
  if ('fuoco' in nuova) c.fuoco = !!nuova.fuoco;
  return c;
}

// durata leggibile: «meno di un minuto», «1 minuto», «2 ore e 5 minuti»
export function durata(ms) {
  const min = Math.floor(ms / 60000);
  if (min < 1) return 'meno di un minuto';
  const h = Math.floor(min / 60);
  const m = min % 60;
  return [h && (h === 1 ? '1 ora' : h + ' ore'), m && (m === 1 ? '1 minuto' : m + ' minuti')].filter(Boolean).join(' e ');
}

const italia = (ts, o) => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Rome', ...o }).format(ts);
export const giornoItalia = (ts) => italia(ts, { year: 'numeric', month: '2-digit', day: '2-digit' });
export function notte(ts) {
  const h = Number(italia(ts, { hour: '2-digit', hourCycle: 'h23' }));
  return h >= NOTTE[0] || h < NOTTE[1];
}

// inizio dei messaggi su Telegram
export const nome = (cfg) => (cfg && cfg.luogo) || 'Occhio';
const quante = (n) => (n === 1 ? 'una persona' : n + ' persone');
const NOMI = { fuoco: 'fuoco', fumo: 'fumo', terra: 'una persona a terra' };

// visite e tempo di oggi, compresa quella in corso
export function presenza(st, ora) {
  const g = st.gente && st.gente.giorno === giornoItalia(ora) ? st.gente : { n: 0, ms: 0 };
  return { n: g.n, ms: g.ms + (st.dentro ? Math.max(0, (st.persona || ora) - st.dentro) : 0) };
}

// Aggiorna lo stato con quello che ha visto l'AI.
// Restituisce { st, avvisi: [{titolo, testo}], eventi: [testo], conferma: serve subito un'altra foto }
export function valuta(prima, v, cfg, ora) {
  const st = { ...prima, v, ts: ora, errori: 0 };
  const avvisi = [];
  const eventi = [];
  let conferma = false;
  if (prima.avvisoErrori) { st.avvisoErrori = false; eventi.push('L’AI risponde di nuovo'); }
  if (!st.da) st.da = ora;                      // da quando si guarda (per «nessuno da N ore»)

  // ---- persone: chi entra si annota subito, chi esce solo dopo due foto senza nessuno
  const oggi = giornoItalia(ora);
  const gente = prima.gente && prima.gente.giorno === oggi ? prima.gente : { giorno: oggi, n: prima.dentro ? 1 : 0, ms: 0 };
  st.gente = gente;
  if (v.persone > 0) {
    st.persona = ora; st.vuote = 0;
    if (!prima.dentro) {
      st.dentro = ora; st.max = v.persone;
      st.gente = { ...gente, n: gente.n + 1 };
      eventi.push(v.persone === 1 ? 'È entrato qualcuno' : 'Sono entrate ' + quante(v.persone));
      if ((cfg.entra === 'sempre' || (cfg.entra === 'notte' && notte(ora))) && ora - (prima.avvisoEntra || 0) >= RIPETI_ENTRA) {
        st.avvisoEntra = ora;
        avvisi.push({ titolo: v.persone === 1 ? nome(cfg) + ': è entrato qualcuno' : nome(cfg) + ': sono entrate ' + quante(v.persone), testo: v.scena });
      }
    } else if (v.persone > (prima.max || 1)) {
      st.max = v.persone;
      eventi.push('Ora sono in ' + v.persone);
    }
    if (prima.avvisoNessuno) { st.avvisoNessuno = false; eventi.push('Rivedo qualcuno'); }
  } else if (v.visibile !== 'no') {            // al buio non si puo' dire che non c'e' nessuno
    if (prima.dentro) {
      st.vuote = (prima.vuote || 0) + 1;
      if (st.vuote >= 2) {
        const ms = Math.max(0, (prima.persona || ora) - prima.dentro);
        eventi.push('Non c’è più nessuno: qualcuno c’è stato per ' + durata(ms));
        st.gente = { ...gente, ms: gente.ms + ms };
        st.dentro = 0; st.vuote = 0; st.max = 0;
      }
    }
    const da = Math.max(st.persona || 0, st.da);
    if (cfg.nessuno && !st.dentro && !prima.avvisoNessuno && ora - da >= cfg.nessuno * 3600000) {
      st.avvisoNessuno = true;
      eventi.push('AVVISO: nessuno da ' + durata(ora - da));
      avvisi.push({ titolo: nome(cfg) + ': non vedo nessuno da ' + durata(ora - da), testo: v.scena });
    }
  }

  // ---- fumo, fuoco o persona a terra: si avvisa solo se lo conferma una seconda foto
  const pericolo = cfg.fuoco && v.incendio === 'si' ? 'fuoco' : cfg.fuoco && v.fumo === 'si' ? 'fumo' : cfg.terra && v.terra === 'si' && v.persone > 0 ? 'terra' : '';
  if (pericolo) {
    const stesso = (prima.tipo === 'terra') === (pericolo === 'terra');
    const confermato = prima.pericolo && stesso && (prima.pericoloOk || ora - prima.pericolo <= CONFERMA_ENTRO);
    st.tipo = pericolo;
    if (!confermato) {
      st.pericolo = ora; st.pericoloOk = false; st.avvisoPericolo = 0;
      conferma = true;
      eventi.push('Forse c’è ' + NOMI[pericolo] + ': controllo con un’altra foto');
    } else {
      st.pericoloOk = true;
      if (!prima.avvisoPericolo || ora - prima.avvisoPericolo >= RIPETI_PERICOLO) {
        st.avvisoPericolo = ora;
        eventi.push('ALLARME: vedo ' + NOMI[pericolo]);
        avvisi.push({ titolo: nome(cfg) + ': vedo ' + NOMI[pericolo] + '!', testo: v.scena || 'Guarda subito la foto.' });
      }
    }
  } else if (prima.pericolo) {
    const cosa = prima.tipo === 'terra' ? 'nessuno a terra' : 'niente fumo o fuoco';
    eventi.push(prima.pericoloOk ? 'Allarme finito: ' + cosa : 'Falso allarme: ' + cosa);
    st.pericolo = 0; st.pericoloOk = false; st.avvisoPericolo = 0; st.tipo = '';
  }

  if (v.insolito && v.insolito !== prima.insolito) eventi.push('Insolito: ' + v.insolito);
  st.insolito = v.insolito || prima.insolito || '';
  return { st, avvisi, eventi, conferma };
}

// l'AI non ha risposto: dopo qualche tentativo di fila bisogna saperlo, altrimenti nessuno controlla
export function errore(prima, testo, ora, cfg) {
  const st = { ...prima, errori: (prima.errori || 0) + 1, ultimoErrore: String(testo).slice(0, 160) };
  const avvisi = [];
  const eventi = [];
  if (st.errori >= ERRORI_AVVISO && !prima.avvisoErrori) {
    st.avvisoErrori = true;
    eventi.push('L’AI non risponde: nessun controllo');
    avvisi.push({ titolo: nome(cfg) + ': non riesco a controllare', testo: 'L’AI non risponde da un po’: guarda tu la foto. (' + st.ultimoErrore + ')' });
  }
  return { st, avvisi, eventi };
}

// pausa (fino = quando finisce, 0 = finisce adesso): dopo si riparte da zero, quello che si vedeva prima e' vecchio
export function pausa(prima, fino, ora) {
  const st = { ...prima, pausaFino: fino, da: fino || ora, dentro: 0, vuote: 0, max: 0, persona: prima.persona || 0,
    avvisoNessuno: false, pericolo: 0, pericoloOk: false, avvisoPericolo: 0, tipo: '' };
  if (prima.dentro) {
    const oggi = giornoItalia(ora);
    st.gente = { giorno: oggi, n: prima.gente && prima.gente.giorno === oggi ? prima.gente.n : 1, ms: presenza(prima, ora).ms };
  }
  return st;
}

// con un sospetto aperto si riguarda spesso, anche se la foto di conferma non e' riuscita. Al buio no: una foto nera
// non conferma che chi c'era e' uscito, e quando torna la luce e' la scheda ad accorgersene
const buio = (st) => !!st.v && st.v.visibile === 'no';
export const sempre = (st, cfg = CFG_BASE) => (st.pericolo ? 30
  : st.dentro && !buio(st) ? (st.vuote ? Math.min(CONFERMA_USCITA, cfg.gente) : cfg.gente) : cfg.vuota);

// con qualcuno gia' visto i suoi movimenti non fanno partire altre foto: bastano i controlli fissi (cfg.gente).
// Non se c'e' un sospetto, se forse e' uscito, al buio (la luce che torna va vista) o se l'AI non ha risposto
export const soloFissi = (st) => !!st.dentro && !st.vuote && !st.pericolo && !st.errori && !buio(st);

// una frase per l'app e per /stato su Telegram, con il livello: ok | attenzione | allarme | muto
export function riassunto(st, cfg, ora) {
  if (st.pausaFino > ora) return { livello: 'muto', testo: 'In pausa' };
  if (!st.v) return { livello: 'muto', testo: 'Nessun controllo ancora' };
  const v = st.v;
  if (st.pericoloOk) return { livello: 'allarme', testo: 'Vedo ' + (NOMI[st.tipo] || 'fumo') + '!' };
  if (st.avvisoErrori) return { livello: 'attenzione', testo: 'L’AI non risponde: nessun controllo' };
  if (st.pericolo) return { livello: 'attenzione', testo: 'Sto ricontrollando: forse c’è ' + (NOMI[st.tipo] || 'fumo') };
  if (v.visibile === 'no') return { livello: 'attenzione', testo: 'È buio o l’obiettivo è coperto: non vedo niente' };
  if (v.persone) return { livello: 'ok', testo: v.persone === 1 ? 'C’è una persona' : 'Ci sono ' + v.persone + ' persone' };
  if (st.avvisoNessuno) return { livello: 'attenzione', testo: 'Nessuno da ' + durata(ora - Math.max(st.persona || 0, st.da || 0)) };
  return { livello: 'ok', testo: 'Non c’è nessuno' };
}
