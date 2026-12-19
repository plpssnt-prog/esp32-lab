# Sensore Wi-Fi: movimento e presenza di persone senza sensori, solo con il segnale del router
# Serve il firmware ESP32 Lab con CSI (pagina Scheda, passo 1) e il Wi-Fi configurato.
#
# Come funziona: la scheda chiede al router una risposta 50 volte al secondo. Il chip Wi-Fi
# misura come arriva ogni risposta su 52 "sottoportanti" (CSI, Channel State Information).
# Il corpo umano assorbe e riflette il Wi-Fi: chi si muove fa tremare queste misure
# (movimento); chi sta fermo cambia comunque la loro forma rispetto alla stanza vuota (presenza).
#
# Con altre schede (progetto «Sensore Wi-Fi: scheda aggiuntiva») ci sono piu' linee di misura:
# ogni scheda verso il router e le schede tra loro (pacchetti ESP-NOW). Questa scheda
# (la principale) raccoglie tutto, capisce in quale zona si trova la persona e fa l'antifurto.
#
# Facoltativi:  LED (o modulo luce) su GPIO21 con resistenza 220 ohm: acceso quando c'e' qualcuno
#               buzzer passivo su GPIO14: sirena dell'antifurto
from machine import Pin, PWM
from array import array
import neopixel, asyncio, time, json, binascii, socket, network

try:
    import wificsi
except ImportError:
    wificsi = None
try:
    from camera import Camera, PixelFormat, FrameSize
except ImportError:
    Camera = None

FILE = 'wifisens.json'
CFG = {'sens': 5, 'ritardo': 60, 'uscita': 30, 'sirena': 60, 'luce': True, 'suono': True,
       'antifurto': False, 'L': {}, 'zone': {}}
NSC = 52
FINESTRA = 250            # ms tra due letture
PORTA = 5005              # UDP: messaggi tra le schede del sensore
luce = Pin(21, Pin.OUT, value=0)
bz = PWM(Pin(14), freq=2000, duty_u16=0)
np = neopixel.NeoPixel(Pin(48), 1)

S = {'stato': 'avvio', 'fine': 0, 'cal_fine': 0, 'mov_t': None, 'dev_da': None, 'presente': False,
     'allarme': 'spento', 'ultimo_avviso': None, 'ntp': False, 'provvisoria': False,
     'assente_da': None, 'cal_seq': time.ticks_ms() & 0xffff, 'impara': None, 'impara_fine': 0, 'zona': '', 'vicino': ''}
richiesta = []
cam = enc = None
EVENTI = []
NODI = {}                 # altre schede: id -> {'n': nome, 't': ms ultimo messaggio, 'L': {...}, 'ok': bool}
IMPARA = {}               # zona in apprendimento: chiave linea -> [somma, conteggio]


# ---------------------------------------------------------------- una linea di misura
def scarto(P, P0):
    """Quanto la forma del segnale differisce dalla stanza vuota (0 = identica)."""
    t = 0.0
    for j in range(NSC):
        t += abs(P[j] - P0[j])
    return t * 1000 / NSC


