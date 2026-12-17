# Sensore Wi-Fi: movimento e presenza di persone senza sensori, solo con il segnale del router
# Serve il firmware ESP32 Lab con CSI (pagina Scheda, passo 1) e il Wi-Fi configurato.
#
# Come funziona: la scheda chiede al router una risposta 50 volte al secondo. Il chip Wi-Fi
# misura come arriva ogni risposta su 52 "sottoportanti" (CSI, Channel State Information).
# Il corpo umano assorbe e riflette il Wi-Fi: chi si muove fa tremare queste misure
# (movimento); chi sta fermo cambia comunque la loro forma rispetto alla stanza vuota (presenza).
#
# Facoltativi:  LED (o modulo luce) su GPIO21 con resistenza 220 ohm: acceso quando c'e' qualcuno
#               buzzer passivo su GPIO14: sirena dell'antifurto
# La scheda va messa a 1-2 m da terra, con il router dall'altra parte della stanza:
# rileva soprattutto chi si trova tra la scheda e il router.
from machine import Pin, PWM
import neopixel, asyncio, time, json, binascii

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
       'antifurto': False, 'mu': None, 'sd': None, 'dev0': None, 'P0': None}
NSC = 52
FINESTRA = 250            # ms tra due letture
luce = Pin(21, Pin.OUT, value=0)
bz = PWM(Pin(14), freq=2000, duty_u16=0)
np = neopixel.NeoPixel(Pin(48), 1)

S = {'stato': 'avvio', 'fine': 0, 'cal_fine': 0, 'mov_t': None, 'dev_da': None, 'presente': False,
     'allarme': 'spento', 'ultimo_avviso': None, 'ntp': False, 'zero': 0, 'provvisoria': False,
     'assente_da': None}
richiesta = []
cam = enc = None
EVENTI = []


# ---------------------------------------------------------------- utilita'
def carica():
    try:
        with open(FILE) as f:
            CFG.update(json.load(f))
    except Exception:
        pass


def salva():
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


def media_sd(v):
    m = sum(v) / len(v)
    return m, (sum((x - m) ** 2 for x in v) / len(v)) ** 0.5


def scarto(P, P0):
    """Quanto la forma del segnale differisce dalla stanza vuota (0 = identica)."""
    return sum(abs(P[j] - P0[j]) for j in range(NSC)) * 1000 / NSC


def soglia_mov():
    k = 2 + (10 - CFG['sens']) * 0.8          # sensibilita' 10 -> 2 deviazioni, 1 -> 9
    return CFG['mu'] + k * max(CFG['sd'], CFG['mu'] * 0.1, 0.5)


def soglia_dev():
    return CFG['dev0'] * (1.1 + (10 - CFG['sens']) * 0.12) + 1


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
    if S['stato'] == 'calibrazione':
        return 'Calibrazione in corso'
    t = 'Qualcuno in casa' if S['presente'] else 'Nessuno rilevato'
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
        if k in ('sens',) and CFG['mu'] is not None:
            richiesta.append('soglie')
    return fn


def antifurto(lab, cmd):
    if cmd == 'inserisci':
        if CFG['mu'] is None:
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


