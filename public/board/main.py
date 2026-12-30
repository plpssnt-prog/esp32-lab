# ESP32 Lab - runtime della scheda (main.py)
# Si installa una volta sola dalla pagina "Scheda" della PWA.
# Avvia il Bluetooth (BLE), ascolta i comandi della PWA via BLE o USB
# ed esegue il progetto caricato (app.py).
# Avvio sicuro: tieni premuto BOOT subito dopo il reset per saltare il runtime.

import sys, gc, os, json, time, machine, binascii
import asyncio

VER = '1.9.5'
CFG = 'lab.json'
NUS = '6E400001-B5A3-F393-E0A9-E50E24DCCA9E'
NUS_TX = '6E400003-B5A3-F393-E0A9-E50E24DCCA9E'
NUS_RX = '6E400002-B5A3-F393-E0A9-E50E24DCCA9E'


def _load():
    try:
        with open(CFG) as f:
            return json.load(f)
    except Exception:
        return {}


def _save(c):
    with open(CFG, 'w') as f:
        json.dump(c, f)


def _unq(s):
    s = s.replace('+', ' ')
    out = bytearray()
    i = 0
    b = s.encode()
    while i < len(b):
        if b[i] == 37 and i + 3 <= len(b):
            try:
                out.append(int(b[i + 1:i + 3], 16))
                i += 3
                continue
            except ValueError:
                pass
        out.append(b[i])
        i += 1
    return out.decode()


class BLEUart:
    def __init__(self, name):
        import bluetooth
        self.ble = bluetooth.BLE()
        self.ble.active(True)
        try:
            self.ble.config(gap_name=name)
            self.ble.config(mtu=247)
        except Exception:
            pass
        U = bluetooth.UUID
        svc = (U(NUS), (
            (U(NUS_TX), bluetooth.FLAG_READ | bluetooth.FLAG_NOTIFY),
            (U(NUS_RX), bluetooth.FLAG_WRITE | bluetooth.FLAG_WRITE_NO_RESPONSE),
        ))
        ((self.tx, self.rx),) = self.ble.gatts_register_services((svc,))
        self.ble.gatts_set_buffer(self.rx, 512, True)
        self.name = name
        self.conns = {}
        self.buf = b''
        self.pending = []
        self.ble.irq(self._irq)
        self.adv()

    def adv(self):
        n = self.name.encode()[:26]
        self.ble.gap_advertise(100000, adv_data=bytes((2, 1, 6, len(n) + 1, 9)) + n)

    def _irq(self, ev, data):
        if ev == 1:  # connessione
            self.conns[data[0]] = 23
            try:
                self.ble.gattc_exchange_mtu(data[0])
            except Exception:
                pass
        elif ev == 2:  # disconnessione
            self.conns.pop(data[0], None)
            self.buf = b''
            self.adv()
        elif ev == 3:  # scrittura dalla PWA
            if data[1] == self.rx:
                self.buf += self.ble.gatts_read(self.rx)
                while b'\n' in self.buf:
                    line, self.buf = self.buf.split(b'\n', 1)
                    self.pending.append(line)
        elif ev == 21:  # MTU negoziato
            self.conns[data[0]] = data[1]

    def mtu(self):
        return max(self.conns.values()) if self.conns else 23

    def send(self, b):
        for c, m in list(self.conns.items()):
            n = max(20, m - 3)
            for i in range(0, len(b), n):
                for _ in range(30):
                    try:
                        self.ble.gatts_notify(c, self.tx, b[i:i + n])
                        break
                    except OSError:
                        time.sleep_ms(5)


async def reply(w, body, ctype='text/html; charset=utf-8', status='200 OK'):
    """Risposta HTTP semplice (per i progetti Wi-Fi)."""
    if isinstance(body, str):
        body = body.encode()
    w.write(('HTTP/1.0 %s\r\nContent-Type: %s\r\nContent-Length: %d\r\n'
             'Cache-Control: no-store\r\nAccess-Control-Allow-Origin: *\r\n\r\n'
             % (status, ctype, len(body))).encode())
    w.write(body)
    await w.drain()


