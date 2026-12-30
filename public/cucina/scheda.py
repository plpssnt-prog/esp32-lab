# Occhio in cucina: programma per la scheda (app separata, si installa dalla pagina /cucina/).
# Scheda: Freenove ESP32-S3 WROOM CAM, alimentata da un powerbank USB. Nessun sensore, nessun filo.
#
# Ogni 10 secondi la scheda scatta e confronta la foto con l'ultima analizzata, qui sulla scheda.
# Manda la foto all'AI solo se e' cambiato qualcosa, o comunque ogni 10 minuti (2 con il fornello
# acceso: lo decide il ponte). Regole, avvisi e impostazioni stanno nel ponte (src/cucina.js).
# La scheda resta sempre sveglia: molti powerbank si spengono se il consumo e' troppo basso.
from camera import Camera, PixelFormat, FrameSize
from machine import Pin
import asyncio, time

OGNI = 10                # secondi tra due scatti di confronto
PAUSA_AI = 30            # secondi minimi tra due analisi per «e' cambiato qualcosa»
ATTESA_AI = 60           # secondi massimi di attesa della risposta
COL, RIG = 20, 15        # griglia di confronto della luminosita'
SOGLIA = 14              # differenza (0-255) perche' una casella conti come cambiata
CASELLE = 6              # caselle cambiate su 300 perche' la scena conti come cambiata


def griglia(buf, w, h):
    """Luminosita' media di 20x15 caselle da un'immagine YUV422 (Y ogni 2 byte)."""
    g = bytearray(COL * RIG)
    dx, dy = w // COL, h // RIG
    i = 0
    for r in range(RIG):
        r1 = (r * dy + dy // 4) * w
        r2 = (r * dy + dy * 3 // 4) * w
        for c in range(COL):
            x1 = c * dx + dx // 4
            x2 = c * dx + dx * 3 // 4
            g[i] = (buf[(r1 + x1) * 2] + buf[(r1 + x2) * 2] + buf[(r2 + x1) * 2] + buf[(r2 + x2) * 2]) >> 2
            i += 1
    return g


def cambiata(a, b):
    """True se tra le due impronte e' cambiato qualcosa (non solo un po' di luce in piu')."""
    if a is None or type(a) != type(b):
        return True
    if isinstance(b, int):               # impronta = grandezza del JPEG
        return abs(b - a) > a * 0.04
    n = len(b)
    d = (sum(b) - sum(a)) // n           # la luce cambiata ovunque allo stesso modo non conta...
    if abs(d) > 25:
        return True                      # ...a meno che non sia tanta (luce accesa o spenta)
    diversi = 0
    for i in range(n):
        if abs(b[i] - a[i] - d) > SOGLIA:
            diversi += 1
    return diversi >= CASELLE


class Occhio:
    """Fotocamera: JPEG dal sensore se lo sa fare, altrimenti YUV e JPEG via software (GC0308)."""
    def __init__(self, lab):
        self.enc = None
        try:
            self.cam = Camera(pixel_format=PixelFormat.JPEG, frame_size=FrameSize.VGA, jpeg_quality=80, fb_count=2)
        except OSError:
            import jpeg
            self.cam = Camera(pixel_format=PixelFormat.YUV422, frame_size=FrameSize.VGA, fb_count=1)
            self.w, self.h = self.cam.get_pixel_width(), self.cam.get_pixel_height()
            self.enc = jpeg.Encoder(width=self.w, height=self.h, pixel_format='YCbYCr', quality=80)
        lab.log('Sensore:', self.cam.get_sensor_name())

    def guarda(self):
        """Scatta e restituisce (immagine, impronta)."""
        self.cam.capture()               # il primo fotogramma puo' essere vecchio
        img = self.cam.capture()
        if not img:
            raise OSError('nessuna immagine')
        return img, (griglia(img, self.w, self.h) if self.enc else len(img))

    def jpeg(self, img):
        return bytes(self.enc.encode(img) if self.enc else img)

    def chiudi(self):
        self.cam.deinit()


async def main(lab):
    led = Pin(2, Pin.OUT, value=0)
    ms = time.ticks_ms
    passati = lambda t: time.ticks_diff(ms(), t) // 1000      # secondi da t
    S = {'sempre': 600, 'risparmia': False, 'pausa': None, 'guarda': True, 'fatto': False, 'errore': None}

    def ordini(v):
        S['sempre'] = v.get('sempre', 600)
        S['risparmia'] = v.get('risparmia', False)
        p = v.get('pausa', 0)
        if S['pausa'] is not None and not p:
            S['guarda'] = True           # pausa finita dall'app: guardo subito
        S['pausa'] = time.ticks_add(ms(), p * 1000) if p else None
        if v.get('guarda'):
            S['guarda'] = True
        if v.get('fatto'):
            S['errore'] = v.get('errore')
            S['fatto'] = True

    lab.on('cucina', ordini)
    lab.on('foto', lambda v: S.update(guarda=True))           # /foto da Telegram
    occhio = Occhio(lab)
    impronta = None                      # l'ultima scena vista dall'AI
    ultima = ms()
    collegata = False
    avvio = True
    guasti = 0
    try:
        while True:
            await asyncio.sleep_ms(200)
            if not lab.ws_ok:
                collegata = False
                continue
            if not collegata:            # accensione o ricollegamento: chiedo gli ordini al ponte
                collegata = True
                lab.net_q.append((1, b'{"t":"cucina","avvio":true}' if avvio else b'{"t":"cucina"}'))
                avvio = False
                await asyncio.sleep(2)
                t = time.ticks_add(ms(), -OGNI * 1000)
            if S['pausa'] is not None:
                if time.ticks_diff(S['pausa'], ms()) > 0:
                    S['guarda'] = False
                    continue
                S['pausa'] = None
                S['guarda'] = True
            if not S['guarda'] and passati(t) < OGNI:
                continue
            t = ms()
            try:
                img, nuova = occhio.guarda()
                guasti = 0
            except Exception as e:
                guasti += 1
                lab.log('Foto non riuscita:', e)
                if guasti >= 5:          # fotocamera bloccata: di solito basta riavviare
                    import machine
                    machine.reset()
                await asyncio.sleep(2)
                continue
            fa = passati(ultima)
            if not (S['guarda'] or fa >= S['sempre']
                    or (not S['risparmia'] and fa >= PAUSA_AI and cambiata(impronta, nuova))):
                continue
            S.update(guarda=False, fatto=False, errore=None)
            led.value(1)
            lab.foto(occhio.jpeg(img))
            img = None
            lab.net_q.append((1, b'{"t":"vedi","modo":"cucina"}'))
            inizio = ultima = ms()
            while not S['fatto'] and lab.ws_ok and passati(inizio) < ATTESA_AI:
                await asyncio.sleep_ms(100)
            led.value(0)
            if S['fatto'] and not S['errore']:
                impronta = nuova
            else:                        # non analizzata: la scena resta «nuova» e ci riprovo
                impronta = None
                lab.log('Analisi non riuscita:', S['errore'] or 'nessuna risposta')
            while passati(inizio) < 4:   # il ponte accetta una foto ogni 3 secondi
                await asyncio.sleep_ms(100)
    finally:
        led.value(0)
        occhio.chiudi()
        lab.send('veglia', 0)            # fermata apposta: niente avviso «non si fa sentire»
