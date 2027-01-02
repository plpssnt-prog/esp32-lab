// ESP32 Lab - Worker: serve la PWA e fa da ponte su Internet tra la scheda e il telefono.
// Ogni scheda ha un codice (dev) e una chiave segreta (key); un Durable Object per scheda
// inoltra i messaggi JSON tra la scheda (role=board) e le app (role=app) via WebSocket.
import { DurableObject } from 'cloudflare:workers';
import * as cucina from './cucina.js';

const HEX = /^[0-9a-f]{8,64}$/;

const json = (o, status = 200) => new Response(JSON.stringify(o), {
  status, headers: { 'content-type': 'application/json', 'cache-control': 'no-store' },
});

const oraItalia = (ts) => new Date(ts).toLocaleTimeString('it-IT', { timeZone: 'Europe/Rome', hour: '2-digit', minute: '2-digit' });

const b64url = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const b64urlStr = (s) => b64url(new TextEncoder().encode(s));

// ---- Firebase Cloud Messaging (notifiche all'app Android). Secret del Worker: FCM_SA = JSON del service account
let fcmCache = null;   // { token, exp }
function fcmSA(env) {
  if (!env.FCM_SA) return null;
  try { return JSON.parse(env.FCM_SA); } catch (e) { return null; }
}
async function fcmAccessToken(sa) {
  const now = Math.floor(Date.now() / 1000);
  if (fcmCache && fcmCache.exp > now + 60) return fcmCache.token;
  const head = b64urlStr(JSON.stringify({ alg: 'RS256', typ: 'JWT' }));
  const body = b64urlStr(JSON.stringify({
    iss: sa.client_email, scope: 'https://www.googleapis.com/auth/firebase.messaging',
    aud: 'https://oauth2.googleapis.com/token', iat: now, exp: now + 3600,
  }));
  const pem = sa.private_key.replace(/-----[^-]+-----/g, '').replace(/\s+/g, '');
  const der = Uint8Array.from(atob(pem), (c) => c.charCodeAt(0));
  const k = await crypto.subtle.importKey('pkcs8', der, { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' }, false, ['sign']);
  const sig = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', k, new TextEncoder().encode(head + '.' + body));
  const r = await fetch('https://oauth2.googleapis.com/token', {
    method: 'POST', headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: 'grant_type=urn%3Aietf%3Aparams%3Aoauth%3Agrant-type%3Ajwt-bearer&assertion=' + head + '.' + body + '.' + b64url(sig),
  });
  const j = await r.json();
  if (!j.access_token) throw new Error('FCM: autorizzazione non riuscita');
  fcmCache = { token: j.access_token, exp: now + (j.expires_in || 3600) };
  return fcmCache.token;
}

// ---- «Chiedi all'AI» (Workers AI) ----
const AI_MODELLI = ['@cf/zai-org/glm-4.7-flash', '@cf/google/gemma-4-26b-a4b-it'];
const AI_SISTEMA = `Sei l'assistente di ESP32 Lab, una raccolta di progetti per imparare l'elettronica con la scheda Freenove ESP32-S3 WROOM CAM (sensore fotocamera GC0308, 8 MB flash, 8 MB PSRAM) programmata in MicroPython 1.27 dal telefono. L'utente è un principiante adulto, usa il kit Elegoo (breadboard, componenti, cavetti maschio-maschio) e spesso la Freenove Breakout Board FNK0091 (morsetti a vite verdi su ogni pin, pin giallo S, rosso 5V0, nero GND; le uscite 5V0 rosse funzionano solo con un alimentatore 7–12 V nel jack).

Rispondi SEMPRE in italiano, chiaro e concreto, senza giri di parole. Rispondi solo a quello che ti viene chiesto: non ripetere il contesto e non scrivere codice se non ti chiedono una modifica, una variante o una correzione. Se c'è un errore spiega la causa probabile e cosa fare passo per passo. Quando scrivi codice, dai il file completo del progetto in un unico blocco \`\`\`python (niente frammenti), mantenendo la struttura e i comandi del pannello già usati. Non inventare comandi del pannello che la PWA non ha. Se non sei sicuro, dillo e proponi una verifica.

Come funziona un progetto:
- Il file definisce \`async def main(lab):\` che il runtime avvia; usa asyncio (await asyncio.sleep_ms(...)) e non blocca mai con time.sleep lunghi o cicli senza await (altrimenti Bluetooth e Internet si bloccano).
- API del runtime (oggetto lab): lab.on('id', funzione) riceve i comandi del pannello (slider, toggle, pulsanti) con il valore; lab.send('chiave', valore) aggiorna un widget del pannello (value, led, chart...); lab.log(...) scrive nei messaggi; await lab.wifi() collega il Wi-Fi salvato e restituisce l'IP o None; await lab.serve(handler) avvia un server web con async handler(path, query, writer); await lab.reply(writer, corpo, tipo='text/html'); lab.foto(jpeg) manda una foto al ponte Internet; lab.notifica(titolo, testo) manda una notifica all'app Android (runtime 1.4, serve Internet). Usa getattr(lab, 'notifica', ...) se vuoi restare compatibile con runtime vecchi.
- Pulisci nel blocco finally (spegni motori, LED, deinit della fotocamera).

Pin usati dai progetti: GPIO2 LED blu integrato; GPIO48 LED RGB integrato (WS2812, neopixel); GPIO0 pulsante BOOT (tenuto premuto all'avvio = modalità sicura); GPIO1 e GPIO3 ingressi analogici (ADC); GPIO14 buzzer/CLK/motore IN3; GPIO21 LED esterno/DIN/I2C SDA/motore IN1; GPIO47 pulsante/CS/I2C SCL/motore IN2; GPIO42 servo/IR TX; GPIO41 HC-SR04 TRIG/PIR; GPIO40 HC-SR04 ECHO (partitore 1k/2k, i pin reggono solo 3,3 V); GPIO39 DHT11; GPIO38 ricevitore IR. NON usare GPIO4–18 (fotocamera), 19–20 (USB), 35–37 (PSRAM), 43–44 (seriale).
Alimentazione: i pin lavorano a 3,3 V e reggono pochi mA; servo e motori vanno alimentati a parte (5 V dal modulo della breadboard o dalla breakout col jack) con GND in comune. Fotocamera: il GC0308 non fa JPEG da solo, il progetto converte in software (YCbYCr) ed è lento.

Ti arrivano: il progetto (titolo, collegamenti, pannello), il codice attuale, gli ultimi messaggi della scheda e i dati della scheda. Usali per rispondere.`;

const aiLimiti = new Map();   // ip -> [timestamp] (limite grezzo per istanza)
function aiPermesso(ip) {
  const ora = Date.now();
  const v = (aiLimiti.get(ip) || []).filter((t) => ora - t < 10 * 60000);
  if (v.length >= 20) return false;
  v.push(ora);
  aiLimiti.set(ip, v);
  return true;
}

// riconoscimento nelle foto (progetto «Cosa vede la fotocamera»): modelli con la vista, il primo che risponde
const VISIONE_MODELLI = ['@cf/meta/llama-4-scout-17b-16e-instruct', '@cf/thinkingmachines/inkling-2-small'];
const VISIONE_MAX_GIORNO = 3000;
const VISIONE_DOMANDA = 'Guarda la foto scattata da una piccola telecamera in casa. Conta le persone (anche parziali, di spalle o lontane) e gli animali. ' +
  'Rispondi SOLO con un oggetto JSON, senza altro testo: {"persone": numero, "animali": [{"tipo": "gatto|cane|uccello|altro", "quanti": numero}], ' +
  '"scena": "una frase breve in italiano su cosa si vede (massimo 20 parole)", ' +
  '"descrizione": "una descrizione completa in italiano, 4-6 frasi: che ambiente è, gli oggetti e i mobili principali con colori e posizione (a sinistra, al centro, a destra, in primo piano, sullo sfondo), ' +
  'le persone e gli animali e cosa stanno facendo, la luce (naturale o artificiale, giorno o sera) e qualsiasi cosa insolita (porte o finestre aperte, luci accese, fumo, oggetti caduti)"}. ' +
  'Descrivi solo quello che si vede davvero, senza inventare; se un dettaglio non è chiaro scrivi che non si distingue. Se la foto è buia o sfocata dillo nella scena e nella descrizione.';

function base64(buf) {
  const u = new Uint8Array(buf);
  let s = '';
  for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000));
  return btoa(s);
}