class Lab:
    def __init__(self):
        self.cfg = _load()
        self.name = self.cfg.get('name') or 'ESP32-Lab'
        self.handlers = {}
        self.task = None
        self.server = None
        self.ip = None
        self.usb = False
        self.ws_ok = False          # collegata al ponte Internet (Worker Cloudflare)
        self.net_q = []             # messaggi in uscita verso Internet: (opcode, dati)
        self.cloud_task = None
        self._wifi_busy = False     # un solo tentativo di collegamento Wi-Fi alla volta
        self._rx_ms = 0             # ultimo messaggio ricevuto dal ponte Internet
        self._sessione_ok = False
        self._lettore = None
        self._ws_morto = False
        self.netlog = []            # diario dei collegamenti a Internet (per la pagina Scheda)
        self._fase = 'avvio'
        self._fase_t = 0
        self._t_su = 0
        self._guardia = None
        self.running = False
        self.ble = None
        self.reply = reply
        # Il Wi-Fi si accende PRIMA del Bluetooth: sulle ESP32 senza PSRAM (DevKit classiche)
        # la RAM interna e' poca e, se il Bluetooth la prende per primo, il Wi-Fi non parte
        # ("WiFi Out of Memory").
        if self.cfg.get('ssid'):
            self._wifi_on()
        # ESP32 classica (senza PSRAM) come scheda aggiuntiva del sensore Wi-Fi: niente Bluetooth,
        # serve tutta la memoria per Wi-Fi, CSI ed ESP-NOW. Si comanda via USB; caricando un
        # altro progetto il Bluetooth torna.
        if sys.implementation._machine.endswith('with ESP32') and self.cfg.get('app_id') == 'wifi_csi_nodo':
            print('Bluetooth spento: scheda aggiuntiva del sensore Wi-Fi (usa il cavo USB)')
            return
        try:
            self.ble = BLEUart(self.name)
        except Exception as e:
            print('BLE non disponibile:', e)

    # ---------- API per i progetti ----------
    def on(self, name, fn):
        """Registra la funzione chiamata quando la PWA invia il comando 'name'."""
        self.handlers[name] = fn

    def send(self, key, value):
        """Invia un valore alla PWA (aggiorna il widget collegato a 'key')."""
        self._out({'t': 'k', 'k': key, 'v': value})

    def log(self, *a):
        m = ' '.join(str(x) for x in a)
        if not self.usb:
            print(m)
        self._out({'t': 'log', 'm': m})

    def notifica(self, titolo, testo=''):
        """Notifica sul telefono (app Android ESP32 Lab), anche con l'app chiusa. Serve Internet attivo."""
        if not self.ws_ok:
            return False
        s = json.dumps({'t': 'notify', 'title': str(titolo)[:80], 'body': str(testo)[:300]})
        self.net_q.append((1, s.encode()))
        return True

    def foto(self, jpeg):
        """Invia una foto JPEG al ponte Internet (la vedi nella PWA anche fuori casa)."""
        if not self.ws_ok or not jpeg:
            return False
        self.net_q = [m for m in self.net_q if m[0] != 2]   # tengo solo la foto piu' recente
        self.net_q.append((2, bytes(jpeg)))
        return True

    def _wifi_on(self):
        import network
        w = network.WLAN(network.STA_IF)
        for _ in range(2):
            try:
                w.active(True)
                return w
            except OSError as e:
                print('Wi-Fi:', e)
                gc.collect()
        return None

    async def wifi(self, timeout=15):
        """Collega il Wi-Fi salvato e restituisce l'IP (o None)."""
        if self.ip:
            return self.ip
        # un altro task (avvio, ponte Internet, progetto) sta gia' collegando:
        # aspetto quello invece di ricominciare da capo con un nuovo connect()
        if self._wifi_busy:
            while self._wifi_busy:
                await asyncio.sleep_ms(200)
            return self.ip
        self._wifi_busy = True
        try:
            return await self._wifi_collega(timeout)
        finally:
            self._wifi_busy = False

    async def _wifi_collega(self, timeout):
        t0 = time.ticks_ms()
        ssid = self.cfg.get('ssid')
        if not ssid:
            self.log('Wi-Fi non configurato: impostalo nella pagina Scheda della PWA')
            return None
        w = self._wifi_on()
        if w is None:
            self.log('Wi-Fi: memoria insufficiente per accenderlo (scheda senza PSRAM?). Riavvia la scheda; se si ripete aggiorna firmware e runtime')
            return None
        import network
        # dopo un riavvio software il Wi-Fi puo' essere gia' in collegamento: aspetto un po'
        for _ in range(20):
            if w.isconnected() or w.status() != network.STAT_CONNECTING:
                break
            await asyncio.sleep_ms(250)
        if not w.isconnected():
            try:
                w.connect(ssid, self.cfg.get('pw', ''))
            except OSError:
                pass
            for _ in range(timeout * 4):
                if w.isconnected():
                    break
                await asyncio.sleep_ms(250)
        if w.isconnected():
            self._nlog('Wi-Fi collegato in %.1f s, segnale %s dBm' % (time.ticks_diff(time.ticks_ms(), t0) / 1000, self._rssi()))
            try:
                # senza risparmio energetico la scheda risponde subito ai messaggi da Internet
                w.config(pm=network.WLAN.PM_NONE)
            except Exception:
                pass
            self.ip = w.ifconfig()[0]
            self._out({'t': 'ip', 'ip': self.ip})
            return self.ip
        st = w.status()
        motivo = {201: 'rete non trovata (lontana o a 5 GHz?)', 202: 'password sbagliata', 203: 'errore di collegamento',
                  204: 'handshake fallito (password?)', 200: 'segnale perso'}.get(st, 'stato %s' % st)
        self._nlog('Wi-Fi NON collegato dopo %d s: %s' % (time.ticks_diff(time.ticks_ms(), t0) // 1000, motivo))
        self.log('Wi-Fi: connessione non riuscita a', ssid, '-', motivo)
        return None

    async def serve(self, handler, port=80):
        """Avvia un server web. handler(path, query, writer) e' una funzione async."""
        async def cb(r, w):
            try:
                line = await r.readline()
                if not line:
                    return
                parts = line.decode().split(' ')
                path = parts[1] if len(parts) > 1 else '/'
                while True:
                    h = await r.readline()
                    if not h or h == b'\r\n':
                        break
                q = {}
                if '?' in path:
                    path, qs = path.split('?', 1)
                    for kv in qs.split('&'):
                        if '=' in kv:
                            k, v = kv.split('=', 1)
                            q[k] = _unq(v)
                await handler(path, q, w)
            except Exception:
                pass
            finally:
                try:
                    w.close()
                    await w.wait_closed()
                except Exception:
                    pass
        self.server = await asyncio.start_server(cb, '0.0.0.0', port)
        self.log('Pagina web della scheda: http://%s/' % self.ip)
        self._out({'t': 'web', 'url': 'http://%s/' % self.ip})

    # ---------- interni ----------
    def _out(self, d):
        try:
            s = json.dumps(d)
        except Exception:
            return
        if self.ble and self.ble.conns:
            self.ble.send(s.encode() + b'\n')
        if self.usb:
            print('@@' + s)
        if self.ws_ok:
            if len(self.net_q) > 60:
                self.net_q.pop(0)
            self.net_q.append((1, s.encode()))

    def _nlog(self, testo):
        """Annota un evento del collegamento a Internet (ultimi 10), visibile nella pagina Scheda."""
        riga = '%ds %s' % (time.ticks_ms() // 1000, testo)
        self.netlog.append(riga)
        if len(self.netlog) > 10:
            self.netlog.pop(0)
        print('Internet:', riga)
        self._out({'t': 'netlog', 'v': riga})

    def _fasi(self, nome):
        self._fase = nome
        self._fase_t = time.ticks_ms()

    async def _guardiano(self):
        """Se il collegamento resta fermo nella stessa fase per piu' di 60 s, lo annoto e riparto."""
        while True:
            await asyncio.sleep(10)
            if self._fase in ('collegata', 'attesa', 'Wi-Fi') or not self.cloud_task:
                continue
            ferma = time.ticks_diff(time.ticks_ms(), self._fase_t) // 1000
            if ferma > 60:
                self._nlog('Bloccata nella fase %s da %d s: riavvio il collegamento' % (self._fase, ferma))
                self.start_cloud()

    @staticmethod
    def _rssi():
        try:
            import network
            return network.WLAN(network.STA_IF).status('rssi')
        except Exception:
            return None

    def _err(self, e):
        import io
        s = io.StringIO()
        sys.print_exception(e, s)
        self._out({'t': 'err', 'm': s.getvalue()})
        if not self.usb:
            sys.print_exception(e)

    def _state(self):
        self._out({'t': 'state', 'run': self.running,
                   'id': self.cfg.get('app_id'), 'app': self.cfg.get('app_name')})

    def _info(self):
        try:
            import camera  # noqa
            cam = True
        except ImportError:
            cam = False
        try:
            import wificsi  # noqa
            csi = True
        except ImportError:
            csi = False
        mac = None
        try:
            import network
            mac = ':'.join('%02X' % b for b in network.WLAN(network.STA_IF).config('mac'))
        except Exception:
            pass
        gc.collect()
        self._out({'t': 'info', 'ver': VER, 'name': self.name, 'mac': mac,
                   'id': self.cfg.get('app_id'), 'app': self.cfg.get('app_name'),
                   'run': self.running, 'ip': self.ip, 'ssid': self.cfg.get('ssid'),
                   'mtu': self.ble.mtu() if self.ble else 0,
                   'net': self.ws_ok, 'cloud': bool((self.cfg.get('cloud') or {}).get('url')),
                   'mem': gc.mem_free(), 'cam': cam, 'csi': csi,
                   'rssi': self._rssi() if self.ip else None, 'netlog': self.netlog,
                   'mp': sys.version, 'board': sys.implementation._machine})

    async def start(self):
        await self.stop()
        self.handlers = {}
        gc.collect()
        try:
            os.stat('app.py')
        except OSError:
            self.log('Nessun progetto caricato: scegline uno nella PWA')
            return
        try:
            sys.modules.pop('app', None)
            mod = __import__('app')
        except Exception as e:
            self._err(e)
            return
        self.task = asyncio.create_task(self._run(mod))

    async def _run(self, mod):
        self.running = True
        self._state()
        try:
            await mod.main(self)
            self.log('Progetto terminato')
        except asyncio.CancelledError:
            pass
        except Exception as e:
            self._err(e)
        finally:
            self.running = False
            self.handlers = {}
            self._state()

    async def stop(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except BaseException:
                pass
            self.task = None
        if self.server:
            try:
                self.server.close()
                await self.server.wait_closed()
            except Exception:
                pass
            self.server = None
        gc.collect()

    async def handle(self, line, src):
        try:
            await self._handle(line, src)
        except Exception as e:   # un comando sbagliato non deve fermare il runtime
            self._err(e)

    async def _handle(self, line, src):
        try:
            d = json.loads(line)
        except Exception:
            return
        t = d.get('t')
        if src == 'usb':
            self.usb = True
        if t == 'hello':
            self._info()
        elif t == 'c':
            fn = self.handlers.get(d.get('c'))
            if fn:
                try:
                    r = fn(d.get('v'))
                    if hasattr(r, 'send'):
                        await r
                except Exception as e:
                    self._err(e)
        elif t == 'put':
            f = d.get('f', '')
            if '/' in f or f in ('main.py', 'boot.py', CFG) and not d.get('sys'):
                self._out({'t': 'err', 'm': 'File non consentito: ' + f})
                return
            o = d.get('o', 0)
            data = binascii.a2b_base64(d.get('d', ''))
            with open(f + '.tmp', 'wb' if o == 0 else 'ab') as fh:
                fh.write(data)
            if d.get('end'):
                try:
                    os.remove(f)
                except OSError:
                    pass
                os.rename(f + '.tmp', f)
            self._out({'t': 'ack', 'f': f, 'o': o + len(data)})
        elif t == 'meta':
            self.cfg['app_id'] = d.get('id')
            self.cfg['app_name'] = d.get('name')
            _save(self.cfg)
        elif t == 'run':
            await self.start()
        elif t == 'stop':
            await self.stop()
            self.running = False
            self._state()
        elif t == 'wifi':
            self.cfg['ssid'] = d.get('ssid', '')
            self.cfg['pw'] = d.get('pw', '')
            _save(self.cfg)
            self.ip = None
            try:
                import network
                network.WLAN(network.STA_IF).disconnect()
            except Exception:
                pass
            if self.cfg['ssid']:
                if self._wifi_on() is None:
                    # memoria occupata dal Bluetooth: al riavvio il Wi-Fi parte per primo
                    self.log('Wi-Fi salvato: riavvio la scheda per fare spazio in memoria...')
                    await asyncio.sleep_ms(500)
                    machine.reset()
                asyncio.create_task(self._wifi_info())
        elif t == 'name':
            self.cfg['name'] = (d.get('v') or 'ESP32-Lab')[:20]
            _save(self.cfg)
            self.log('Nome salvato: riavvio...')
            await asyncio.sleep_ms(300)
            machine.reset()
        elif t == 'cloud':
            url = d.get('url', '')
            self.cfg['cloud'] = {'url': url, 'dev': d.get('dev', ''), 'key': d.get('key', '')}
            _save(self.cfg)
            self.log('Internet ' + ('attivato' if url else 'disattivato'))
            self._info()
            # il comando puo' arrivare proprio dal ponte Internet: il ponte si riavvia
            # in un task separato, dopo aver spedito la risposta (niente 'can't cancel self')
            asyncio.create_task(self._riavvia_cloud())
        elif t == 'reset':
            await asyncio.sleep_ms(200)
            machine.reset()

    async def _wifi_info(self):
        await self.wifi()
        self._info()

    async def usb_reader(self):
        import select
        p = select.poll()
        p.register(sys.stdin, select.POLLIN)
        b = ''
        while True:
            while p.poll(0):
                ch = sys.stdin.read(1)
                if ch == '\n' or ch == '\r':
                    if b.startswith('{'):
                        await self.handle(b, 'usb')
                    b = ''
                elif len(b) < 2048:
                    b += ch
            await asyncio.sleep_ms(20)


    # ---------- ponte Internet (WebSocket verso il Worker Cloudflare) ----------
    async def _riavvia_cloud(self):
        await asyncio.sleep_ms(500)
        self.start_cloud()

    def start_cloud(self):
        if self.cloud_task:
            self.cloud_task.cancel()
            self.cloud_task = None
        self.ws_ok = False
        self._fasi('avvio')
        if (self.cfg.get('cloud') or {}).get('url'):
            self.cloud_task = asyncio.create_task(self.cloud_loop())
            if not self._guardia:
                self._guardia = asyncio.create_task(self._guardiano())

    async def cloud_loop(self):
        attesa = 2
        while True:
            c = self.cfg.get('cloud') or {}
            if not c.get('url'):
                return
            if not self.cfg.get('ssid'):
                await asyncio.sleep(30)
                continue
            self._fasi('Wi-Fi')
            if not await self.wifi():
                self._fasi('attesa')
                await asyncio.sleep(15)
                continue
            self._sessione_ok = False
            self._fasi('avvio')
            try:
                await self._ws_sessione(c)
                if self._sessione_ok:
                    self._nlog('Collegamento chiuso dal ponte dopo %d s' % (time.ticks_diff(time.ticks_ms(), self._t_su) // 1000))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.ws_ok = False
                if self._sessione_ok:
                    self._nlog('Collegamento caduto dopo %d s: %r' % (time.ticks_diff(time.ticks_ms(), self._t_su) // 1000, e))
                else:
                    gc.collect()
                    self._nlog('Errore in fase %s: %r (memoria libera %d KB, segnale %s dBm), riprovo tra %d s'
                               % (self._fase, e, gc.mem_free() // 1024, self._rssi(), attesa))
                    if attesa >= 8:
                        self.log('Internet non raggiungibile, riprovo:', repr(e))
            if self._sessione_ok:
                # il collegamento c'era ed e' caduto: si riprova subito, senza attese lunghe
                attesa = 2
            else:
                try:
                    import network
                    if not network.WLAN(network.STA_IF).isconnected():
                        self.ip = None      # Wi-Fi caduto: al prossimo giro si ricollega
                except Exception:
                    pass
            self._fasi('attesa')
            await asyncio.sleep(attesa)
            attesa = 2 if self._sessione_ok else min(30, attesa * 2)

    @staticmethod
    def _frame(data, op=1):
        n = len(data)
        if n < 126:
            h = bytes((0x80 | op, 0x80 | n))
        elif n < 65536:
            h = bytes((0x80 | op, 0x80 | 126, n >> 8, n & 255))
        else:
            h = bytes((0x80 | op, 0x80 | 127)) + n.to_bytes(8, 'big')
        m = os.urandom(4)
        b = bytearray(data)
        for i in range(n):
            b[i] ^= m[i & 3]
        return h + m + b

    async def _ws_sessione(self, c):
        url = c['url']
        sicuro = url.startswith('https')
        host = url.split('://', 1)[1].split('/')[0]
        porta = 443 if sicuro else 80
        if ':' in host:
            host, porta = host.split(':')
            porta = int(porta)
        t0 = time.ticks_ms()
        self._fasi('DNS')
        import socket
        ai = socket.getaddrinfo(host, porta, 0, socket.SOCK_STREAM)[0]
        t_dns = time.ticks_diff(time.ticks_ms(), t0)
        # Collegamento e cifratura (TLS) in modo bloccante ma con un tempo massimo:
        # la versione asincrona del TLS poteva restare ferma per sempre senza errori.
        # Blocca la scheda 1-3 secondi a ogni collegamento, poi tutto torna asincrono.
        self._fasi('collegamento TCP')
        gc.collect()
        sk = socket.socket(ai[0], ai[1], ai[2])
        try:
            sk.settimeout(25)       # con segnale debole i pacchetti persi allungano molto il TLS
            sk.connect(ai[-1])
            if sicuro:
                self._fasi('TLS')
                import ssl
                ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                ctx.verify_mode = ssl.CERT_NONE
                sk = ctx.wrap_socket(sk, server_hostname=host)
            t_tls = time.ticks_diff(time.ticks_ms(), t0)
            sk.setblocking(False)
        except BaseException:
            sk.close()
            raise
        # da qui in poi asincrono: la scheda e il progetto continuano a funzionare mentre aspetto
        r = w = asyncio.StreamReader(sk)
        try:
            self._fasi('risposta del ponte')
            chiave = binascii.b2a_base64(os.urandom(16)).strip().decode()

            async def saluto():
                w.write(('GET /api/ws?role=board&dev=%s&key=%s HTTP/1.1\r\nHost: %s\r\n'
                         'Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\n'
                         'Sec-WebSocket-Version: 13\r\n\r\n' % (c['dev'], c['key'], host, chiave)).encode())
                await w.drain()
                riga = await r.readline()
                if not riga or b' 101' not in riga:
                    raise OSError('risposta ' + (riga or b'vuota').decode().strip())
                while True:
                    h = await r.readline()
                    if not h or h == b'\r\n':
                        break
            await asyncio.wait_for(saluto(), 40)
            self.net_q = []
            self.ws_ok = True
            self._sessione_ok = True
            self._rx_ms = time.ticks_ms()
            self._fasi('collegata')
            self._t_su = time.ticks_ms()
            self._nlog('Collegata al ponte in %.1f s (DNS %d ms, TLS %d ms)' % (time.ticks_diff(time.ticks_ms(), t0) / 1000, t_dns, t_tls - t_dns))
            self.log('Collegata a Internet')
            self._info()
            self._lettore = asyncio.current_task()
            self._ws_morto = False
            mittente = asyncio.create_task(self._ws_mittente(w))
            try:
                while True:
                    h = await r.readexactly(2)
                    op, n = h[0] & 15, h[1] & 127
                    if n == 126:
                        n = int.from_bytes(await r.readexactly(2), 'big')
                    elif n == 127:
                        n = int.from_bytes(await r.readexactly(8), 'big')
                    m = await r.readexactly(4) if h[1] & 128 else None
                    d = await r.readexactly(n) if n else b''
                    if m:
                        d = bytearray(d)
                        for i in range(n):
                            d[i] ^= m[i & 3]
                    self._rx_ms = time.ticks_ms()
                    if op == 8:
                        break
                    if op == 9:
                        self.net_q.append((10, bytes(d)))
                    elif op == 1:
                        for riga in bytes(d).split(b'\n'):
                            if riga.strip():
                                await self.handle(riga, 'net')
            except asyncio.CancelledError:
                if not self._ws_morto:
                    raise           # annullato davvero (Internet disattivato): esco
                raise OSError('collegamento muto')
            finally:
                self._lettore = None
                mittente.cancel()
        finally:
            self.ws_ok = False
            try:
                w.close()
                await w.wait_closed()
            except Exception:
                pass

    @staticmethod
    async def _spedisci(w, dati):
        # a pezzi: con un segnale debole una foto puo' metterci anche piu' di un minuto, e va bene
        # finche' avanza; se invece un pezzo resta fermo 40 s il collegamento e' morto
        m = memoryview(dati)
        for i in range(0, len(m), 4096):
            w.write(bytes(m[i:i + 4096]))
            await asyncio.wait_for(w.drain(), 40)

    async def _ws_mittente(self, w):
        t = time.ticks_ms()
        aspetto = False                 # ping spedito, risposta non ancora arrivata
        try:
            while True:
                while self.net_q:
                    op, d = self.net_q.pop(0)
                    await self._spedisci(w, self._frame(d, op))
                da_ping = time.ticks_diff(time.ticks_ms(), t)
                if aspetto and time.ticks_diff(self._rx_ms, t) >= 0:
                    aspetto = False
                # il ponte risponde a ogni ping: se tace da 50 s il collegamento e' morto
                # (router riavviato, Wi-Fi caduto...) e lo chiudo per ricollegarmi subito.
                # Si conta da quando il ping e' partito: il tempo passato a spedire una foto non c'entra
                if aspetto and da_ping > 50000:
                    raise OSError('nessuna risposta dal ponte')
                if not aspetto and da_ping > 20000:
                    t = time.ticks_ms()
                    await self._spedisci(w, self._frame(b'{"t":"ping"}'))
                    aspetto = True
                await asyncio.sleep_ms(20)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            self._nlog('Collegamento muto (%r), mi ricollego' % (e,))
            self._ws_morto = True
            if self._lettore:
                self._lettore.cancel()      # sblocca la lettura ferma su un socket morto

    async def loop(self):
        asyncio.create_task(self.usb_reader())
        if self.cfg.get('ssid'):
            asyncio.create_task(self.wifi())
        self.start_cloud()
        await self.start()
        while True:
            if self.ble and self.ble.pending:
                await self.handle(self.ble.pending.pop(0), 'ble')
            else:
                await asyncio.sleep_ms(10)


def run():
    # avvio sicuro solo all'accensione o dopo RST (non dopo il riavvio software della PWA)
    if machine.reset_cause() != machine.SOFT_RESET and machine.Pin(0, machine.Pin.IN, machine.Pin.PULL_UP).value() == 0:
        print('Avvio sicuro: runtime ESP32 Lab non avviato')
        return
    print('ESP32 Lab runtime', VER, '- Ctrl+C per la REPL')
    try:
        asyncio.run(Lab().loop())
    finally:
        asyncio.new_event_loop()


run()
