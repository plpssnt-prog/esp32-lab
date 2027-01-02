// Il ponte con Cloudflare e Telegram finti: piu' schede per la stessa persona.
import test from 'node:test';
import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';

registerHooks({
  resolve: (s, c, n) => (s === 'cloudflare:workers' ? { url: 'data:text/javascript,export class DurableObject{constructor(c,e){this.ctx=c;this.env=e}}', shortCircuit: true } : n(s, c)),
});
globalThis.WebSocketRequestResponsePair = class {};
const { default: worker, Relay } = await import('../src/index.js');

function mondo() {
  const inviati = [];
  globalThis.fetch = async (u, o) => {
    const metodo = String(u).split('/').pop();
    if (metodo === 'sendMessage') inviati.push(JSON.parse(o.body));
    return Response.json({ ok: true, result: { username: 'bot' } });
  };
  const oggetti = new Map();
  const env = { TG_TOKEN: 'x', RELAY: { idFromName: (n) => n, get: (n) => {
    if (!oggetti.has(n)) {
      const m = new Map();
      const storage = { get: async (k) => (Array.isArray(k) ? new Map(k.filter((x) => m.has(x)).map((x) => [x, m.get(x)])) : m.get(k)),
        put: async (k, v) => { if (typeof k === 'string') m.set(k, v); else for (const [a, b] of Object.entries(k)) m.set(a, b); }, delete: async (k) => m.delete(k), setAlarm: async () => {}, sql: {} };
      oggetti.set(n, Object.assign(new Relay({ storage, getWebSockets: () => [], setWebSocketAutoResponse() {} }, env), { m }));
    }
    const o = oggetti.get(n);
    return { fetch: (r) => o.fetch(r) };
  } } };
  return { env, inviati, oggetti };
}
const A = { dev: 'a'.repeat(12), key: '1'.repeat(32) };
const B = { dev: 'b'.repeat(12), key: '2'.repeat(32) };
const api = (env, s, path, dati) => worker.fetch(new Request(`https://x.dev/api/${path}?dev=${s.dev}&key=${s.key}`, { method: 'POST', body: JSON.stringify(dati) }), env).then((r) => r.json());

async function scrive(w, text) {
  const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('tg:x'));
  const segreto = [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, '0')).join('').slice(0, 32);
  w.inviati.length = 0;
  await worker.fetch(new Request('https://x.dev/tg', { method: 'POST', headers: { 'x-telegram-bot-api-secret-token': segreto }, body: JSON.stringify({ message: { chat: { id: 7 }, from: { first_name: 'P' }, text } }) }), w.env);
  return w.inviati.map((m) => m.text).join('|');
}

test('una persona segue piu\' stanze: inviti, comandi e stop', async () => {
  const w = mondo();
  for (const s of [A, B]) {
    const { link } = await api(w.env, s, 'tg/invito', { nome: 'Occhio' });
    assert.match(await scrive(w, '/start ' + link.split('start=')[1]), /Ciao P/);
  }
  w.oggetti.get(A.dev).m.set('cucinaCfg', { luogo: 'Cucina' }); w.oggetti.get(B.dev).m.set('cucinaCfg', { luogo: 'Garage' });
  const stato = await scrive(w, '/stato');
  assert.match(stato, /Cucina: /); assert.match(stato, /Garage: /);
  await scrive(w, '/stop');
  assert.match(await scrive(w, '/stato'), /link di invito/);
  assert.deepEqual(w.oggetti.get(B.dev).m.get('tgchats'), []);
});

test('chi era gia\' collegato a una scheda sola resta collegato', async () => {
  const w = mondo();
  const { link } = await api(w.env, A, 'tg/invito', {});
  await scrive(w, '/start ' + link.split('start=')[1]);
  w.oggetti.get('__telegram__').m.set('c7', A.dev);                       // com'era scritto prima
  assert.match(await scrive(w, '/stato'), /^ATTENZIONE/);
});

test('copia delle persone in una stanza nuova, solo con la chiave giusta', async () => {
  const w = mondo();
  const { link } = await api(w.env, A, 'tg/invito', {});
  await scrive(w, '/start ' + link.split('start=')[1]);
  assert.deepEqual((await api(w.env, B, 'tg/copia', { dev: A.dev, key: '9'.repeat(32) })).persone, []);
  assert.equal((await api(w.env, B, 'tg/copia', A)).persone.length, 1);
  assert.equal((await api(w.env, B, 'tg/copia', A)).persone.length, 1);   // due volte: niente doppioni
  assert.deepEqual(w.oggetti.get('__telegram__').m.get('c7'), [A.dev, B.dev]);
});
