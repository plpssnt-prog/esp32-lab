// «Occhio in cucina»: domanda per l'AI, lettura della risposta e regole degli avvisi.
// Funzioni pure (niente rete ne' storage): si provano con «node --test test/*.test.mjs».

export const CFG_BASE = { assenza: 10, fornello: true, massimo: 600, spazio: 200 };
const LIMITI = { assenza: [3, 60], massimo: [50, 1500] };

export const SPAZI = [0, 50, 200, 500];   // MB per l'archivio delle foto (0 = non conservare le nuove)
export const GIORNI_FOTO = 30;
export const VIDEO = 300;                 // secondi di video in diretta, poi si spegne da solo
export const SEMPRE = 600;              // secondi: una foto all'AI anche se non cambia niente
export const SEMPRE_ACCESO = 120;       // ... mentre il fornello risulta acceso
export const PARTENZE = { corrente: 'Scheda riaccesa: era mancata la corrente', riavvio: 'Scheda riavviata', programma: 'Programma avviato' };
export const VEGLIA = 15;               // minuti di silenzio prima dell'avviso «non si fa sentire»
const RIPETI_FORNELLO = 15 * 60000;
const RIPETI_PERICOLO = 5 * 60000;
const CONFERMA_ENTRO = 3 * 60000;
const ERRORI_AVVISO = 5;

export const GEMMA = '@cf/google/gemma-4-26b-a4b-it';
export const SCOUT = '@cf/meta/llama-4-scout-17b-16e-instruct';

export const DOMANDA = 'Foto di una piccola telecamera fissa in una cucina di casa. Serve per la sicurezza: guarda bene i fornelli. ' +
  'Rispondi SOLO con un oggetto JSON, senza altro testo: {"persone": numero, "fornello": "acceso|spento|incerto", "fumo": "si|no|incerto", ' +
  '"incendio": "si|no|incerto", "insolito": "testo", "visibile": "bene|male|no", "scena": "testo"}. ' +
  'persone: quante persone vedi, anche parziali o di spalle. ' +
  'fornello: "acceso" solo se vedi una fiamma o una piastra rossa; "spento" se vedi i fuochi senza fiamma; "incerto" se i fuochi non si vedono o sono coperti. ' +
  'fumo: "si" solo se c’è fumo vero nella stanza; il vapore di una pentola, i riflessi e la foto sfocata NON sono fumo. ' +
  'incendio: "si" solo se qualcosa brucia fuori dal fornello; la fiamma normale sotto una pentola NON è un incendio. ' +
  'insolito: una frase breve solo per un possibile pericolo o danno (acqua a terra, persona a terra, oggetto che tocca la fiamma), altrimenti "". ' +
  'visibile: "no" se la foto è nera o illeggibile. scena: una frase breve in italiano. Descrivi solo quello che si vede davvero.';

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
  if (!('persone' in d) && !('fornello' in d)) return null;
  return {
    persone: Math.max(0, Math.min(99, Math.round(Number(d.persone) || 0))),
    fornello: scegli(d.fornello, ['acceso', 'spento', 'incerto'], 'incerto'),
    fumo: scegli(d.fumo, ['si', 'no', 'incerto'], 'incerto'),
    incendio: scegli(d.incendio, ['si', 'no', 'incerto'], 'incerto'),
    visibile: scegli(d.visibile, ['bene', 'male', 'no'], 'bene'),
    insolito: String(d.insolito || '').trim().slice(0, 160),
    scena: String(d.scena || '').trim().slice(0, 200),
  };
}

export function pulisciCfg(vecchia, nuova) {
  const c = { ...CFG_BASE, ...vecchia };
  for (const k of Object.keys(LIMITI)) {
    const n = Math.round(Number(nuova && nuova[k]));
    if (nuova && k in nuova && Number.isFinite(n)) c[k] = Math.max(LIMITI[k][0], Math.min(LIMITI[k][1], n));
  }
  if (nuova && SPAZI.includes(nuova.spazio)) c.spazio = nuova.spazio;
  if (nuova && 'fornello' in nuova) c.fornello = !!nuova.fornello;
  return c;
}

const minuti = (ms) => Math.floor(ms / 60000);
const daMin = (ms) => { const n = minuti(ms); return n === 1 ? '1 minuto' : n + ' minuti'; };

// da quanto il fornello e' acceso senza che si veda nessuno (ms), 0 se spento
export function incustodito(st, ora) {
  if (!st.accesoDa || (st.vistoAcceso || 0) < 2) return 0;
  return Math.max(0, ora - Math.max(st.accesoDa, st.persona || 0));
}