class Linea:
    """Una sorgente di pacchetti (il router o un'altra scheda) vista da questa scheda."""

    def __init__(self, mac=None):
        self.mac = mac                    # None = router
        self.mov = 0.0                    # variazione tra pacchetti (media mobile), in millesimi
        self.oltre = 0                    # letture consecutive sopra soglia
        self.Pa = array('f', [0.0] * NSC)
        self.Pn = 0
        self.dev = 0.0
        self.mu = self.sd = self.dev0 = None
        self.P0 = None
        self.cm = []                      # calibrazione: variazioni
        self.cS = None                    # calibrazione: somma dei profili (prima meta')
        self.cN = 0
        self.cD = []                      # calibrazione: scarti dal profilo medio (seconda meta')
        self.pk = 0                       # pacchetti in questo secondo
        self.pk_s = 0                     # pacchetti nell'ultimo secondo
        self.rssi = 0
        self.zero = 0
        self.ultimo = None                # ultimo profilo (per la cascata)

    def dati(self):
        return {'mu': self.mu, 'sd': self.sd, 'dev0': self.dev0, 'P0': list(self.P0) if self.P0 else None}

    def carica(self, d):
        self.mu, self.sd, self.dev0 = d.get('mu'), d.get('sd'), d.get('dev0')
        P0 = d.get('P0')
        self.P0 = array('f', P0) if P0 and len(P0) == NSC else None

    def sm(self):
        k = 2 + (10 - CFG['sens']) * 0.8          # sensibilita' 10 -> 2 deviazioni, 1 -> 9
        return self.mu + k * max(self.sd, self.mu * 0.1, 0.5)

    def sd_(self):
        return self.dev0 * (1.1 + (10 - CFG['sens']) * 0.12) + 1

    def rm(self):
        """Movimento rispetto alla soglia (1 = soglia)."""
        return self.mov / self.sm() if self.mu is not None else 0.0

    def rd(self):
        """Differenza dalla stanza vuota rispetto alla soglia (1 = soglia)."""
        return self.dev / self.sd_() if self.P0 is not None and self.dev0 is not None else 0.0

    def leggi(self, cal):
        n, rssi, dm, dx, prof = wificsi.read(self.mac) if self.mac else wificsi.read()
        if n == 0:
            self.zero += 1
            return 0
        self.zero = 0
        self.pk += n
        self.rssi = rssi
        m = dm * 1000
        self.mov = m if self.mov == 0 else self.mov * 0.6 + m * 0.4
        self.oltre = self.oltre + 1 if self.mu is not None and self.mov > self.sm() else 0
        if cal:
            self.cm.append(m)
        for j in range(NSC):
            self.Pa[j] += prof[j] / 64
        self.Pn += 1
        self.ultimo = prof
        return n

    def secondo(self, cal, meta, adatta):
        """Ogni secondo: profilo medio, scarto dalla stanza vuota, calibrazione."""
        if not self.Pn:
            return
        P = array('f', [x / self.Pn for x in self.Pa])
        for j in range(NSC):
            self.Pa[j] = 0.0
        self.Pn = 0
        if cal and not meta:
            if self.cS is None:
                self.cS = array('f', [0.0] * NSC)
            for j in range(NSC):
                self.cS[j] += P[j]
            self.cN += 1
        elif cal and meta and self.cN:
            P0 = array('f', [x / self.cN for x in self.cS])
            self.cD.append(scarto(P, P0))
        if self.P0 is not None:
            self.dev = scarto(P, self.P0)
            if adatta and self.dev0 is not None and self.dev < self.sd_() * 0.6:
                for j in range(NSC):                # la stanza vuota cambia piano piano
                    self.P0[j] = self.P0[j] * 0.995 + P[j] * 0.005

    def inizia_cal(self):
        self.cm, self.cS, self.cN, self.cD = [], None, 0, []

    def fine_cal(self, completa):
        ok = len(self.cm) >= 20
        if ok:
            self.cm.sort()
            tieni = self.cm[:max(10, len(self.cm) * 9 // 10)]   # scarto il 10% piu' alto (disturbi)
            m = sum(tieni) / len(tieni)
            self.mu, self.sd = m, (sum((x - m) ** 2 for x in tieni) / len(tieni)) ** 0.5
            if completa and self.cN and self.cD:
                self.P0 = array('f', [x / self.cN for x in self.cS])
                self.cD.sort()
                self.dev0 = self.cD[len(self.cD) * 9 // 10]
        self.inizia_cal()
        return ok


# ---------------------------------------------------------------- utilita'
def carica():
    try:
        with open(FILE) as f:
            d = json.load(f)
        if 'mu' in d and 'L' not in d:              # file della versione con una scheda sola
            d['L'] = {'R': {'mu': d.get('mu'), 'sd': d.get('sd'), 'dev0': d.get('dev0'), 'P0': d.get('P0')}}
        for k in ('mu', 'sd', 'dev0', 'P0'):
            d.pop(k, None)
        CFG.update(d)
    except Exception:
        pass


def salva(linee=None):
    if linee:
        CFG['L'] = {k: l.dati() for k, l in linee.items()}
    try:
        with open(FILE, 'w') as f:
            json.dump(CFG, f)
    except Exception:
        pass


def ora_italia():
    t = time.time()
    y = time.localtime(t)[0]

    def ultima_domenica(mese):
        for g in range(31, 24, -1):
            s = time.mktime((y, mese, g, 1, 0, 0, 0, 0))
            if time.localtime(s)[6] == 6:
                return s
    legale = ultima_domenica(3) <= t < ultima_domenica(10)
    return time.localtime(t + (7200 if legale else 3600))


def adesso():
    if not S['ntp']:
        return ''
    o = ora_italia()
    return '%02d/%02d %02d:%02d' % (o[2], o[1], o[3], o[4])


def evento(lab, testo):
    EVENTI.append((adesso() + ' – ' if S['ntp'] else '') + testo)
    if len(EVENTI) > 20:
        EVENTI.pop(0)
    lab.log(testo)
    lab.send('evento', testo)


def suono(f=0, duty=0):
    if not CFG['suono']:
        duty = 0
    if f:
        bz.freq(f)
    bz.duty_u16(duty)


def led(r, g, b):
    np[0] = (r, g, b)
    np.write()


# ---------------------------------------------------------------- fotocamera e avvisi
def apri_camera(lab):
    global cam, enc
    if Camera is None:
        return
    try:
        cam = Camera(pixel_format=PixelFormat.JPEG, frame_size=FrameSize.VGA, jpeg_quality=85, fb_count=1)
        return
    except Exception:
        cam = None
    try:
        import jpeg
        for pf, fmt in (('YUV422', 'YCbYCr'), ('RGB565', 'RGB565_BE'), ('GRAYSCALE', 'GRAY')):
            try:
                cam = Camera(pixel_format=getattr(PixelFormat, pf), frame_size=FrameSize.VGA, fb_count=1)
                enc = jpeg.Encoder(width=cam.get_pixel_width(), height=cam.get_pixel_height(),
                                   pixel_format=fmt, quality=80)
                return
            except Exception:
                if cam:
                    cam.deinit()
                cam = enc = None
    except ImportError:
        pass
    lab.log('Fotocamera non disponibile: avvisi senza foto')


def invia_foto(lab):
    if cam is None:
        return False
    try:
        img = cam.capture()
        img = bytes(enc.encode(img) if enc else img)
    except Exception as e:
        lab.log('Foto non riuscita:', e)
        return False
    getattr(lab, 'foto', lambda x: None)(img)
    return True


def avvisa(lab, titolo, testo, foto=True):
    """Notifica sull'app Android e su Telegram (con la foto, se c'e' la fotocamera)."""
    if foto:
        foto = invia_foto(lab)
    if not getattr(lab, 'ws_ok', False):
        lab.log('Avviso non inviato (Internet non attivo):', titolo)
        return False
    msg = json.dumps({'t': 'notify', 'title': titolo[:80], 'body': testo[:300], 'foto': 1 if foto else 0})
    lab.net_q.append((1, msg.encode()))
    return True


def riepilogo():
    if S['stato'] in ('calibrazione', 'uscita_cal'):
        return 'Calibrazione in corso'
    t = 'Qualcuno in casa' if S['presente'] else 'Nessuno rilevato'
    if S['presente'] and (S['zona'] or S['vicino']):
        t += ' (' + (S['zona'] or 'vicino a ' + S['vicino']) + ')'
    if S['mov_t'] is not None:
        sec = time.ticks_diff(time.ticks_ms(), S['mov_t']) // 1000
        t += ', ultimo movimento %s fa' % ('%d s' % sec if sec < 120 else '%d min' % (sec // 60))
    t += '. Antifurto ' + {'spento': 'disinserito', 'uscita': 'in inserimento',
                           'inserito': 'inserito', 'allarme': 'IN ALLARME'}[S['allarme']]
    return t


# ---------------------------------------------------------------- comandi
def on_cfg(k):
    def fn(v):
        CFG[k] = bool(v) if isinstance(CFG[k], bool) else int(v)
        salva()
        if k == 'sens':
            richiesta.append('soglie')
    return fn


def antifurto(lab, cmd):
    if cmd == 'inserisci':
        if S['stato'] not in ('attivo',):
            evento(lab, 'Prima calibra il sensore con la stanza vuota')
            return
        CFG['antifurto'] = True
        salva()
        S['allarme'] = 'uscita'
        S['fine'] = time.ticks_add(time.ticks_ms(), CFG['uscita'] * 1000)
        evento(lab, 'Antifurto: hai %d secondi per uscire' % CFG['uscita'])
    elif cmd == 'disinserisci':
        prima = S['allarme']
        CFG['antifurto'] = False
        salva()
        S['allarme'] = 'spento'
        suono()
        evento(lab, 'Antifurto disinserito')
        if prima == 'allarme':
            avvisa(lab, 'Sensore Wi-Fi: allarme fermato', 'Disinserito dal telefono', foto=False)
    elif cmd == 'prova':
        avvisa(lab, 'Prova dal sensore Wi-Fi', 'Se leggi questo messaggio gli avvisi funzionano. ' + riepilogo())


# ---------------------------------------------------------------- zone
def simile(a, b):
    """Somiglianza (coseno) tra due insiemi di attivita' per linea: 1 = stesso schema."""
    ab = aa = bb = 0.0
    for k in a:
        x = a[k]
        y = b.get(k, 0.0)
        ab += x * y
        aa += x * x
    for k in b:
        bb += b[k] * b[k]
    return ab / (aa ** 0.5 * bb ** 0.5) if aa and bb else 0.0


# ---------------------------------------------------------------- pagina web (solo lettura)
PAGINA = """<!doctype html><html lang=it><meta name=viewport content="width=device-width,initial-scale=1">
<title>Sensore Wi-Fi</title><style>body{font-family:system-ui;background:#f6f7fb;color:#1f2937;margin:0;padding:12px}
.c{background:#fff;border-radius:14px;padding:14px;max-width:560px;margin:0 auto 12px;box-shadow:0 1px 4px #0001}
#s{font-size:24px;font-weight:700}.a{color:#dc2626}.ok{color:#16a34a}canvas{width:100%;height:120px}li{margin:3px 0}small{color:#6b7280}</style>
<div class=c><div id=s>-</div><small id=d></small></div>
<div class=c><b>Movimento</b> <small>(1 = soglia, tutte le linee)</small><canvas id=g width=520 height=120></canvas></div>
<div class=c><b>Ultimi eventi</b><ul id=ev></ul></div>
<script>const P=[];async function u(){const d=await(await fetch('/stato')).json();s.textContent=d.riepilogo;
s.className=d.allarme?'a':(d.presente?'ok':'');d.textContent=d.schede+' · '+d.pk+' pacchetti/s dal router';
ev.innerHTML=d.eventi.slice().reverse().map(x=>'<li>'+x).join('')||'<li>Nessun evento';
P.push(d.att);if(P.length>120)P.shift();const c=g.getContext('2d'),W=g.width,H=g.height,hi=Math.max(2,...P);
c.clearRect(0,0,W,H);c.strokeStyle='#dc2626';c.beginPath();c.moveTo(0,H-H/hi);c.lineTo(W,H-H/hi);c.stroke();
c.strokeStyle='#2563eb';c.lineWidth=2;c.beginPath();P.forEach((v,i)=>{const x=i*W/119,y=H-v/hi*H;i?c.lineTo(x,y):c.moveTo(x,y)});c.stroke()}
u();setInterval(u,1000)</script></html>"""


async def orologio():
    import ntptime
    while True:
        try:
            ntptime.settime()
            S['ntp'] = True
            await asyncio.sleep(6 * 3600)
        except Exception:
            await asyncio.sleep(30)


# ---------------------------------------------------------------- programma


def ricevi_tutto(sk, S):
    """Messaggi delle altre schede: UDP (via router) e ESP-NOW (diretti, se il firmware li ha)."""
    out = []
    while True:
        try:
            b, _ = sk.recvfrom(600)
        except OSError:
            break
        S['rx'] = S.get('rx', 0) + 1
        out.append(b)
    if hasattr(wificsi, 'recv'):
        while True:
            m = wificsi.recv()
            if not m:
                break
            S['rx_now'] = S.get('rx_now', 0) + 1
            out.append(m[1])
    return out


def manda_tutto(lab, sk, S, d, dove):
    """Manda a tutte le schede: UDP in broadcast e, se c'e', ESP-NOW."""
    b = json.dumps(d).encode().replace(b', ', b',').replace(b': ', b':')
    S['tx'] = S.get('tx', 0) + 1
    for ip in dove:
        try:
            sk.sendto(b, (ip, PORTA))
        except OSError as e:
            if not S.get('err_invio'):
                S['err_invio'] = True
                lab.log('Invio alle altre schede non riuscito (%s): %s' % (ip, e))
    if len(b) > 246:                       # ESP-NOW: al massimo 246 byte, accorcio il nome
        d = dict(d)
        d['n'] = d.get('n', '')[:6]
        b = json.dumps(d).encode().replace(b', ', b',').replace(b': ', b':')
    if hasattr(wificsi, 'send') and len(b) <= 246:
        try:
            wificsi.send(b)
        except OSError:
            pass

async def prova_espnow(lab):
    """Conta i pacchetti CSI al secondo senza e con ESP-NOW. False = ESP-NOW li fa sparire."""
    if not hasattr(wificsi, 'diag'):
        return True
    conta = lambda: wificsi.diag()[0]
    r = []
    for hz in (0, 20):
        wificsi.mesh(hz)
        await asyncio.sleep_ms(1500)
        c0 = conta()
        await asyncio.sleep_ms(5000)
        r.append((conta() - c0) / 5)
    lab.log('Prova del sensore: %d pacchetti/s senza ESP-NOW, %d con ESP-NOW' % (r[0], r[1]))
    if r[0] >= 10 and r[1] < r[0] / 3:
        wificsi.mesh(1)                    # resta acceso per i messaggi tra le schede
        lab.log('ESP-NOW disturba il sensore su questa scheda: linee tra le schede spente, resta la linea verso il router')
        return False
    return True

async def main(lab):
    carica()
    for k in ('sens', 'ritardo', 'uscita', 'sirena', 'luce', 'suono'):
        lab.on(k, on_cfg(k))
    lab.on('calibra', lambda v: richiesta.append('calibra'))
    lab.on('antifurto', lambda v: richiesta.append(v))
    lab.on('foto', lambda v: invia_foto(lab))
    lab.on('zona', lambda v: richiesta.append(('impara', str(v or '').strip()[:20])))
    lab.on('zone_cancella', lambda v: richiesta.append('zone_cancella'))

    if wificsi is None:
        lab.send('stato', 'Firmware senza CSI')
        lab.log('Questo firmware non ha il sensore Wi-Fi (modulo wificsi): installa il firmware '
                'dalla pagina Scheda, passo 1, poi di nuovo il runtime (passo 2).')
        return
    ip = await lab.wifi()
    if not ip:
        lab.send('stato', 'Wi-Fi non collegato')
        lab.log('Serve il Wi-Fi: impostalo nella pagina Scheda e riavvia il progetto')
        return
    asyncio.create_task(orologio())
    apri_camera(lab)

    wlan = network.WLAN(network.STA_IF)
    MIO = binascii.hexlify(wlan.config('mac')).decode()
    linee = {'R': Linea()}                   # linee misurate da questa scheda: 'R' + id delle altre
    if 'R' in CFG['L']:
        linee['R'].carica(CFG['L']['R'])
    giro = 0
    stat = {'pk': 0, 'rssi': 0, 'att': 0.0}

    # rete tra le schede: messaggi UDP in broadcast sulla rete di casa
    a, m = wlan.ifconfig()[0:2]
    bcast = '.'.join(str(int(x) | (~int(y) & 255)) for x, y in zip(a.split('.'), m.split('.')))
    sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sk.setsockopt(socket.SOL_SOCKET, getattr(socket, 'SO_BROADCAST', 0x20), 1)
    except OSError:
        pass
    sk.bind(('0.0.0.0', PORTA))
    sk.setblocking(False)

    async def pagina(path, q, w):
        if path == '/stato':
            d = {'riepilogo': riepilogo(), 'presente': S['presente'], 'allarme': S['allarme'] == 'allarme',
                 'att': round(stat['att'], 2), 'pk': stat['pk'], 'eventi': EVENTI,
                 'schede': '%d schede' % (1 + sum(1 for n in NODI.values() if n['ok']))}
            await lab.reply(w, json.dumps(d), 'application/json')
        else:
            await lab.reply(w, PAGINA)
    await lab.serve(pagina)

    def avvia_csi():
        if wificsi.start(hz=50) is False:
            lab.log('Ping al router non avviato (poca memoria?): restano le linee con le altre schede')
        try:
            wificsi.mesh(20 if S.get('mesh', True) else 1)   # pacchetti per le altre schede
        except (OSError, AttributeError) as e:
            lab.log('Linee tra le schede non disponibili:', e)
        lab.log('Sensore Wi-Fi avviato: 50 richieste al secondo al router')

    def inizia_calibrazione(secondi, provvisoria=False):
        S['stato'] = 'calibrazione'
        S['provvisoria'] = provvisoria
        S['cal_fine'] = time.ticks_add(time.ticks_ms(), secondi * 1000)
        S['cal_meta'] = time.ticks_add(time.ticks_ms(), secondi * 500)
        for l in linee.values():
            l.inizia_cal()
        if not provvisoria:
            S['cal_seq'] += 1                # le altre schede calibrano insieme

    def fine_calibrazione():
        ok = [k for k, l in linee.items() if l.fine_cal(not S['provvisoria'])]
        if 'R' not in ok:
            evento(lab, 'Calibrazione non riuscita: arrivano pochi pacchetti dal router')
            S['stato'] = 'attivo' if linee['R'].mu is not None else 'da calibrare'
            return
        if S['provvisoria']:
            evento(lab, 'Calibrazione provvisoria (solo movimento): quando la stanza è vuota premi «Calibra»')
        else:
            evento(lab, 'Calibrazione fatta su %d linee di questa scheda: soglia movimento %.1f'
                   % (len(ok), linee['R'].sm()))
        salva(linee)
        S['stato'] = 'attivo'
        lab.send('soglia', round(linee['R'].sm(), 1))

    def aggiorna_peers():
        vivi = sorted(k for k, n in NODI.items() if n['ok'])[:4]
        for k in vivi:
            if k not in linee:
                l = Linea(binascii.unhexlify(k))
                d = CFG['L'].get(k)
                if d:
                    l.carica(d)
                linee[k] = l
        for k in [k for k in linee if k != 'R' and k not in vivi]:
            del linee[k]
        try:
            wificsi.peers([linee[k].mac for k in vivi])
        except (ValueError, AttributeError):
            pass

    def ricevi():
        cambiato = False
        for b in ricevi_tutto(sk, S):
            try:
                d = json.loads(b.decode())
            except (ValueError, UnicodeError):
                continue
            if d.get('t') != 'csi' or d.get('id') == MIO or not d.get('id'):
                continue
            k = d['id']
            if k not in NODI:
                evento(lab, 'Nuova scheda del sensore: ' + d.get('n', k))
                cambiato = True
            elif not NODI[k]['ok']:
                evento(lab, 'Di nuovo collegata: ' + d.get('n', k))
                cambiato = True
            NODI[k] = {'n': d.get('n', k), 't': time.ticks_ms(), 'L': d.get('L', {}), 'ok': True,
                       'cal': d.get('cal', 0), 'pronta': d.get('ok', 0)}
        ora = time.ticks_ms()
        for k, n in NODI.items():
            if n['ok'] and time.ticks_diff(ora, n['t']) > 8000:
                n['ok'] = False
                evento(lab, 'Scheda non raggiungibile: ' + n['n'])
                cambiato = True
        if cambiato:
            aggiorna_peers()

    def manda():
        L = {}
        for k, l in linee.items():
            L[k] = [round(l.rm(), 2), round(l.rd(), 2), l.pk_s]
        d = {'t': 'csi', 'id': MIO, 'n': lab.name, 'main': 1, 'L': L, 'sens': CFG['sens'],
             'ok': 1 if S['stato'] == 'attivo' else 0,
             'cs': S['cal_seq'] if S['stato'] == 'calibrazione' and not S['provvisoria'] else 0,
             'cd': max(0, time.ticks_diff(S['cal_fine'], time.ticks_ms()) // 1000) if S['stato'] == 'calibrazione' else 0}
        manda_tutto(lab, sk, S, d, (bcast, '255.255.255.255'))

    def rete():
        """Tutte le linee (proprie e delle altre schede): chiave -> [movimento, differenza] rispetto alle soglie."""
        tutte = {}

        def metti(chiave, rm, rd):
            v = tutte.get(chiave)
            if v:
                v[0] = (v[0] + rm) / 2      # due schede vedono la stessa linea: media
                v[1] = (v[1] + rd) / 2
            else:
                tutte[chiave] = [rm, rd]
        for k, l in linee.items():
            if l.mu is None or l.zero > 8:
                continue
            metti('R-' + MIO if k == 'R' else '-'.join(sorted((MIO, k))), l.rm(), l.rd())
        for i, n in NODI.items():
            if not n['ok'] or not n['pronta']:
                continue
            for k, v in n['L'].items():
                if k == MIO or k == 'R' or k in NODI:
                    metti('R-' + i if k == 'R' else '-'.join(sorted((i, k))), v[0], v[1])
        return tutte

    try:
        avvia_csi()
    except OSError as e:
        lab.log('Sensore Wi-Fi non avviato:', e)
        return

    try:
        S['mesh'] = await prova_espnow(lab)
    except (OSError, AttributeError) as e:
        lab.log('Prova del sensore non riuscita:', e)
    if linee['R'].mu is None:
        lab.log('Prima volta: calibrazione automatica di 20 secondi (muoviti poco)')
        inizia_calibrazione(20, True)
    else:
        S['stato'] = 'attivo'
        lab.send('soglia', round(linee['R'].sm(), 1))
        if linee['R'].P0 is None:
            lab.log('Per rilevare anche chi sta fermo premi «Calibra» con la stanza vuota')
    if CFG['antifurto']:
        S['allarme'] = 'inserito'
        evento(lab, 'Riavvio: antifurto di nuovo inserito')
        avvisa(lab, 'Sensore Wi-Fi riavviato', 'Mancanza di corrente? L’antifurto è di nuovo inserito', foto=False)
    lab.send('zone', ', '.join(CFG['zone']) or 'nessuna')

    try:
        while True:
            ora = time.ticks_ms()
            while richiesta:
                r = richiesta.pop(0)
                if r == 'calibra':
                    S['stato'] = 'uscita_cal'
                    S['cal_fine'] = time.ticks_add(ora, CFG['uscita'] * 1000)
                    evento(lab, 'Calibrazione tra %d s: esci dalla stanza e chiudi la porta' % CFG['uscita'])
                elif r == 'soglie':
                    if linee['R'].mu is not None:
                        lab.send('soglia', round(linee['R'].sm(), 1))
                elif r == 'zone_cancella':
                    CFG['zone'] = {}
                    salva()
                    evento(lab, 'Zone cancellate')
                    lab.send('zone', 'nessuna')
                elif isinstance(r, tuple) and r[0] == 'impara':
                    if not r[1]:
                        evento(lab, 'Scrivi il nome della zona (es. Porta, Divano) e premi Invia')
                    elif S['stato'] != 'attivo':
                        evento(lab, 'Prima finisci la calibrazione')
                    elif len(rete()) < 3:
                        evento(lab, 'Le zone servono con almeno 2 schede (progetto «Sensore Wi-Fi: scheda aggiuntiva»)')
                    else:
                        S['impara'] = r[1]
                        S['impara_fine'] = time.ticks_add(ora, 30000)
                        IMPARA.clear()
                        evento(lab, 'Zona «%s»: per 30 s cammina e fermati in quella zona, da solo' % r[1])
                else:
                    antifurto(lab, r)

            # ---- lettura di tutte le linee di questa scheda
            st = S['stato']
            cal = st == 'calibrazione'
            meta = cal and time.ticks_diff(ora, S.get('cal_meta', ora)) >= 0
            R = linee['R']
            n = 0
            for l in linee.values():
                c = l.leggi(cal)
                if l is R:
                    n = c
            giro += 1
            if giro % 4 == 0:
                adatta = (not S['presente'] and S['assente_da'] is not None
                          and time.ticks_diff(ora, S['assente_da']) > 300000)
                for l in linee.values():
                    l.secondo(cal, meta, adatta)
                    l.pk_s = l.pk
                    l.pk = 0
                stat['pk'] = R.pk_s
                stat['rssi'] = round(R.rssi)
                lab.send('pk', stat['pk'])
                lab.send('rssi', stat['rssi'])
                if R.P0 is not None:
                    lab.send('dev', round(R.dev, 1))
            if giro % 2 == 0:
                ricevi()
                manda()
            if giro % 120 == 60 and not NODI and S.get('diag', 0) < 4:
                S['diag'] = S.get('diag', 0) + 1
                d_ = wificsi.diag() if hasattr(wificsi, 'diag') else None
                lab.log('Diagnosi: nessuna scheda aggiuntiva. Io sono %s, messaggi inviati %d, ricevuti %d via router e %d via ESP-NOW%s' % (
                    a, S.get('tx', 0), S.get('rx', 0), S.get('rx_now', 0),
                    ', CSI visti %d, ping %d/%d' % (d_[0], d_[6], d_[5]) if d_ else ''))

            if R.zero == 12:
                lab.send('stato', 'Nessuna risposta dal router')
                lab.log('Non arrivano pacchetti dal router: controlla il Wi-Fi. Riprovo…')
            if R.zero and R.zero % 80 == 79:          # ~20 s senza dati: riavvio il sensore
                try:
                    wificsi.stop()
                    if await lab.wifi():
                        avvia_csi()
                        aggiorna_peers()
                except OSError as e:
                    lab.log('Riavvio del sensore non riuscito:', e)
            if n == 0:
                await asyncio.sleep_ms(FINESTRA)
                continue

            if st == 'uscita_cal':
                rimasti = time.ticks_diff(S['cal_fine'], ora)
                lab.send('stato', 'Esci dalla stanza: calibro tra %d s' % (rimasti // 1000 + 1))
                led(20, 20, 0)
                if rimasti <= 0:
                    inizia_calibrazione(30)
                    evento(lab, 'Calibrazione: 30 secondi, nessuno deve entrare')
            elif st == 'calibrazione':
                rimasti = time.ticks_diff(S['cal_fine'], ora)
                lab.send('stato', 'Calibrazione… %d s' % (rimasti // 1000 + 1))
                led(0, 0, 30)
                if rimasti <= 0:
                    fine_calibrazione()
            elif st == 'da calibrare' and giro % 8 == 0:
                lab.send('stato', 'Da calibrare: premi «Calibra»')

            if S['stato'] == 'attivo' and giro % 2 == 0:
                tutte = rete()
                att = {k: max(v[0], v[1]) for k, v in tutte.items()}
                stat['att'] = max(att.values()) if att else 0.0
                in_mov = [k for k, v in tutte.items() if v[0] > 1]
                # la linea di questa scheda verso il router ha una conferma piu' rapida
                movimento = R.oltre >= 2 or bool([k for k in in_mov if k != 'R-' + MIO])
                if movimento:
                    if S['mov_t'] is None or time.ticks_diff(ora, S['mov_t']) > 5000:
                        lab.send('moto', 1)
                    S['mov_t'] = ora
                elif S['mov_t'] is not None and time.ticks_diff(ora, S['mov_t']) > 5000:
                    lab.send('moto', 0)

                # presenza: movimento recente, oppure forma del segnale diversa dalla stanza vuota
                recente = S['mov_t'] is not None and time.ticks_diff(ora, S['mov_t']) < CFG['ritardo'] * 1000
                fermo = False
                if any(v[1] > 1 for v in tutte.values()):
                    if S['dev_da'] is None:
                        S['dev_da'] = ora
                    fermo = time.ticks_diff(ora, S['dev_da']) > 3000
                else:
                    S['dev_da'] = None
                presente = recente or fermo
                if presente != S['presente']:
                    S['presente'] = presente
                    lab.send('pres', 1 if presente else 0)
                    evento(lab, 'Qualcuno è entrato' if presente else 'Stanza vuota')
                    S['assente_da'] = None if presente else ora
                if CFG['luce']:
                    luce.value(1 if presente else 0)

                # zona: confronto con le zone imparate, oppure la scheda con le linee piu' disturbate
                zona = vicino = ''
                forte = att and max(att.values()) > 1
                if presente and not forte and time.ticks_diff(ora, S.get('zona_t', ora)) < 10000:
                    zona, vicino = S['zona'], S['vicino']   # tengo l'ultima zona per 10 s
                if presente and forte:
                    S['zona_t'] = ora
                    if CFG['zone'] and len(tutte) >= 3:
                        migliore, sim = '', 0.0
                        for nome, z in CFG['zone'].items():
                            s_ = simile(att, z)
                            if s_ > sim:
                                migliore, sim = nome, s_
                        if sim > 0.6:
                            zona = migliore
                    peso = {}
                    for k, v in att.items():
                        for i in k.split('-'):
                            if i != 'R':
                                peso[i] = peso.get(i, 0) + v
                    if peso and len(peso) > 1:
                        i = max(peso, key=lambda x: peso[x])
                        vicino = lab.name if i == MIO else NODI.get(i, {}).get('n', '')
                if zona != S['zona'] and presente:
                    if zona:
                        evento(lab, 'Zona: ' + zona)
                S['zona'], S['vicino'] = zona, vicino

                # apprendimento di una zona
                if S['impara']:
                    rimasti = time.ticks_diff(S['impara_fine'], ora)
                    if att and max(att.values()) > 1:
                        for k, v in att.items():
                            a_ = IMPARA.setdefault(k, [0.0, 0])
                            a_[0] += min(v, 5.0)
                            a_[1] += 1
                    lab.send('stato', 'Imparo «%s»: %d s' % (S['impara'], rimasti // 1000 + 1))
                    if rimasti <= 0:
                        campioni = 0
                        for v in IMPARA.values():
                            campioni = max(campioni, v[1])
                        if campioni < 10:
                            evento(lab, 'Zona «%s» non imparata: nessun movimento. Riprova muovendoti' % S['impara'])
                        else:
                            CFG['zone'][S['impara']] = {k: round(v[0] / campioni, 2) for k, v in IMPARA.items()}
                            salva()
                            evento(lab, 'Zona «%s» imparata (%d linee)' % (S['impara'], len(IMPARA)))
                            lab.send('zone', ', '.join(CFG['zone']))
                        S['impara'] = None

                # al telefono: schede, linee e zona per la mappa
                nodi = [[MIO, lab.name, 1, 1]] + [[i, n['n'], 1 if n['ok'] else 0, 0] for i, n in NODI.items()]
                lab.send('rete', {'n': nodi, 'l': [k.split('-') + [round(v[0], 2), round(v[1], 2)]
                                                     for k, v in tutte.items()],
                                  'z': zona, 'v': vicino, 'p': 1 if presente else 0})
                lab.send('att', round(stat['att'], 2))
                lab.send('schede', '%d su %d collegate' % (1 + sum(1 for x in NODI.values() if x['ok']), 1 + len(NODI)))

                # antifurto: con piu' linee servono due conferme (meno falsi allarmi)
                al = S['allarme']
                if al == 'uscita':
                    rimasti = time.ticks_diff(S['fine'], ora)
                    if rimasti <= 0:
                        suono()
                        S['allarme'] = 'inserito'
                        evento(lab, 'Antifurto inserito')
                    else:
                        suono(2000, 12000 if (rimasti // 500) % 2 else 0)
                elif al == 'inserito':
                    serve = 2 if len(tutte) >= 3 else 1
                    conferme = [k for k in in_mov if k != 'R-' + MIO]
                    if R.oltre >= 4:              # un secondo intero sulla linea di questa scheda
                        conferme.append('R-' + MIO)
                    if len(conferme) >= serve:
                        S['allarme'] = 'allarme'
                        S['fine'] = time.ticks_add(ora, CFG['sirena'] * 1000)
                        dove = ' (' + (zona or 'vicino a ' + vicino) + ')' if zona or vicino else ''
                        evento(lab, 'ALLARME: movimento rilevato dal Wi-Fi' + dove)
                        u = S['ultimo_avviso']
                        if u is None or time.ticks_diff(ora, u) > 60000:
                            S['ultimo_avviso'] = ora
                            avvisa(lab, 'ALLARME: movimento in casa' + dove,
                                   'Il sensore Wi-Fi ha rilevato qualcuno. ' + riepilogo())
                elif al == 'allarme':
                    if time.ticks_diff(S['fine'], ora) <= 0:
                        suono()
                        S['allarme'] = 'inserito'
                        evento(lab, 'Sirena spenta: antifurto ancora inserito')
                    else:
                        alto = (ora // 300) % 2
                        suono(1800 if alto else 1200, 30000)

                if not S['impara'] and giro % 2 == 0:
                    testo = 'Qualcuno c’è' if presente else 'Stanza vuota'
                    if presente and (zona or vicino):
                        testo += ' · ' + (zona or 'vicino a ' + vicino)
                    if S['allarme'] != 'spento':
                        testo += ' · ' + {'uscita': 'esci…', 'inserito': 'antifurto inserito',
                                          'allarme': 'ALLARME'}[S['allarme']]
                    lab.send('stato', testo)
                if S['allarme'] == 'allarme':
                    led(120 if (ora // 300) % 2 else 0, 0, 0)
                elif presente:
                    led(0, 25, 0)
                else:
                    led(0, 0, 4 if S['allarme'] == 'inserito' else 0)

            if R.ultimo:
                lab.send('csi', binascii.hexlify(R.ultimo).decode())    # cascata del segnale
                R.ultimo = None
            if giro % 2 == 0:
                lab.send('mov', round(R.mov, 1))
            if giro % 8 == 0 and S['stato'] == 'attivo':        # per chi apre il pannello dopo
                lab.send('pres', 1 if S['presente'] else 0)
                lab.send('soglia', round(R.sm(), 1))
            if giro % 240 == 0:                   # ogni minuto: per /stato su Telegram
                lab.send('riepilogo', riepilogo())
            if giro % 14400 == 0 and R.P0 is not None:
                salva(linee)                      # ogni ora salvo la stanza vuota aggiornata
            await asyncio.sleep_ms(FINESTRA)
    finally:
        wificsi.stop()
        sk.close()
        suono()
        luce.value(0)
        led(0, 0, 0)
        if cam:
            cam.deinit()