function leggiVisione(testo) {
  const m = String(testo || '').match(/\{[\s\S]*\}/);
  if (!m) return null;
  let d;
  try { d = JSON.parse(m[0]); } catch (e) {
    // a volte il modello mette a capo veri dentro le stringhe: li rendiamo validi
    try { d = JSON.parse(m[0].replace(/\r?\n/g, '\\n').replace(/\t/g, ' ')); } catch (e2) { return null; }
  }
  const num = (x) => Math.max(0, Math.min(99, Math.round(Number(x) || 0)));
  const animali = (Array.isArray(d.animali) ? d.animali : [])
    .map((a) => ({ tipo: String((a && a.tipo) || 'animale').slice(0, 20).toLowerCase(), quanti: num(a && a.quanti) }))
    .filter((a) => a.quanti > 0).slice(0, 6);
  return { persone: num(d.persone), animali, scena: String(d.scena || '').slice(0, 200), descrizione: String(d.descrizione || '').slice(0, 1200) };
}

function testoRisposta(r) {
  if (!r) return '';
  if (typeof r === 'string') return r;
  if (typeof r.response === 'string') return r.response;
  const c = r.choices && r.choices[0];
  if (c && c.message && typeof c.message.content === 'string') return c.message.content;
  if (c && typeof c.text === 'string') return c.text;
  return '';
}

async function chiediAI(req, env) {
  if (!env.AI) return json({ error: 'Workers AI non è collegato al Worker (binding AI)' }, 501);
  const ip = req.headers.get('cf-connecting-ip') || 'x';
  if (!aiPermesso(ip)) return json({ error: 'Troppe domande in poco tempo: riprova tra qualche minuto' }, 429);
  const testo = await req.text();
  if (testo.length > 60000) return json({ error: 'Richiesta troppo lunga' }, 413);
  let d;
  try { d = JSON.parse(testo); } catch (e) { return json({ error: 'JSON non valido' }, 400); }
  const domanda = String(d.domanda || '').trim().slice(0, 2000);
  if (!domanda) return json({ error: 'Scrivi una domanda' }, 400);
  const contesto = String(d.contesto || '').slice(0, 40000);
  const storia = Array.isArray(d.storia) ? d.storia.slice(-6) : [];
  const messages = [{ role: 'system', content: AI_SISTEMA }];
  if (contesto) messages.push({ role: 'user', content: 'CONTESTO ATTUALE\n' + contesto }, { role: 'assistant', content: 'Ok, ho letto il contesto.' });
  for (const m of storia) {
    if ((m.role === 'user' || m.role === 'assistant') && typeof m.content === 'string') messages.push({ role: m.role, content: m.content.slice(0, 8000) });
  }
  messages.push({ role: 'user', content: domanda });
  let ultimoErrore = null;
  for (const modello of AI_MODELLI) {
    for (const extra of [{ chat_template_kwargs: { enable_thinking: false } }, {}]) {
      try {
        const r = await env.AI.run(modello, { messages, max_completion_tokens: 2500, temperature: 0.3, ...extra });
        const risposta = testoRisposta(r).replace(/<think>[\s\S]*?<\/think>/g, '').trim();
        if (risposta) return json({ risposta, modello });
        ultimoErrore = new Error('risposta vuota');
      } catch (e) { ultimoErrore = e; }
    }
  }
  return json({ error: 'L’AI non ha risposto: ' + (ultimoErrore ? ultimoErrore.message : '') }, 502);
}

async function sha256(s) {
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s));
  return [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('');
}

// ---- Telegram (allarmi ai familiari). Secret del Worker: TG_TOKEN = token del bot preso da @BotFather
const tgApi = (env, metodo, corpo) => fetch(`https://api.telegram.org/bot${env.TG_TOKEN}/${metodo}`, corpo instanceof FormData
  ? { method: 'POST', body: corpo }
  : { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(corpo || {}) });
const tgSegreto = async (env) => (await sha256('tg:' + env.TG_TOKEN)).slice(0, 32);
const tgIndice = (env) => env.RELAY.get(env.RELAY.idFromName('__telegram__'));
const interna = (stub, path, dati) => stub.fetch(new Request('https://interno' + path, { method: 'POST', body: JSON.stringify(dati) }));

async function telegramWebhook(req, env) {
  if (!env.TG_TOKEN || req.headers.get('x-telegram-bot-api-secret-token') !== await tgSegreto(env)) return new Response('no', { status: 403 });
  const u = await req.json().catch(() => ({}));
  const m = u.message;
  if (!m || !m.chat || typeof m.text !== 'string') return new Response('ok');
  const chat = m.chat.id;
  const nome = [m.from && m.from.first_name, m.from && m.from.last_name].filter(Boolean).join(' ') || 'Telegram';
  const rispondi = (text) => tgApi(env, 'sendMessage', { chat_id: chat, text });
  const [cmd, arg] = m.text.trim().split(/\s+/, 2);
  if (cmd === '/start' && arg && /^[0-9a-f]{8,64}-[0-9a-f]{16}$/.test(arg)) {
    const [dev, codice] = arg.split('-');
    const r = await (await interna(env.RELAY.get(env.RELAY.idFromName(dev)), '/tg/unisci', { codice, chat, nome })).json();
    if (r.ok) await interna(tgIndice(env), '/tg/indice', { chat, aggiungi: dev });
    await rispondi(r.ok ? `Ciao ${nome}! Da adesso ricevi qui gli allarmi della scheda «${r.scheda}».\n/foto  una foto adesso\n/stato  come va\n/stop  non ricevere più gli allarmi`
      : 'Link di invito non valido o scaduto: chiedine uno nuovo.');
    return new Response('ok');
  }
  const { devs } = await (await interna(tgIndice(env), '/tg/indice', { chat })).json();
  if (!devs.length) { await rispondi('Per ricevere gli allarmi apri il link di invito che ti hanno mandato.'); return new Response('ok'); }
  const stubs = devs.map((d) => env.RELAY.get(env.RELAY.idFromName(d)));       // i comandi valgono per tutte le stanze
  if (cmd === '/stop') {
    for (const stub of stubs) await interna(stub, '/tg/esci', { chat });
    await interna(tgIndice(env), '/tg/indice', { chat, via: true });
    await rispondi('Fatto: non riceverai più gli allarmi. Per ricominciare riapri il link di invito.');
  } else if (cmd === '/foto' || cmd === '/stato') {
    const r = await Promise.all(stubs.map(async (stub) => (await interna(stub, '/tg/comando', { chat, cmd })).json()));
    await rispondi(r.map((x) => (r.length > 1 ? x.luogo + ': ' : '') + x.text).join('\n\n'));
  } else {
    await rispondi('Comandi: /foto  una foto adesso · /stato  come va · /stop  non ricevere più gli allarmi');
  }
  return new Response('ok');
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === '/tg' && req.method === 'POST') return telegramWebhook(req, env);
    if (!url.pathname.startsWith('/api/')) return env.ASSETS.fetch(req);
    if (url.pathname === '/api/ai' && req.method === 'POST') return chiediAI(req, env);
    const dev = url.searchParams.get('dev') || '';
    const key = url.searchParams.get('key') || '';
    if (!HEX.test(dev) || !HEX.test(key) || key.length < 32) return json({ error: 'codice non valido' }, 400);
    const stub = env.RELAY.get(env.RELAY.idFromName(dev));
    return stub.fetch(req);
  },
};