// Aggiorna lo stato con quello che ha visto l'AI.
// Restituisce { st, avvisi: [{titolo, testo}], eventi: [testo], conferma: serve subito un'altra foto }
export function valuta(prima, v, cfg, ora) {
  const st = { ...prima, v, ts: ora, errori: 0 };
  const avvisi = [];
  const eventi = [];
  let conferma = false;
  if (prima.avvisoErrori) { st.avvisoErrori = false; eventi.push('L’AI risponde di nuovo'); }

  if (v.persone > 0) st.persona = ora;

  // ---- fornello: un solo sguardo puo' sbagliare, quindi ne servono due per crederci
  if (v.fornello === 'acceso') {
    st.nonAcceso = 0;
    st.vistoAcceso = (prima.vistoAcceso || 0) + 1;
    if (!prima.accesoDa) st.accesoDa = ora;
    if (st.vistoAcceso === 2) eventi.push('Fornello acceso');
  } else if (prima.accesoDa) {
    // «incerto» con qualcuno davanti non conta: probabilmente copre la fiamma
    if (v.fornello === 'spento') st.nonAcceso = (prima.nonAcceso || 0) + 1.5;
    else if (!v.persone && v.visibile === 'bene') st.nonAcceso = (prima.nonAcceso || 0) + 1;
    if (st.nonAcceso >= 3) {
      if ((prima.vistoAcceso || 0) >= 2) eventi.push('Fornello spento dopo ' + daMin(ora - prima.accesoDa));
      st.accesoDa = 0; st.vistoAcceso = 0; st.nonAcceso = 0; st.avvisoFornello = 0;
    }
  }

  // ---- fumo o fuoco: si avvisa solo se lo conferma una seconda foto
  const pericolo = v.incendio === 'si' ? 'fuoco' : v.fumo === 'si' ? 'fumo' : '';
  if (pericolo) {
    const confermato = prima.pericolo && (prima.pericoloOk || ora - prima.pericolo <= CONFERMA_ENTRO);
    if (!confermato) {
      st.pericolo = ora; st.pericoloOk = false;
      conferma = true;
      eventi.push('Forse c’è ' + pericolo + ': controllo con un’altra foto');
    } else {
      st.pericoloOk = true;
      if (!prima.avvisoPericolo || ora - prima.avvisoPericolo >= RIPETI_PERICOLO) {
        st.avvisoPericolo = ora;
        eventi.push('ALLARME: vedo ' + pericolo);
        avvisi.push({ titolo: 'Cucina: vedo ' + pericolo + '!', testo: v.scena || 'Guarda subito la foto.' });
      }
    }
  } else if (prima.pericolo) {
    eventi.push(prima.pericoloOk ? 'Non vedo più fumo o fuoco' : 'Falso allarme: niente fumo o fuoco');
    st.pericolo = 0; st.pericoloOk = false; st.avvisoPericolo = 0;
  }

  // ---- fornello acceso e nessuno in vista
  if (v.persone > 0) st.avvisoFornello = 0;
  const solo = incustodito(st, ora);
  if (cfg.fornello && solo >= cfg.assenza * 60000 && (!st.avvisoFornello || ora - st.avvisoFornello >= RIPETI_FORNELLO)) {
    st.avvisoFornello = ora;
    eventi.push('AVVISO: fornello acceso, nessuno da ' + daMin(solo));
    avvisi.push({ titolo: 'Cucina: fornello acceso e nessuno in vista', testo: `Non vedo nessuno da ${daMin(solo)}. ${v.scena}`.trim() });
  }

  if (v.insolito && v.insolito !== prima.insolito) eventi.push('Insolito: ' + v.insolito);
  st.insolito = v.insolito || prima.insolito || '';
  return { st, avvisi, eventi, conferma };
}

// l'AI non ha risposto: dopo qualche tentativo di fila bisogna saperlo, altrimenti la cucina non e' controllata
export function errore(prima, testo, ora) {
  const st = { ...prima, errori: (prima.errori || 0) + 1, ultimoErrore: String(testo).slice(0, 160) };
  const avvisi = [];
  const eventi = [];
  if (st.errori >= ERRORI_AVVISO && !prima.avvisoErrori) {
    st.avvisoErrori = true;
    eventi.push('L’AI non risponde: cucina non controllata');
    avvisi.push({ titolo: 'Cucina: non riesco a controllare', testo: 'L’AI non risponde da un po’: guarda tu la foto. (' + st.ultimoErrore + ')' });
  }
  return { st, avvisi, eventi };
}

// l'utente dice «ci sono io»: riparte il conto dei minuti senza nessuno
export const ciSono = (st, ora) => ({ ...st, persona: ora, avvisoFornello: 0 });

// con un sospetto aperto si riguarda spesso, anche se la foto di conferma non e' riuscita
export const sempre = (st) => (st.pericolo ? 30 : st.accesoDa ? SEMPRE_ACCESO : SEMPRE);

// una frase per l'app e per /stato su Telegram, con il livello: ok | attenzione | allarme | muto
export function riassunto(st, cfg, ora) {
  if (st.pausaFino > ora) return { livello: 'muto', testo: 'In pausa' };
  if (!st.v) return { livello: 'muto', testo: 'Nessun controllo ancora' };
  const v = st.v;
  if (st.pericoloOk) return { livello: 'allarme', testo: v.incendio === 'si' ? 'Vedo fuoco!' : 'Vedo fumo!' };
  if (st.avvisoErrori) return { livello: 'attenzione', testo: 'L’AI non risponde: cucina non controllata' };
  const solo = incustodito(st, ora);
  if (cfg.fornello && solo >= cfg.assenza * 60000) return { livello: 'allarme', testo: 'Fornello acceso, nessuno da ' + daMin(solo) };
  if (st.pericolo) return { livello: 'attenzione', testo: 'Sto ricontrollando: forse c’è fumo' };
  if (v.visibile === 'no') return { livello: 'attenzione', testo: 'È buio o l’obiettivo è coperto: non vedo la cucina' };
  const gente = v.persone ? (v.persone === 1 ? 'c’è una persona' : 'ci sono ' + v.persone + ' persone') : 'nessuno in vista';
  if ((st.vistoAcceso || 0) >= 2) return { livello: v.persone ? 'ok' : 'attenzione', testo: 'Fornello acceso, ' + gente };
  if (v.fornello === 'spento') return { livello: 'ok', testo: 'Fornello spento, ' + gente };
  return { livello: 'ok', testo: gente[0].toUpperCase() + gente.slice(1) };
}
