# Cosa vede la fotocamera: persone, animali, una frase sulla scena e una descrizione completa, con l'AI.
# Scheda: Freenove ESP32-S3 WROOM CAM. Nessun collegamento: solo la fotocamera della scheda.
# La scheda scatta, manda la foto al ponte Internet (il Worker di ESP32 Lab) e chiede «vedi»:
# il Worker la fa guardare a un modello AI con la vista (Workers AI) e rimanda il risultato
# con il comando «visione». Serve il Wi-Fi e il ponte Internet attivo.
# Per non sprecare: in automatico la foto va all'AI solo se l'immagine e' cambiata
# (si confronta la grandezza del JPEG) o se e' passato troppo tempo dall'ultima volta.
from camera import Camera, PixelFormat, FrameSize
from machine import Pin
import asyncio, time, json

FILE = 'visione.json'
CFG = {'continuo': True, 'ogni': 20, 'cambia': True}
CAMBIO = 0.04            # 4%: differenza di grandezza del JPEG che conta come «cambiato»
SEMPRE_DOPO = 300        # comunque una volta ogni 5 minuti


def apri_camera(lab):
    """Fotocamera in JPEG; se il sensore non lo fa da solo, JPEG via software."""
    try:
        cam = Camera(pixel_format=PixelFormat.JPEG, frame_size=FrameSize.VGA, jpeg_quality=75, fb_count=2)
        lab.log('Sensore:', cam.get_sensor_name())
        return cam, None
    except OSError:
        pass
    import jpeg
    for pf, fmt in ((PixelFormat.YUV422, 'YCbYCr'), (PixelFormat.RGB565, 'RGB565_BE')):
        cam = None
        try:
            cam = Camera(pixel_format=pf, frame_size=FrameSize.VGA, fb_count=1)
            enc = jpeg.Encoder(width=cam.get_pixel_width(), height=cam.get_pixel_height(),
                               pixel_format=fmt, quality=75)
            lab.log('Sensore:', cam.get_sensor_name(), '- JPEG software')
            return cam, enc
        except Exception as e:
            lab.log('Formato', fmt, 'non usabile:', e)
            if cam:
                cam.deinit()
    raise OSError('fotocamera non disponibile')


def scatta(cam, enc):
    cam.capture()                       # il primo fotogramma puo' essere vecchio
    img = cam.capture()
    return bytes(enc.encode(img) if enc else img)


def salva():
    try:
        with open(FILE, 'w') as f:
            json.dump(CFG, f)
    except OSError:
        pass


def descrivi_animali(lista):
    if not lista:
        return 'nessuno'
    return ', '.join('%d %s' % (a.get('quanti', 0), a.get('tipo', 'animale')) for a in lista)


async def main(lab):
    try:
        with open(FILE) as f:
            CFG.update(json.load(f))
    except Exception:
        pass
    led = Pin(2, Pin.OUT, value=0)
    cam, enc = apri_camera(lab)
    S = {'ora': False, 'risposta': None, 'ultimo': -10 ** 9, 'dim': 0, 'persone': None, 'n': 0}

    def risultato(v):
        S['risposta'] = v

    lab.on('visione', risultato)
    lab.on('guarda', lambda v: S.update(ora=True))
    lab.on('foto', lambda v: S.update(ora=True))          # il pulsante della foto fa anche l'analisi

    def imposta(k, conv):
        def f(v):
            CFG[k] = conv(v)
            salva()
        return f
    lab.on('continuo', imposta('continuo', bool))
    lab.on('cambia', imposta('cambia', bool))
    lab.on('ogni', imposta('ogni', int))
    lab.send('continuo', CFG['continuo'])
    lab.send('cambia', CFG['cambia'])
    lab.send('ogni', CFG['ogni'])
    try:
        lab.send('stato', 'Collego il Wi-Fi…')
        while not await lab.wifi():
            lab.send('stato', 'Wi-Fi non collegato: lo riprovo')
            await asyncio.sleep(10)
        for _ in range(30):                 # aspetto il ponte Internet
            if lab.ws_ok:
                break
            await asyncio.sleep(1)
        lab.send('stato', 'Pronta' if lab.ws_ok else 'Il ponte Internet non risponde ancora')
        while True:
            await asyncio.sleep_ms(250)
            adesso = time.time()
            chiesto = S['ora']
            if not chiesto and not (CFG['continuo'] and adesso - S['ultimo'] >= CFG['ogni']):
                continue
            S['ora'] = False
            if not lab.ws_ok:
                lab.send('stato', 'Senza ponte Internet: l’AI non è raggiungibile')
                S['ultimo'] = adesso
                continue
            try:
                jpg = scatta(cam, enc)
            except Exception as e:
                lab.log('Foto non riuscita:', e)
                S['ultimo'] = adesso
                continue
            S['ultimo'] = adesso
            dim = len(jpg)
            cambiata = not S['dim'] or abs(dim - S['dim']) > S['dim'] * CAMBIO
            if not chiesto and CFG['cambia'] and not cambiata and adesso - S.get('ai', 0) < SEMPRE_DOPO:
                lab.send('stato', 'Niente di nuovo (foto uguale alla precedente)')
                continue
            S['dim'] = dim
            S['ai'] = adesso
            # la foto e poi la richiesta: arrivano al Worker in quest'ordine
            lab.foto(jpg)
            lab.net_q.append((1, b'{"t":"vedi"}'))
            S['risposta'] = None
            led.value(1)
            lab.send('stato', 'L’AI sta guardando…')
            t0 = time.ticks_ms()
            while S['risposta'] is None and time.ticks_diff(time.ticks_ms(), t0) < 40000:
                await asyncio.sleep_ms(100)
            led.value(0)
            v = S['risposta']
            if v is None:
                lab.send('stato', 'Nessuna risposta dall’AI: riprovo al prossimo giro')
                continue
            if v.get('errore'):
                lab.send('stato', 'AI: ' + str(v['errore']))
                lab.log('AI:', v['errore'])
                continue
            p = v.get('persone', 0)
            animali = descrivi_animali(v.get('animali'))
            S['n'] += 1
            lab.send('persone', p)
            lab.send('animali', animali)
            lab.send('scena', v.get('scena', ''))
            lab.send('descrizione', v.get('descrizione', ''))
            lab.send('quando', v.get('ora', ''))
            lab.send('conta', p)
            lab.send('analisi', '%d (oggi in tutto %s)' % (S['n'], v.get('oggi', '?')))
            lab.send('stato', 'Fatto in %.1f s' % (time.ticks_diff(time.ticks_ms(), t0) / 1000))
            if S['persone'] is not None and p != S['persone']:
                lab.log('Persone: %d → %d' % (S['persone'], p))
            S['persone'] = p
    finally:
        led.value(0)
        cam.deinit()