// nei registri solo un pezzetto dell'id del dispositivo, mai la chiave
const tagDev = (url) => String(url.searchParams.get('dev') || '').slice(0, 4);

export class Relay extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    // il ping della scheda riceve risposta senza svegliare l'oggetto
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair('{"t":"ping"}', '{"t":"pong"}'));
  }

  async fetch(req) {
    const url = new URL(req.url);
    if (url.hostname === 'interno') return this.interna(url.pathname, await req.json());
    const h = await sha256(url.searchParams.get('key') || '');
    let stored = await this.ctx.storage.get('key');
    if (!stored) { await this.ctx.storage.put('key', h); stored = h; }   // il primo collegamento registra la chiave
    if (stored !== h) return json({ error: 'chiave errata' }, 403);

    if (url.pathname === '/api/ws') {
      if (req.headers.get('Upgrade') !== 'websocket') return json({ error: 'serve un WebSocket' }, 426);
      const role = url.searchParams.get('role') === 'board' ? 'board' : 'app';
      const pair = new WebSocketPair();
      const [client, server] = Object.values(pair);
      if (role === 'board') {
        for (const ws of this.ctx.getWebSockets('board')) { try { ws.close(1000, 'sostituita'); } catch (e) { /* */ } }
      }
      this.ctx.acceptWebSocket(server, [role]);
      server.serializeAttachment({ t: Date.now() });
      if (role === 'board') {
        console.log(JSON.stringify({ ev: 'scheda_collegata', dev: tagDev(url), colo: req.cf && req.cf.colo }));
        this.toApps('{"t":"net","board":true}');
      }
      else server.send(JSON.stringify({ t: 'net', board: this.vive().length > 0 }));
      return new Response(null, { status: 101, webSocket: client });
    }

    if (url.pathname === '/api/img') {
      const ts = (await this.ctx.storage.get('imgts')) || 0;
      if (url.searchParams.has('meta')) return json({ ts });
      const img = await this.ctx.storage.get('img');
      if (!img) return json({ error: 'nessuna foto' }, 404);
      return new Response(img, { headers: { 'content-type': 'image/jpeg', 'cache-control': 'no-store', 'x-ts': String(ts) } });
    }

    if (url.pathname === '/api/push' && req.method === 'POST') {
      if (!fcmSA(this.env)) return json({ error: 'Notifiche non configurate sul server (manca FCM_SA)' }, 501);
      const { token } = await req.json().catch(() => ({}));
      if (!token || typeof token !== 'string' || token.length > 4096) return json({ error: 'token non valido' }, 400);
      const tokens = ((await this.ctx.storage.get('tokens')) || []).filter((t) => t !== token);
      tokens.push(token);
      await this.ctx.storage.put('tokens', tokens.slice(-10));
      return json({ ok: true, telefoni: Math.min(tokens.length, 10) });
    }
    if (url.pathname === '/api/push/prova' && req.method === 'POST') {
      const n = await this.notifica('ESP32 Lab', 'Notifica di prova: funziona!', true);
      if (n.error) return json(n, 502);
      return json(n);
    }

    if (url.pathname === '/api/tg/invito' && req.method === 'POST') {
      if (!this.env.TG_TOKEN) return json({ error: 'Telegram non configurato sul server (manca il secret TG_TOKEN)' }, 501);
      const me = await (await tgApi(this.env, 'getMe')).json();
      if (!me.ok) return json({ error: 'Token del bot non valido' }, 502);
      const hook = url.origin + '/tg';
      if ((await this.ctx.storage.get('tghook')) !== hook) {
        const r = await (await tgApi(this.env, 'setWebhook', { url: hook, secret_token: await tgSegreto(this.env), allowed_updates: ['message'] })).json();
        if (!r.ok) return json({ error: 'Telegram: ' + (r.description || 'webhook non impostato') }, 502);
        await this.ctx.storage.put('tghook', hook);
      }
      const { nome } = await req.json().catch(() => ({}));
      if (nome) await this.ctx.storage.put('nome', String(nome).slice(0, 40));
      const codice = [...crypto.getRandomValues(new Uint8Array(8))].map((x) => x.toString(16).padStart(2, '0')).join('');
      await this.ctx.storage.put('tginvito', { codice, scade: Date.now() + 7 * 86400000 });
      return json({ link: `https://t.me/${me.result.username}?start=${url.searchParams.get('dev')}-${codice}`, bot: me.result.username, persone: await this.tgChats() });
    }
    // stanza nuova: gli avvisi vanno alle stesse persone di un'altra scheda, di cui si deve conoscere la chiave
    if (url.pathname === '/api/tg/copia' && req.method === 'POST') {
      const da = await req.json().catch(() => ({}));
      if (!HEX.test(da.dev || '') || !HEX.test(da.key || '')) return json({ error: 'codice non valido' }, 400);
      const altre = (await (await interna(this.env.RELAY.get(this.env.RELAY.idFromName(da.dev)), '/tg/elenco', { h: await sha256(da.key) })).json()).persone;
      const persone = [...(await this.tgChats()), ...altre].filter((p, i, t) => t.findIndex((x) => x.chat === p.chat) === i).slice(0, 10);
      await this.ctx.storage.put('tgchats', persone);
      for (const p of altre) await interna(tgIndice(this.env), '/tg/indice', { chat: p.chat, aggiungi: url.searchParams.get('dev') });
      return json({ persone });
    }
    if (url.pathname === '/api/tg/persone') return json({ configurato: !!this.env.TG_TOKEN, persone: await this.tgChats() });
    if (url.pathname === '/api/tg/rimuovi' && req.method === 'POST') {
      const { chat } = await req.json().catch(() => ({}));
      await this.ctx.storage.put('tgchats', (await this.tgChats()).filter((p) => p.chat !== chat));
      await tgApi(this.env, 'sendMessage', { chat_id: chat, text: 'Non riceverai più gli allarmi di questa scheda.' }).catch(() => {});
      return json({ persone: await this.tgChats() });
    }

    // ---- scansioni 3D salvate online (progetto «Scanner 3D»): al massimo 20 per scheda
    if (url.pathname === '/api/scans') return json({ scans: await this.scanIndice() });
    if (url.pathname === '/api/scan' && req.method === 'POST') {
      const testo = await req.text();
      if (testo.length > 4000000) return json({ error: 'scansione troppo grande' }, 413);
      let d;
      try { d = JSON.parse(testo); } catch (e) { return json({ error: 'dati non validi' }, 400); }
      if (!Array.isArray(d.pts) || d.pts.length % 4) return json({ error: 'punti mancanti' }, 400);
      const id = Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
      const CH = 100000;                 // a pezzi: ogni valore dello storage resta piccolo
      const pezzi = Math.ceil(testo.length / CH);
      const scrivi = {};
      for (let i = 0; i < pezzi; i++) scrivi['s:' + id + ':' + i] = testo.slice(i * CH, (i + 1) * CH);
      await this.ctx.storage.put(scrivi);
      const voce = { id, pezzi, name: String(d.name || 'Scansione').slice(0, 60), ts: Date.now(), n: d.pts.length / 4, modo: d.modo === 'oggetto' ? 'oggetto' : 'stanza' };
      const indice = [voce, ...(await this.scanIndice())];
      for (const vecchia of indice.splice(20)) await this.scanCancella(vecchia);
      await this.ctx.storage.put('scans', indice);
      return json({ ok: true, id, scans: indice });
    }
    if (url.pathname === '/api/scan') {
      const voce = (await this.scanIndice()).find((s) => s.id === url.searchParams.get('id'));
      if (!voce) return json({ error: 'scansione non trovata' }, 404);
      const nomi = Array.from({ length: voce.pezzi }, (_, i) => 's:' + voce.id + ':' + i);
      const pezzi = await this.ctx.storage.get(nomi);
      return new Response(nomi.map((n) => pezzi.get(n) || '').join(''), { headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } });
    }
    if (url.pathname === '/api/scan/del' && req.method === 'POST') {
      const { id } = await req.json().catch(() => ({}));
      const indice = await this.scanIndice();
      const voce = indice.find((s) => s.id === id);
      if (voce) { await this.scanCancella(voce); await this.ctx.storage.put('scans', indice.filter((s) => s !== voce)); }
      return json({ ok: true, scans: await this.scanIndice() });
    }

    if (url.pathname === '/api/cucina/foto') return this.archivioLeggi(url.searchParams);
    if (url.pathname === '/api/cucina') {
      if (req.method === 'POST') return this.cucinaAzione(await req.json().catch(() => ({})));
      return json(await this.cucinaStato(Number(url.searchParams.get('da')) || 0));
    }

    if (url.pathname === '/api/stato') return json({ board: this.boards().length > 0, apps: this.ctx.getWebSockets('app').length });
    return json({ error: 'non trovato' }, 404);
  }

  async tgChats() { return (await this.ctx.storage.get('tgchats')) || []; }

  async scanIndice() { return (await this.ctx.storage.get('scans')) || []; }

  async scanCancella(voce) {
    await this.ctx.storage.delete(Array.from({ length: voce.pezzi }, (_, i) => 's:' + voce.id + ':' + i));
  }

  // «veglia»: la scheda a batteria si fa sentire ogni tot minuti; se smette, avviso tutti
  async contatto() {
    const veglia = (await this.ctx.storage.get('veglia')) || 0;
    if (!veglia) return;
    await this.ctx.storage.put('contatto', Date.now());
    if (await this.ctx.storage.get('vegliaAvvisata')) {
      await this.ctx.storage.delete('vegliaAvvisata');
      await this.notifica((await this.luogo()) + ': la scheda è di nuovo collegata', (await this.ctx.storage.get('riepilogo')) || '', true);
    }
    await this.ctx.storage.setAlarm(Date.now() + veglia * 60000);
  }

  async alarm() {
    const veglia = (await this.ctx.storage.get('veglia')) || 0;
    if (!veglia) return;
    const min = Math.round((Date.now() - ((await this.ctx.storage.get('contatto')) || 0)) / 60000);
    const vive = this.vive();
    if (min < veglia || vive.length) {   // collegata adesso: nessun problema
      await this.ctx.storage.setAlarm(Date.now() + Math.max(5, veglia - min) * 60000); return;
    }
    for (const ws of this.boards()) { try { ws.close(1001, 'muta'); } catch (e) { /* */ } }   // collegamenti morti (es. powerbank scarico)
    this.toApps('{"t":"net","board":false}');
    await this.ctx.storage.put('vegliaAvvisata', true);
    await this.notifica((await this.luogo()) + ': la scheda non si fa sentire', `Nessun contatto da ${min} minuti: batteria scarica, scheda spenta o Wi-Fi assente?`, true);
    await this.ctx.storage.setAlarm(Date.now() + 6 * 3600000);     // ripeto ogni 6 ore
  }

  // richieste interne: dal webhook di Telegram (mai da Internet direttamente)
  async interna(path, d) {
    if (path === '/tg/indice') {           // solo nell'oggetto «__telegram__»: chat -> schede
      const k = 'c' + d.chat;
      let devs = [(await this.ctx.storage.get(k)) || []].flat();       // prima era una scheda sola, scritta come testo
      if (d.aggiungi) await this.ctx.storage.put(k, devs = [...devs.filter((x) => x !== d.aggiungi), d.aggiungi].slice(-10));
      if (d.via) { await this.ctx.storage.delete(k); devs = []; }
      return json({ devs });
    }
    if (path === '/tg/elenco') {           // chi riceve gli avvisi, solo per chi conosce la chiave di questa scheda
      return json({ persone: d.h && d.h === await this.ctx.storage.get('key') ? await this.tgChats() : [] });
    }
    if (path === '/tg/unisci') {
      const inv = await this.ctx.storage.get('tginvito');
      if (!inv || inv.codice !== d.codice || inv.scade < Date.now()) return json({ ok: false });
      const persone = (await this.tgChats()).filter((p) => p.chat !== d.chat);
      persone.push({ chat: d.chat, nome: String(d.nome).slice(0, 60) });
      await this.ctx.storage.put('tgchats', persone.slice(-10));
      return json({ ok: true, scheda: (await this.ctx.storage.get('nome')) || 'ESP32 Lab' });
    }
    if (path === '/tg/esci') {
      await this.ctx.storage.put('tgchats', (await this.tgChats()).filter((p) => p.chat !== d.chat));
      return json({ ok: true });
    }
    if (path === '/tg/comando') {
      const luogo = await this.luogo();
      const rispondi = (text) => json({ luogo, text });
      if (!(await this.tgChats()).some((p) => p.chat === d.chat)) return rispondi('Non sei più nell’elenco: chiedi un nuovo invito.');
      const online = this.vive().length > 0;
      if (d.cmd === '/stato') {
        const r = await this.ctx.storage.get('riepilogo');
        return rispondi((online ? 'Scheda collegata.' : 'ATTENZIONE: la scheda non è collegata a Internet.') + (r ? '\n' + r : ''));
      }
      if (!online) return rispondi('La scheda non è collegata a Internet: niente foto adesso.');
      const pausa = ((await this.ctx.storage.get('cucina')) || {}).pausaFino || 0;
      if (pausa > Date.now()) return rispondi('La telecamera è in pausa fino alle ' + oraItalia(pausa) + '.');
      await this.ctx.storage.put('tgfoto', { chats: [d.chat], caption: luogo + ': foto di adesso', ts: Date.now() });
      for (const b of this.boards()) { try { b.send('{"t":"c","c":"foto","v":1}'); } catch (e) { /* */ } }
      return rispondi('Scatto la foto…');
    }
    return json({ error: 'non trovato' }, 404);
  }

  // manda testo (e se c'e' la foto) a tutte le persone collegate su Telegram
  async telegram(title, body, foto) {
    if (!this.env.TG_TOKEN) return 0;
    const persone = await this.tgChats();
    for (const p of persone) await tgApi(this.env, 'sendMessage', { chat_id: p.chat, text: '⚠️ ' + title + (body ? '\n' + body : '') }).catch(() => {});
    if (foto && persone.length) {
      const ts = (await this.ctx.storage.get('imgts')) || 0;
      const att = { chats: persone.map((p) => p.chat), caption: title, ts: Date.now() };
      if (foto === 'ultima' || Date.now() - ts < 20000) await this.tgFoto(att);   // la foto e' gia' arrivata
      else await this.ctx.storage.put('tgfoto', att);              // la mando appena arriva
    }
    return persone.length;
  }

  async tgFoto(att) {
    const img = await this.ctx.storage.get('img');
    if (!img) return;
    for (const chat of att.chats) {
      const f = new FormData();
      f.append('chat_id', String(chat));
      f.append('caption', att.caption);
      f.append('photo', new Blob([img], { type: 'image/jpeg' }), 'cucina.jpg');
      await tgApi(this.env, 'sendPhoto', f).catch(() => {});
    }
  }

  // invia una notifica a tutti i telefoni registrati per questa scheda (al massimo una ogni 15 s)
  async notifica(title, body, forza = false, foto = false) {
    const now = Date.now();
    if (!forza && now - (this.ultimaNotifica || 0) < 15000) return { saltata: true };
    this.ultimaNotifica = now;
    const tg = await this.telegram(title, body, foto);
    const sa = fcmSA(this.env);
    if (!sa) return tg ? { telegram: tg } : { error: 'Notifiche non configurate sul server (manca FCM_SA)' };
    const tokens = (await this.ctx.storage.get('tokens')) || [];
    if (!tokens.length) return tg ? { telegram: tg } : { error: 'Nessun telefono registrato: premi «Attiva notifiche» nell’app' };
    let access;
    try { access = await fcmAccessToken(sa); } catch (e) { return { error: e.message }; }
    const validi = [];
    let inviate = 0;
    for (const token of tokens) {
      const r = await fetch(`https://fcm.googleapis.com/v1/projects/${sa.project_id}/messages:send`, {
        method: 'POST',
        headers: { authorization: 'Bearer ' + access, 'content-type': 'application/json' },
        body: JSON.stringify({ message: { token, notification: { title, body }, android: { priority: 'HIGH', notification: { sound: 'default' } } } }),
      });
      if (r.ok) { inviate++; validi.push(token); continue; }
      const t = await r.text();
      if (!(r.status === 404 || /UNREGISTERED|registration-token-not-registered/.test(t))) validi.push(token);
    }
    if (validi.length !== tokens.length) await this.ctx.storage.put('tokens', validi);
    return { inviate, telefoni: validi.length, telegram: tg };
  }

  // guarda l'ultima foto con un modello AI e manda il risultato alla scheda (comando «visione»)
  async visione(ws) {
    const manda = (v) => { try { ws.send(JSON.stringify({ t: 'c', c: 'visione', v })); } catch (e) { /* */ } };
    if (!this.env.AI) return manda({ errore: 'Workers AI non è collegato al Worker' });
    const ora = Date.now();
    if (ora - (this.visioneUltima || 0) < 3000) return manda({ errore: 'troppo presto: aspetta qualche secondo' });
    this.visioneUltima = ora;
    const giorno = new Date().toISOString().slice(0, 10);
    const conto = (await this.ctx.storage.get('visioneGiorno')) || { g: giorno, n: 0 };
    if (conto.g !== giorno) { conto.g = giorno; conto.n = 0; }
    if (conto.n >= VISIONE_MAX_GIORNO) return manda({ errore: 'raggiunto il massimo di ' + VISIONE_MAX_GIORNO + ' foto al giorno' });
    const ts = (await this.ctx.storage.get('imgts')) || 0;
    const img = await this.ctx.storage.get('img');
    if (!img || ora - ts > 20000) return manda({ errore: 'la foto non è arrivata' });
    conto.n++;
    await this.ctx.storage.put('visioneGiorno', conto);
    const { v, errore } = await this.chiediVisione(img, VISIONE_MODELLI, VISIONE_DOMANDA, leggiVisione, 900);
    if (!v) return manda({ errore: 'l’AI non ha risposto (' + errore + ')' });
    v.ora = new Date().toLocaleTimeString('it-IT', { timeZone: 'Europe/Rome' });
    v.oggi = conto.n;
    manda(v);
  }

  // prova i modelli in ordine finche' uno da' una risposta leggibile: { v } oppure { errore }
  async chiediVisione(img, modelli, domanda, leggi, max) {
    const messages = [{ role: 'user', content: [{ type: 'text', text: domanda },
      { type: 'image_url', image_url: { url: 'data:image/jpeg;base64,' + base64(img) } }] }];
    let errore = '';
    for (const modello of modelli) {
      try {
        // inkling conta anche il ragionamento nascosto: gli serve piu' spazio
        const extra = modello.includes('inkling') ? { reasoning_effort: 'none', max_tokens: 2500 }
          : modello.includes('gemma') ? { max_completion_tokens: max, chat_template_kwargs: { enable_thinking: false } } : { max_tokens: max };
        const v = leggi(testoRisposta(await this.env.AI.run(modello, { messages, temperature: 0.1, ...extra })));
        if (v) return { v, errore: '' };
        errore = 'risposta non valida';
      } catch (e) { errore = String(e && e.message || e).slice(0, 160); }
    }
    return { v: null, errore };
  }

  // ---- «Occhio» (app nel repository occhio; /cucina/ porta la'): le regole degli avvisi sono in cucina.js
  // nome del posto per i messaggi; i progetti con la «veglia» fatti per la cucina non hanno impostazioni
  async luogo() {
    const cfg = await this.ctx.storage.get('cucinaCfg');
    return cfg ? cucina.nome(cucina.pulisciCfg(cfg)) : 'Cucina';
  }

  async cucinaLeggi() {
    const m = await this.ctx.storage.get(['cucina', 'cucinaCfg', 'cucinaEventi']);
    return { st: m.get('cucina') || {}, cfg: cucina.pulisciCfg(m.get('cucinaCfg')), eventi: m.get('cucinaEventi') || [] };
  }

  // salva stato ed eventi, aggiorna il riepilogo per /stato e fa ricaricare le app aperte
  async cucinaScrivi({ st, cfg, eventi }, nuovi = []) {
    const ora = Date.now();
    await this.ctx.storage.put({
      cucina: st, cucinaCfg: cfg,
      cucinaEventi: [...nuovi.map((testo) => ({ ts: ora, testo })).reverse(), ...eventi].slice(0, 500),
      riepilogo: cucina.nome(cfg) + ': ' + cucina.riassunto(st, cfg, ora).testo + (st.v && st.v.scena ? '\n' + st.v.scena : '') + (st.ts ? '\nUltimo controllo: ' + oraItalia(st.ts) : ''),
    });
    this.toApps('{"t":"cucina"}');
  }

  // gli eventi vanno all'app una pagina alla volta, a partire da «da»
  async cucinaStato(da = 0) {
    const { st, cfg, eventi } = await this.cucinaLeggi();
    const PAGINA = 10;
    const ultima = Math.max(0, Math.ceil(eventi.length / PAGINA) - 1);
    const inizio = Math.min(Math.max(0, Math.floor(da / PAGINA)), ultima) * PAGINA;
    const ora = Date.now();
    const giorno = new Date(ora).toISOString().slice(0, 10);
    return { ora, online: this.vive().length > 0, cfg, eventi: eventi.slice(inizio, inizio + PAGINA), da: inizio, quanti: eventi.length, perPagina: PAGINA, riassunto: cucina.riassunto(st, cfg, ora),
      visto: st.v || null, ts: st.ts || 0, persona: st.persona || 0, dentro: st.dentro || 0, presenza: cucina.presenza(st, ora),
      pausaFino: st.pausaFino > ora ? st.pausaFino : 0, sospetto: st.pericolo ? st.tipo : '', luci: !!st.luci, lampade: (st.lampade || []).length, oggi: st.giorno === giorno ? st.oggi : 0,
      imgts: (await this.ctx.storage.get('imgts')) || 0, ver: st.ver || 0, archivio: await this.archivioConti() };
  }

  // ---- archivio delle foto analizzate (tabella SQLite; i totali a parte, per non rileggere tutto ogni volta)
  archivioSql(q, ...v) {
    if (!this.archivioPronto) {
      this.ctx.storage.sql.exec('CREATE TABLE IF NOT EXISTS foto (ts INTEGER PRIMARY KEY, imp INTEGER, byte INTEGER, testo TEXT, img BLOB)');
      this.ctx.storage.sql.exec('CREATE INDEX IF NOT EXISTS foto_imp ON foto (imp, ts)');
      // aggiunta dopo: nelle tabelle gia' create manca
      if (!this.ctx.storage.sql.exec('PRAGMA table_info(foto)').toArray().some((c) => c.name === 'persone')) this.ctx.storage.sql.exec('ALTER TABLE foto ADD COLUMN persone INTEGER');
      this.archivioPronto = true;
    }
    return this.ctx.storage.sql.exec(q, ...v).toArray();
  }

  async archivioConti() { return (await this.ctx.storage.get('fotoConti')) || { n: 0, byte: 0, imp: 0 }; }

  archivioTogli(conti, righe) {
    for (const r of righe) {
      this.archivioSql('DELETE FROM foto WHERE ts = ?', r.ts);
      conti.n--; conti.byte -= r.byte;
      if (r.imp) conti.imp -= r.byte;
    }
  }

  archivioMax(cfg) { return cfg.spazio * 1e6; }

  // via le foto troppo vecchie, poi le piu' vecchie finche' si sta nello spazio: prima quelle normali,
  // quelle importanti (con un avviso) solo se da sole occupano piu' di meta'
  archivioSfoltisci(conti, cfg) {
    this.archivioTogli(conti, this.archivioSql('SELECT ts, imp, byte FROM foto WHERE ts < ?', Date.now() - cucina.GIORNI_FOTO * 86400000));
    const max = this.archivioMax(cfg);
    while (max && conti.byte > max && conti.n > 0) {
      const primaImp = conti.imp > max / 2 || conti.imp >= conti.byte ? 1 : 0;
      const righe = this.archivioSql('SELECT ts, imp, byte FROM foto WHERE imp = ? ORDER BY ts LIMIT 1', primaImp);
      if (!righe.length) break;
      this.archivioTogli(conti, righe);
    }
  }

  async archivioSalva(img, ts, testo, imp, persone, cfg) {
    if (!cfg.spazio) return;
    const conti = await this.archivioConti();
    if (this.archivioSql('SELECT ts FROM foto WHERE ts = ?', ts).length) return;
    const byte = img.byteLength;
    this.archivioSql('INSERT INTO foto (ts, imp, byte, testo, img, persone) VALUES (?, ?, ?, ?, ?, ?)', ts, imp ? 1 : 0, byte, testo, img, persone);
    conti.n++; conti.byte += byte;
    if (imp) conti.imp += byte;
    this.archivioSfoltisci(conti, cfg);
    await this.ctx.storage.put('fotoConti', conti);
  }

  // ?ts= una foto (JPEG); altrimenti l'elenco, dalla piu' recente: ?prima=ts&imp=1&persone=1
  archivioLeggi(q) {
    if (q.has('ts')) {
      const [r] = this.archivioSql('SELECT img FROM foto WHERE ts = ?', Number(q.get('ts')) || 0);
      if (!r) return json({ error: 'foto non trovata' }, 404);
      return new Response(r.img, { headers: { 'content-type': 'image/jpeg', 'cache-control': 'private, max-age=86400' } });
    }
    const prima = Number(q.get('prima')) || Number.MAX_SAFE_INTEGER;
    const quali = q.get('imp') === '1' ? 'imp = 1 AND' : q.get('persone') === '1' ? 'persone > 0 AND' : '';
    const foto = this.archivioSql(`SELECT ts, imp, testo, persone FROM foto WHERE ${quali} ts < ? ORDER BY ts DESC LIMIT 25`, prima);
    return json({ foto: foto.slice(0, 24), altre: foto.length > 24 });
  }

  // ---- video in diretta: la scheda manda fotogrammi (byte «V» + JPEG) che passano solo a chi guarda, senza salvarli
  spettatori(tranne) {
    return this.ctx.getWebSockets('app').filter((ws) => ws !== tranne && ws.readyState === 1 && ((ws.deserializeAttachment() || {}).video || 0) > Date.now());
  }

  async cucinaVideo(ws, acceso) {
    const { st, cfg } = await this.cucinaLeggi();
    const ora = Date.now();
    const no = !acceso ? '' : !this.vive().length ? 'La scheda non è collegata' : st.pausaFino > ora ? 'La telecamera è in pausa' : '';
    const fino = acceso && !no ? ora + cucina.VIDEO * 1000 : 0;
    ws.serializeAttachment({ ...ws.deserializeAttachment(), video: fino });
    ws.send(JSON.stringify({ t: 'video', secondi: fino ? cucina.VIDEO : 0, errore: no || undefined }));
    if (!no) this.cucinaVideoOrdine(st, cfg);
  }

  cucinaVideoOrdine(st, cfg, tranne) {
    if (this.fv) console.log(JSON.stringify({ ev: 'video', fotogrammi: this.fv.n, kB: Math.round(this.fv.byte / 1000), secondi: Math.round((Date.now() - this.fv.da) / 1000) }));
    this.fv = null;
    const fino = Math.max(0, ...this.spettatori(tranne).map((ws) => ws.deserializeAttachment().video));
    this.cucinaManda(st, cfg, { video: fino ? Math.ceil((fino - Date.now()) / 1000) : 0 });
  }

  // quello che la scheda deve sapere per decidere quando mandare una foto
  cucinaOrdini(st, cfg, extra) {
    const ora = Date.now();
    const giorno = new Date(ora).toISOString().slice(0, 10);
    const oggi = st.giorno === giorno ? st.oggi : 0;
    return JSON.stringify({ t: 'c', c: 'cucina', v: { sempre: cucina.sempre(st, cfg), risparmia: oggi >= cfg.massimo || cucina.soloFissi(st), lampade: (cfg.fuoco && st.lampade) || [],
      pausa: Math.max(0, Math.ceil(((st.pausaFino || 0) - ora) / 1000)), ...extra } });
  }

  cucinaManda(st, cfg, extra) {
    const m = this.cucinaOrdini(st, cfg, extra);
    for (const b of this.boards()) { try { b.send(m); } catch (e) { /* */ } }
  }

  // la scheda si presenta (accensione o ricollegamento)
  async cucinaCiao(avvio, ver) {
    const d = await this.cucinaLeggi();
    d.st.ver = ver;
    await this.ctx.storage.put('veglia', cucina.VEGLIA);
    await this.cucinaScrivi(d, avvio ? [Object.hasOwn(cucina.PARTENZE, avvio) ? cucina.PARTENZE[avvio] : 'Scheda accesa'] : []);
    await this.contatto();
    if (this.spettatori().length) this.cucinaVideoOrdine(d.st, d.cfg);   // si e' ricollegata durante un video: riprende
    else this.cucinaManda(d.st, d.cfg);
  }

  async cucinaGuarda(ws, { luci, coperta } = {}) {
    const inizio = Date.now();
    const rispondi = (st, cfg, extra) => { try { ws.send(this.cucinaOrdini(st, cfg, extra)); } catch (e) { /* */ } };
    let d = await this.cucinaLeggi();
    if (d.st.pausaFino > inizio) return rispondi(d.st, d.cfg, { fatto: true });
    if (inizio - (this.visioneUltima || 0) < 3000) return rispondi(d.st, d.cfg, { fatto: true, errore: 'troppo presto' });
    this.visioneUltima = inizio;
    const { img, ts } = await this.ultimaFoto();
    let v = null;
    let errore = '';
    let pareri;                          // incendio/fumo secondo SCOUT e GEMMA, per il registro
    if (!this.env.AI) errore = 'Workers AI non è collegato al Worker';
    else if (!img || inizio - ts > 20000) errore = 'la foto non è arrivata';
    else {
      const chiedi = (modelli) => this.chiediVisione(img, modelli, cucina.domanda(d.cfg.luogo, coperta, d.cfg.fuoco), cucina.leggi, 400);
      if (d.st.pericolo) {               // per confermare un pericolo servono due pareri
        const [a, b] = await Promise.all([chiedi([cucina.SCOUT]), chiedi([cucina.GEMMA])]);
        v = cucina.accordo(a.v, b.v, coperta);
        errore = v ? '' : a.errore || b.errore;
        pareri = [a, b].map((x) => (x.v ? x.v.incendio + '/' + x.v.fumo : 'errore')).join(' ');
      } else ({ v, errore } = await chiedi([cucina.GEMMA, cucina.SCOUT]));
    }
    // rileggo: mentre l'AI guardava possono essere cambiate impostazioni o pausa
    d = await this.cucinaLeggi();
    const ora = Date.now();
    const r = v ? cucina.valuta(d.st, v, d.cfg, ora) : cucina.errore(d.st, errore, ora, d.cfg);
    const giorno = new Date(ora).toISOString().slice(0, 10);
    r.st.oggi = (r.st.giorno === giorno ? r.st.oggi || 0 : 0) + 1;
    r.st.giorno = giorno;
    r.st.luci = cucina.accese(luci) ? luci : '';
    if (v) await this.archivioSalva(img, ts, v.scena, r.avvisi.length || r.st.pericolo || v.insolito, v.persone, d.cfg);
    // per capire se funziona: solo numeri, non la descrizione di quello che si vede
    console.log(JSON.stringify({ ev: 'vista', persone: v ? v.persone : null, terra: v?.terra, fumo: v?.fumo, incendio: v?.incendio, pareri, coperta: coperta ? 1 : undefined, allarme: r.st.pericoloOk ? r.st.tipo : r.st.pericolo ? 'forse ' + r.st.tipo : undefined, visibile: v?.visibile, ms: ora - inizio, oggi: r.st.oggi, errore: v ? undefined : errore }));
    await this.cucinaScrivi({ ...d, st: r.st }, r.eventi);
    rispondi(r.st, d.cfg, { fatto: true, guarda: !!r.conferma, ...(v ? { persone: v.persone } : { errore }) });
    for (const a of r.avvisi) await this.notifica(a.titolo, a.testo, true, v ? 'ultima' : false);
    await this.contatto();
  }

  async cucinaAzione({ azione, v }) {
    const ora = Date.now();
    const d = await this.cucinaLeggi();
    if (azione === 'prova') return json(await this.notifica(cucina.nome(d.cfg) + ': prova', 'Gli avvisi funzionano. Sotto trovi l’ultima foto.', true, 'ultima'));
    if (azione === 'guarda') {
      if (!this.vive().length) return json({ error: 'La scheda non è collegata' }, 409);
      if (d.st.pausaFino > ora) return json({ error: 'La telecamera è in pausa' }, 409);
      this.cucinaManda(d.st, d.cfg, { guarda: true });
      return json(await this.cucinaStato());
    }
    if (azione === 'cfg') {
      const cfg = cucina.pulisciCfg(d.cfg, v);
      if (cfg.spazio !== d.cfg.spazio) {
        const conti = await this.archivioConti();
        this.archivioSfoltisci(conti, cfg);
        await this.ctx.storage.put('fotoConti', conti);
      }
      await this.cucinaScrivi({ ...d, cfg });
    } else if (azione === 'cancella') {              // v: l'ora di una foto, oppure «tutte»
      const conti = await this.archivioConti();
      if (v === 'tutte') { this.archivioSql('DELETE FROM foto'); Object.assign(conti, { n: 0, byte: 0, imp: 0 }); }
      else this.archivioTogli(conti, this.archivioSql('SELECT ts, imp, byte FROM foto WHERE ts = ?', Number(v) || 0));
      await this.ctx.storage.put('fotoConti', conti);
      return json(await this.cucinaStato());
    } else if (azione === 'lampada') {               // «e' solo una luce»: copre la macchia dell'ultima foto; v: 0 = dimentica tutte
      if (v === 0) await this.cucinaScrivi({ ...d, st: { ...d.st, lampade: [] } }, ['Luci imparate: dimenticate']);
      else if ((d.st.ver || 0) < 14) return json({ error: 'Serve la versione nuova del programma: reinstallalo dalla sezione «Scheda»' }, 409);
      else if (!d.st.luci || ora - d.st.ts > 5 * 60000) return json({ error: 'Nell’ultima foto non c’è una luce forte: accendila, premi «Guarda adesso» e riprova' }, 409);
      else await this.cucinaScrivi({ ...d, st: cucina.lampada(d.st, d.st.luci) }, ['Luce imparata: da ora non fa scattare l’allarme']);
    } else if (azione === 'pausa') {
      const min = Math.max(0, Math.min(720, Math.round(Number(v) || 0)));
      const st = cucina.pausa(d.st, min ? ora + min * 60000 : 0, ora);
      await this.cucinaScrivi({ ...d, st }, [min ? 'In pausa fino alle ' + oraItalia(st.pausaFino) : 'Pausa finita']);
    } else return json({ error: 'azione sconosciuta' }, 400);
    const dopo = await this.cucinaLeggi();
    this.cucinaManda(dopo.st, dopo.cfg);
    return json(await this.cucinaStato());
  }

  async ultimaFoto() {
    const m = await this.ctx.storage.get(['img', 'imgts']);
    return { img: m.get('img'), ts: m.get('imgts') || 0 };
  }

  // schede che si sono fatte sentire da poco: ogni scheda manda un ping ogni 20 s, ma se le manca
  // la corrente di colpo il collegamento puo' risultare aperto ancora a lungo
  vive() {
    return this.boards().filter((ws) => {
      const ping = this.ctx.getWebSocketAutoResponseTimestamp(ws);
      const att = ws.deserializeAttachment();
      const t = Math.max(ping ? ping.getTime() : 0, (att && att.t) || 0);
      return !t || Date.now() - t < 120000;
    });
  }

  boards() {
    return this.ctx.getWebSockets('board').filter((ws) => ws.readyState === 1);
  }

  // nel registro di Cloudflare: perche' la scheda e' caduta, segnale, memoria, errori del video (niente rete, IP o MAC)
  diario(msg) {
    if (!/"(info|netlog|log)"/.test(msg)) return;
    for (const riga of msg.split('\n')) {
      let m;
      try { m = JSON.parse(riga); } catch (e) { continue; }
      if (m.t === 'info') console.log(JSON.stringify({ ev: 'scheda_info', ver: m.ver, app: m.id, mem: m.mem, rssi: m.rssi, diario: m.netlog }));
      else if (m.t === 'netlog') console.log(JSON.stringify({ ev: 'scheda_diario', v: m.v }));
      else if (m.t === 'log' && /^(Sensore|Video|Invio|Foto non|Analisi non|Errore)/.test(String(m.m ?? m.v ?? ''))) console.log(JSON.stringify({ ev: 'scheda_log', v: String(m.m ?? m.v).slice(0, 300) }));
    }
  }

  toApps(s) {
    for (const ws of this.ctx.getWebSockets('app')) { try { ws.send(s); } catch (e) { /* */ } }
  }

  async webSocketMessage(ws, msg) {
    const [role] = this.ctx.getTags(ws);
    if (role === 'board') {
      ws.serializeAttachment({ t: Date.now() });     // si e' fatta sentire (vedi vive())
      if (typeof msg !== 'string') {                 // foto JPEG inviata dalla scheda
        if (msg.byteLength > 1500000) return;
        if (new Uint8Array(msg, 0, 1)[0] === 0x56) {   // «V»: fotogramma del video
          this.fv = this.fv || { n: 0, byte: 0, da: Date.now() };
          this.fv.n++; this.fv.byte += msg.byteLength;
          for (const a of this.spettatori()) { try { a.send(msg); } catch (e) { /* */ } }
          return;
        }
        const ts = Date.now();
        await this.ctx.storage.put({ img: msg, imgts: ts });
        this.toApps(JSON.stringify({ t: 'img', ts }));
        const att = await this.ctx.storage.get('tgfoto');
        if (att) {
          await this.ctx.storage.delete('tgfoto');
          if (ts - att.ts < 30000) await this.tgFoto(att);
        }
        return;
      }
      if (msg.includes('"vedi"')) {               // la scheda chiede di guardare la foto appena mandata
        let m = {};
        try { m = JSON.parse(msg); } catch (e) { /* */ }
        if (m.t === 'vedi') { this.ctx.waitUntil(m.modo === 'cucina' ? this.cucinaGuarda(ws, m) : this.visione(ws)); return; }
      }
      if (msg.includes('"cucina"')) {             // «Occhio» si presenta
        let m = {};
        try { m = JSON.parse(msg); } catch (e) { /* */ }
        if (m.t === 'cucina') { await this.cucinaCiao(m.avvio, Number(m.ver) || 1); return; }
      }
      this.toApps(msg);
      this.diario(msg);
      if (msg.includes('notify') || msg.includes('"riepilogo"') || msg.includes('"veglia"')) {
        for (const riga of msg.split('\n')) {
          try {
            const m = JSON.parse(riga);
            if (m.t === 'notify') await this.notifica(String(m.title || 'ESP32 Lab').slice(0, 80), String(m.body || '').slice(0, 300), false, !!m.foto);
            else if (m.t === 'k' && m.k === 'riepilogo') { await this.ctx.storage.put('riepilogo', String(m.v).slice(0, 500)); await this.contatto(); }
            else if (m.t === 'k' && m.k === 'veglia') { await this.ctx.storage.put('veglia', Math.max(0, Number(m.v) || 0)); await this.contatto(); }
          } catch (e) { /* riga non JSON */ }
        }
      }
      return;
    }
    if (typeof msg !== 'string') return;
    if (msg.includes('"video"')) {                // un'app accende o spegne il video in diretta
      let m = {};
      try { m = JSON.parse(msg); } catch (e) { /* */ }
      if (m.t === 'video') { await this.cucinaVideo(ws, !!m.v); return; }
    }
    const boards = this.boards();
    if (!boards.length) { ws.send('{"t":"net","board":false}'); return; }
    for (const b of boards) { try { b.send(msg); } catch (e) { /* */ } }
  }

  async webSocketClose(ws, code) {
    const [role] = this.ctx.getTags(ws);
    if (role === 'app' && ((ws.deserializeAttachment() || {}).video || 0) > Date.now()) {   // chi guardava ha chiuso l'app
      const { st, cfg } = await this.cucinaLeggi();
      this.cucinaVideoOrdine(st, cfg, ws);
    }
    if (role === 'board') console.log(JSON.stringify({ ev: 'scheda_scollegata', codice: code }));
    try { ws.close(code === 1005 ? 1000 : code, 'chiuso'); } catch (e) { /* */ }
    if (role === 'board' && !this.boards().length) this.toApps('{"t":"net","board":false}');
  }

  async webSocketError(ws) {
    await this.webSocketClose(ws, 1011);
  }
}
