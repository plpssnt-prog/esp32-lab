// «Chiedi all'AI»: domande sul progetto, errori e modifiche al codice (Workers AI tramite /api/ai)
import { h } from './widgets.js';

const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

function inline(s) {
  return esc(s)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>');
}

// markdown essenziale: paragrafi, elenchi, titoletti, blocchi di codice
function rendi(testo, onCodice) {
  const box = h('div', { class: 'ai-txt' });
  const parti = testo.split(/```(\w*)\n?([\s\S]*?)```/g);
  for (let i = 0; i < parti.length; i++) {
    if (i % 3 === 0) {
      const righe = parti[i].split('\n');
      let lista = null;
      let para = [];
      const chiudiPara = () => { if (para.length) { const p = h('p'); p.innerHTML = inline(para.join(' ')); box.append(p); para = []; } };
      for (const r of righe) {
        const t = r.trim();
        const li = t.match(/^([-*•]|\d+[.)])\s+(.*)/);
        const tit = t.match(/^#{1,4}\s+(.*)/);
        if (li) {
          chiudiPara();
          const tipo = /\d/.test(li[1]) ? 'ol' : 'ul';
          if (!lista || lista.tagName.toLowerCase() !== tipo) { lista = h(tipo); box.append(lista); }
          const el = h('li'); el.innerHTML = inline(li[2]); lista.append(el);
        } else if (tit) {
          chiudiPara(); lista = null;
          const el = h('h4'); el.innerHTML = inline(tit[1]); box.append(el);
        } else if (!t) {
          chiudiPara(); lista = null;
        } else {
          lista = null; para.push(t);
        }
      }
      chiudiPara();
    } else if (i % 3 === 2) {
      const lang = parti[i - 1];
      const codice = parti[i].replace(/\s+$/, '') + '\n';
      const pre = h('pre', { class: 'ai-code' }, codice);
      const azioni = h('div', { class: 'btn-row' },
        h('button', { class: 'btn ghost small', onclick: () => navigator.clipboard.writeText(codice) }, 'Copia'));
      if (onCodice && (lang === 'python' || lang === 'py' || /async def main\(lab\)/.test(codice))) {
        azioni.prepend(h('button', { class: 'btn small', onclick: () => onCodice(codice) }, 'Usa questo codice'));
      }
      box.append(pre, azioni);
    }
  }
  return box;
}

const SUGGERIMENTI = {
  progetto: [
    'Spiegami il codice riga per riga, in modo semplice',
    'Ho un errore nei messaggi: cosa significa e come lo risolvo?',
    'Non funziona: cosa devo controllare nei collegamenti?',
    'Proponi una variante del progetto e scrivi il codice',
  ],
  console: [
    'Cosa significano questi messaggi della scheda?',
    'C’è un errore: qual è la causa e come lo risolvo?',
  ],
};

/**
 * Card «Chiedi all'AI».
 * contesto(): stringa con tutto quello che l'AI deve sapere (progetto, codice, messaggi, scheda)
 * onCodice(codice): opzionale, applica il codice proposto
 */
export function aiCard({ contesto, onCodice, tipo = 'progetto', titolo = 'Chiedi all’AI' }) {
  const storia = [];
  const chat = h('div', { class: 'ai-chat' });
  const domanda = h('textarea', { class: 'ai-in', rows: 2, placeholder: 'Scrivi una domanda sul progetto, su un errore o su una modifica…' });
  const invia = h('button', { class: 'btn' }, 'Chiedi');
  const nuova = h('button', { class: 'btn ghost small', hidden: '' }, 'Nuova conversazione');

  const chiedi = async (testo) => {
    testo = (testo || domanda.value).trim();
    if (!testo || invia.disabled) return;
    domanda.value = '';
    chat.append(h('div', { class: 'ai-q' }, testo));
    const attesa = h('div', { class: 'ai-a muted' }, 'Sto pensando…');
    chat.append(attesa);
    invia.disabled = true;
    try {
      const r = await fetch('/api/ai', {
        method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ domanda: testo, contesto: await contesto(), storia }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || 'L’AI non è raggiungibile');
      attesa.className = 'ai-a';
      attesa.textContent = '';
      attesa.append(rendi(j.risposta, onCodice));
      storia.push({ role: 'user', content: testo }, { role: 'assistant', content: j.risposta });
      nuova.hidden = false;
    } catch (e) {
      attesa.className = 'ai-a err';
      attesa.textContent = (navigator.onLine ? '' : 'Sei offline. ') + e.message;
    } finally {
      invia.disabled = false;
    }
  };
  invia.onclick = () => chiedi();
  domanda.addEventListener('keydown', (e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) chiedi(); });
  nuova.onclick = () => { storia.length = 0; chat.textContent = ''; nuova.hidden = true; };

  return h('details', { class: 'card ai-card' },
    h('summary', {}, h('h2', {}, '✨ ' + titolo)),
    h('p', { class: 'hint' }, 'L’AI legge il progetto, il codice e gli ultimi messaggi della scheda. Può sbagliare: controlla prima di collegare tensioni o motori.'),
    h('div', { class: 'ai-sugg' }, SUGGERIMENTI[tipo].map((s) => h('button', { class: 'chip', onclick: () => chiedi(s) }, s))),
    chat,
    domanda,
    h('div', { class: 'btn-row' }, invia, nuova),
  );
}