# ---------------------------------------------------------------- pagina web (solo lettura)
PAGINA = """<!doctype html><html lang=it><meta name=viewport content="width=device-width,initial-scale=1">
<title>Sensore Wi-Fi</title><style>body{font-family:system-ui;background:#f6f7fb;color:#1f2937;margin:0;padding:12px}
.c{background:#fff;border-radius:14px;padding:14px;max-width:560px;margin:0 auto 12px;box-shadow:0 1px 4px #0001}
#s{font-size:24px;font-weight:700}.a{color:#dc2626}.ok{color:#16a34a}canvas{width:100%;height:120px}li{margin:3px 0}small{color:#6b7280}</style>
<div class=c><div id=s>-</div><small id=d></small></div>
<div class=c><b>Movimento</b> <small>(linea rossa: soglia)</small><canvas id=g width=520 height=120></canvas></div>
<div class=c><b>Ultimi eventi</b><ul id=ev></ul></div>
<script>const P=[];async function u(){const d=await(await fetch('/stato')).json();s.textContent=d.riepilogo;
s.className=d.allarme?'a':(d.presente?'ok':'');d.textContent=d.pk+' pacchetti/s · segnale '+d.rssi+' dBm';
ev.innerHTML=d.eventi.slice().reverse().map(x=>'<li>'+x).join('')||'<li>Nessun evento';
P.push(d.mov);if(P.length>120)P.shift();const c=g.getContext('2d'),W=g.width,H=g.height,hi=Math.max(d.soglia*2,...P,1);
c.clearRect(0,0,W,H);c.strokeStyle='#dc2626';c.beginPath();c.moveTo(0,H-d.soglia/hi*H);c.lineTo(W,H-d.soglia/hi*H);c.stroke();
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
async def main(lab):
    carica()
    for k in ('sens', 'ritardo', 'uscita', 'sirena', 'luce', 'suono'):
        lab.on(k, on_cfg(k))
    lab.on('calibra', lambda v: richiesta.append('calibra'))
    lab.on('antifurto', lambda v: richiesta.append(v))
    lab.on('foto', lambda v: invia_foto(lab))

    if wificsi is None:
        lab.send('stato', 'Firmware senza CSI')
        lab.log('Questo firmware non ha il sensore Wi-Fi (modulo wificsi): installa il firmware '
                'dalla pagina Scheda, passo 1, poi di nuovo il runtime (passo 2).')
        return
    if not await lab.wifi():
        lab.send('stato', 'Wi-Fi non collegato')
        lab.log('Serve il Wi-Fi: impostalo nella pagina Scheda e riavvia il progetto')
        return
    asyncio.create_task(orologio())
    apri_camera(lab)

    mov = 0.0                 # movimento (media mobile)
    oltre = 0                 # letture consecutive sopra soglia
    giro = 0
    P_acc = [0.0] * NSC       # profilo medio dell'ultimo secondo
    P_n = 0
    dev = 0.0
    cal_m, cal_P = [], []
    stat = {'pk': 0, 'rssi': 0}

    async def pagina(path, q, w):
        if path == '/stato':
            d = {'riepilogo': riepilogo(), 'presente': S['presente'], 'allarme': S['allarme'] == 'allarme',
                 'mov': round(mov, 1), 'soglia': round(soglia_mov(), 1) if CFG['mu'] is not None else 0,
                 'pk': stat['pk'], 'rssi': stat['rssi'], 'eventi': EVENTI}
            await lab.reply(w, json.dumps(d), 'application/json')
        else:
            await lab.reply(w, PAGINA)
    await lab.serve(pagina)

    def avvia_csi():
        wificsi.start(hz=50)
        lab.log('Sensore Wi-Fi avviato: 50 richieste al secondo al router')

    def inizia_calibrazione(secondi, provvisoria=False):
        S['stato'] = 'calibrazione'
        S['provvisoria'] = provvisoria
        S['cal_fine'] = time.ticks_add(time.ticks_ms(), secondi * 1000)
        cal_m.clear()
        cal_P.clear()

    def fine_calibrazione():
        if len(cal_m) < 20:
            evento(lab, 'Calibrazione non riuscita: arrivano pochi pacchetti dal router')
            S['stato'] = 'attivo' if CFG['mu'] is not None else 'da calibrare'
            return
        cal_m.sort()
        tieni = cal_m[:max(10, len(cal_m) * 9 // 10)]   # scarto il 10% piu' alto (disturbi)
        CFG['mu'], CFG['sd'] = media_sd(tieni)
        if not S['provvisoria'] and cal_P:
            P0 = [sum(p[j] for p in cal_P) / len(cal_P) for j in range(NSC)]
            devs = sorted(scarto(p, P0) for p in cal_P)
            CFG['P0'] = P0
            CFG['dev0'] = devs[len(devs) * 9 // 10]
            evento(lab, 'Calibrazione fatta: soglia movimento %.1f, soglia presenza %.1f' % (soglia_mov(), soglia_dev()))
        else:
            evento(lab, 'Calibrazione provvisoria (solo movimento): quando la stanza è vuota premi «Calibra»')
        salva()
        S['stato'] = 'attivo'
        lab.send('soglia', round(soglia_mov(), 1))

    try:
        avvia_csi()
    except OSError as e:
        lab.log('Sensore Wi-Fi non avviato:', e)
        return

    if CFG['mu'] is None:
        lab.log('Prima volta: calibrazione automatica di 20 secondi (muoviti poco)')
        inizia_calibrazione(20, True)
    else:
        S['stato'] = 'attivo'
        lab.send('soglia', round(soglia_mov(), 1))
        if CFG['P0'] is None:
            lab.log('Per rilevare anche chi sta fermo premi «Calibra» con la stanza vuota')
    if CFG['antifurto']:
        S['allarme'] = 'inserito'
        evento(lab, 'Riavvio: antifurto di nuovo inserito')
        avvisa(lab, 'Sensore Wi-Fi riavviato', 'Mancanza di corrente? L’antifurto è di nuovo inserito', foto=False)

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
                    lab.send('soglia', round(soglia_mov(), 1))
                else:
                    antifurto(lab, r)

            n, rssi, dm, dx, prof = wificsi.read()
            if n == 0:
                S['zero'] += 1
                if S['zero'] == 12:
                    lab.send('stato', 'Nessuna risposta dal router')
                    lab.log('Non arrivano pacchetti dal router: controlla il Wi-Fi. Riprovo…')
                if S['zero'] % 80 == 79:          # ~20 s senza dati: riavvio il sensore
                    try:
                        wificsi.stop()
                        if await lab.wifi():
                            avvia_csi()
                    except OSError as e:
                        lab.log('Riavvio del sensore non riuscito:', e)
                await asyncio.sleep_ms(FINESTRA)
                continue
            S['zero'] = 0
            m = dm * 1000                         # variazione media tra pacchetti, in millesimi
            mov = m if mov == 0 else mov * 0.6 + m * 0.4
            for j in range(NSC):
                P_acc[j] += prof[j] / 64
            P_n += 1
            giro += 1

            st = S['stato']
            if st == 'uscita_cal':
                rimasti = time.ticks_diff(S['cal_fine'], ora)
                lab.send('stato', 'Esci dalla stanza: calibro tra %d s' % (rimasti // 1000 + 1))
                led(20, 20, 0)
                if rimasti <= 0:
                    inizia_calibrazione(30)
                    evento(lab, 'Calibrazione: 30 secondi, nessuno deve entrare')
            elif st == 'calibrazione':
                cal_m.append(m)
                rimasti = time.ticks_diff(S['cal_fine'], ora)
                lab.send('stato', 'Calibrazione… %d s' % (rimasti // 1000 + 1))
                led(0, 0, 30)
                if rimasti <= 0:
                    fine_calibrazione()
            elif st == 'da calibrare' and giro % 8 == 0:
                lab.send('stato', 'Da calibrare: premi «Calibra»')

            # ogni secondo: forma del segnale e presenza
            if P_n >= 4:
                P = [x / P_n for x in P_acc]
                if st == 'calibrazione' and not S['provvisoria']:
                    cal_P.append(P)
                if CFG['P0'] is not None and len(CFG['P0']) == NSC:
                    dev = scarto(P, CFG['P0'])
                    lab.send('dev', round(dev, 1))
                for j in range(NSC):
                    P_acc[j] = 0.0
                P_n = 0
                stat['pk'] = n * 1000 // FINESTRA
                stat['rssi'] = round(rssi)
                lab.send('pk', stat['pk'])
                lab.send('rssi', stat['rssi'])
            else:
                P = None

            if S['stato'] in ('attivo',):
                sm = soglia_mov()
                oltre = oltre + 1 if mov > sm else 0
                movimento = oltre >= 2            # mezzo secondo sopra la soglia
                if movimento:
                    if S['mov_t'] is None or time.ticks_diff(ora, S['mov_t']) > 5000:
                        lab.send('moto', 1)
                    S['mov_t'] = ora
                elif S['mov_t'] is not None and time.ticks_diff(ora, S['mov_t']) > 5000:
                    lab.send('moto', 0)

                # presenza: movimento recente, oppure forma del segnale diversa dalla stanza vuota
                recente = S['mov_t'] is not None and time.ticks_diff(ora, S['mov_t']) < CFG['ritardo'] * 1000
                fermo = False
                if CFG['P0'] is not None and CFG['dev0'] is not None:
                    if dev > soglia_dev():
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

                # la stanza vuota cambia piano piano (porte, mobili, temperatura): seguo i cambiamenti lenti
                if (P is not None and not presente and CFG['P0'] is not None and S['assente_da'] is not None
                        and time.ticks_diff(ora, S['assente_da']) > 300000 and dev < soglia_dev() * 0.6):
                    P0 = CFG['P0']
                    for j in range(NSC):
                        P0[j] = P0[j] * 0.995 + P[j] * 0.005

                # antifurto
                al = S['allarme']
                if al == 'uscita':
                    rimasti = time.ticks_diff(S['fine'], ora)
                    if rimasti <= 0:
                        suono()
                        S['allarme'] = 'inserito'
                        evento(lab, 'Antifurto inserito')
                    else:
                        suono(2000, 12000 if (rimasti // 500) % 2 else 0)
                elif al == 'inserito' and oltre >= 4:   # un secondo intero di movimento
                    S['allarme'] = 'allarme'
                    S['fine'] = time.ticks_add(ora, CFG['sirena'] * 1000)
                    evento(lab, 'ALLARME: movimento rilevato dal Wi-Fi')
                    u = S['ultimo_avviso']
                    if u is None or time.ticks_diff(ora, u) > 60000:
                        S['ultimo_avviso'] = ora
                        avvisa(lab, 'ALLARME: movimento in casa', 'Il sensore Wi-Fi ha rilevato qualcuno. ' + riepilogo())
                elif al == 'allarme':
                    if time.ticks_diff(S['fine'], ora) <= 0:
                        suono()
                        S['allarme'] = 'inserito'
                        evento(lab, 'Sirena spenta: antifurto ancora inserito')
                    else:
                        alto = (ora // 300) % 2
                        suono(1800 if alto else 1200, 30000)

                if giro % 2 == 0:
                    testo = 'Qualcuno c’è' if presente else 'Stanza vuota'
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

            lab.send('csi', binascii.hexlify(prof).decode())    # cascata del segnale
            if giro % 2 == 0:
                lab.send('mov', round(mov, 1))
            if giro % 8 == 0 and S['stato'] == 'attivo':        # per chi apre il pannello dopo
                lab.send('pres', 1 if S['presente'] else 0)
                lab.send('soglia', round(soglia_mov(), 1))
            if giro % 240 == 0:                   # ogni minuto: per /stato su Telegram
                lab.send('riepilogo', riepilogo())
            if giro % 14400 == 0 and CFG['P0'] is not None:
                salva()                           # ogni ora salvo la stanza vuota aggiornata
            await asyncio.sleep_ms(FINESTRA)
    finally:
        wificsi.stop()
        suono()
        luce.value(0)
        led(0, 0, 0)
        if cam:
            cam.deinit()
