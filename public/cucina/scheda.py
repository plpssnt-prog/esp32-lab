# Occhio in cucina: programma per la scheda (app separata, si installa dalla pagina /cucina/).
# Scheda: Freenove ESP32-S3 WROOM CAM, alimentata da un powerbank USB. Nessun sensore, nessun filo.
#
# Ogni 4 secondi la scheda scatta e confronta la foto con l'ultima analizzata, qui sulla scheda.
# Manda la foto all'AI solo se e' cambiato qualcosa, o comunque ogni 10 minuti (2 se c'e'
# qualcuno: lo decide il ponte). Regole, avvisi e impostazioni stanno nel ponte (src/cucina.js).
# Video in diretta: quando qualcuno lo accende dall'app manda i fotogrammi al ponte, che non li salva.
# La scheda resta sempre sveglia: molti powerbank si spengono se il consumo e' troppo basso.
from camera import Camera, PixelFormat, FrameSize
from machine import Pin
import machine
import asyncio, time

VER = 9                  # versione del programma: l'app avvisa quando ce n'e' una nuova (app.js: VER)
OGNI = 4                 # secondi tra due scatti di confronto: pochi, per non perdere chi passa in fretta
PAUSA_AI = 30            # secondi minimi tra due analisi per «e' cambiato qualcosa»
QUALITA = 55             # JPEG delle foto: piu' bassa = piu' leggera da spedire (all'AI basta)
ATTESA_AI = 120          # secondi massimi di attesa della risposta
CLOCK = 8_000_000        # clock della fotocamera: ai 20 MHz normali puo' disturbare il Wi-Fi (invii bloccati)
COL, RIG = 20, 15        # griglia di confronto della luminosita'
SOGLIA = 14              # differenza (0-255) perche' una casella conti come cambiata
SOGLIA_MAX = 45          # ... e quanto puo' salire nelle caselle che cambiano sempre senza che ci sia nessuno
SPOSTATA = 180           # caselle cambiate tutte insieme: telecamera spostata, quello che ha imparato non vale piu'
CASELLE = 8              # caselle cambiate su 300 perche' la scena conti come cambiata


def pacchetto(dati, op=1, normale=None):
    """Pacchetto WebSocket. Per le immagini usa la maschera 0,0,0,0: con una maschera a caso la scheda
    dovrebbe ricalcolare ogni byte in Python, troppo lento per il video. Il collegamento e' gia' cifrato (TLS)."""
    if op != 2:
        return normale(dati, op)
    n = len(dati)
    if n < 126:
        h = bytes((0x82, 0x80 | n))
    elif n < 65536:
        h = bytes((0x82, 0xFE, n >> 8, n & 255))
    else:
        h = bytes((0x82, 0xFF)) + n.to_bytes(8, 'big')
    return h + b'\x00\x00\x00\x00' + dati


def griglia(buf, w, h):
    """Luminosita' media di 20x15 caselle (16 punti ciascuna) da un'immagine YUV422 (Y ogni 2 byte)."""
    g = bytearray(COL * RIG)
    dx, dy = w // COL, h // RIG
    xs = [dx * k // 8 * 2 for k in (1, 3, 5, 7)]
    ys = [dy * k // 8 for k in (1, 3, 5, 7)]
    i = 0
    for r in range(RIG):
        righe = [(r * dy + y) * w * 2 for y in ys]
        for c in range(COL):
            s = 0
            for q in righe:
                q += c * dx * 2
                for x in xs:
                    s += buf[q + x]
            g[i] = s >> 4
            i += 1
    return g


def diverse(a, b, soglie):
    """Caselle cambiate tra due impronte (non conta un po' di luce in piu' ovunque); None = tutto da rivedere."""
    if a is None or type(a) != type(b):
        return None
    if isinstance(b, int):               # impronta = grandezza del JPEG
        return None if abs(b - a) > a * 0.04 else []
    n = len(b)
    d = (sum(b) - sum(a)) // n           # la luce cambiata ovunque allo stesso modo non conta...
    if abs(d) > 25:
        return None                      # ...a meno che non sia tanta (luce accesa o spenta)
    return [i for i in range(n) if abs(b[i] - a[i] - d) > soglie[i]]


def quali(a, b, caselle, soglie):
    """Per il registro, quando ne cambiano poche: casella (riga*20+colonna), differenza e soglia. Serve a
    capire che cosa fa partire le foto a cucina vuota."""
    if a is None or not caselle or len(caselle) > 25:
        return ''
    d = (sum(b) - sum(a)) // len(b)
    return ' luce%+d ' % d + ' '.join('%d%+d/%d' % (i, b[i] - a[i] - d, soglie[i]) for i in caselle)


def impara(soglie, caselle, persone):
    """Dove qualcosa si muove ma l'AI non vede nessuno (tende, riflessi, sole) divento piu' tollerante;
    dove si muovono persone torno sensibile. Con un tetto: chi passa davanti si deve vedere comunque."""
    for i in caselle:
        soglie[i] = max(SOGLIA, soglie[i] - 10) if persone else min(SOGLIA_MAX, soglie[i] + 16)


def apri(**k):
    """Fotocamera con il clock lento; se il sensore non lo accetta, con quello normale."""
    try:
        return Camera(xclk_freq=CLOCK, **k)
    except Exception as e:
        if k['pixel_format'] == PixelFormat.JPEG:
            raise                        # non e' il clock: questo sensore non fa JPEG da solo
        print('Clock lento non accettato:', e)
        return Camera(**k)


class Occhio:
    """Fotocamera: JPEG dal sensore se lo sa fare, altrimenti YUV e JPEG via software (GC0308)."""
    def __init__(self, lab):
        self.enc = self.enc_video = None
        try:
            self.cam = apri(pixel_format=PixelFormat.JPEG, frame_size=FrameSize.VGA, jpeg_quality=QUALITA, fb_count=2)
        except Exception:
            import jpeg
            self.cam = apri(pixel_format=PixelFormat.YUV422, frame_size=FrameSize.VGA, fb_count=1)
            self.w, self.h = self.cam.get_pixel_width(), self.cam.get_pixel_height()
            self.enc = jpeg.Encoder(width=self.w, height=self.h, pixel_format='YCbYCr', quality=QUALITA)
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

    def fotogramma(self):
        """Un fotogramma JPEG per il video (piu' compresso, cosi' viaggia prima)."""
        img = self.cam.capture()
        if not img:
            return None
        if self.enc and not self.enc_video:
            import jpeg
            self.enc_video = jpeg.Encoder(width=self.w, height=self.h, pixel_format='YCbYCr', quality=45)
        return bytes(self.enc_video.encode(img) if self.enc else img)

    def chiudi(self):
        self.cam.deinit()


def partenza():
    """Perche' il programma parte adesso: corrente (mancata o ceduta), riavvio, oppure programma (caricato ora)."""
    if time.ticks_ms() > 60000:          # la scheda era gia' accesa
        return 'programma'
    return 'corrente' if machine.reset_cause() == machine.PWRON_RESET else 'riavvio'


async def main(lab):
    causa = partenza()
    led = Pin(2, Pin.OUT, value=0)
    ms = time.ticks_ms
    passati = lambda t: time.ticks_diff(ms(), t) // 1000      # secondi da t
    S = {'sempre': 600, 'risparmia': False, 'pausa': None, 'guarda': True, 'fatto': False, 'errore': None,
         'video': None, 'ping': 0, 'radio': ms(), 'giu': ms(), 'persone': None}

    def ordini(v):
        S['sempre'] = v.get('sempre', 600)
        S['risparmia'] = v.get('risparmia', False)
        p = v.get('pausa', 0)
        if S['pausa'] is not None and not p:
            S['guarda'] = True           # pausa finita dall'app: guardo subito
        S['pausa'] = time.ticks_add(ms(), p * 1000) if p else None
        if 'video' in v:
            S['ping'] = ms()
            S['video'] = time.ticks_add(ms(), v['video'] * 1000) if v['video'] else None
            led.value(1 if v['video'] else 0)
        if v.get('guarda'):
            S['guarda'] = True
        if v.get('fatto'):
            S['errore'] = v.get('errore')
            S['persone'] = v.get('persone')
            S['fatto'] = True

    async def aspetta(quanto):
        """Aspetta un momento; se il video e' acceso, intanto manda un fotogramma."""
        if S['video'] is not None and (S['pausa'] is not None or not lab.ws_ok or time.ticks_diff(S['video'], ms()) <= 0):
            S['video'] = None
            led.value(0)
        if S['video'] is None:
            await asyncio.sleep_ms(quanto)
            return
        if not lab.net_q:                # il fotogramma di prima e' partito
            if passati(S['ping']) >= 15:   # con la coda sempre piena il runtime non riesce a mandare il suo
                S['ping'] = ms()
                lab.net_q.append((1, b'{"t":"ping"}'))
            try:
                f = occhio.fotogramma()
                if f:
                    lab.net_q.append((2, b'V' + f))
            except Exception as e:
                lab.log('Video:', e)
                S['video'] = None
                led.value(0)
        await asyncio.sleep_ms(40)

    def radio():
        """Wi-Fi e Bluetooth usano a turno la stessa antenna: mentre il ponte risponde la scheda non si
        annuncia via Bluetooth; se resta scollegata per un minuto torna visibile, per poterla sistemare."""
        S['radio'] = ms()
        if lab.ws_ok:
            S['giu'] = ms()
        if not lab.ble or lab.ble.conns:
            return
        try:
            if lab.ws_ok:
                lab.ble.ble.gap_advertise(None)
            elif passati(S['giu']) >= 60:
                lab.ble.adv()
        except Exception as e:
            print('Bluetooth:', e)

    lab.on('cucina', ordini)
    lab.on('foto', lambda v: S.update(guarda=True))           # /foto da Telegram
    occhio = Occhio(lab)
    normale = lab._frame
    lab._frame = lambda d, op=1: pacchetto(d, op, normale)
    soglie = bytearray([SOGLIA] * (COL * RIG))
    impronta = None                      # l'ultima scena vista dall'AI
    ultima = ms()
    collegata = False
    avvio = True
    guasti = 0
    try:
        while True:
            await aspetta(200)
            if passati(S['radio']) >= 5:
                radio()
            if not lab.ws_ok:
                collegata = False
                continue
            if not collegata:            # accensione o ricollegamento: chiedo gli ordini al ponte
                collegata = True
                lab.net_q.append((1, ('{"t":"cucina","ver":%d%s}' % (VER, ',"avvio":"%s"' % causa if avvio else '')).encode()))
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
                    machine.reset()
                await asyncio.sleep(2)
                continue
            fa = passati(ultima)
            caselle = diverse(impronta, nuova, soglie)
            mossa = caselle is None or len(caselle) >= CASELLE
            if not (S['guarda'] or fa >= S['sempre'] or (not S['risparmia'] and fa >= PAUSA_AI and mossa)):
                continue
            if mossa and caselle and not S['guarda'] and fa < S['sempre']:
                try:                     # sfarfallio e disturbi durano un attimo: li scarto con un secondo scatto
                    img, nuova = occhio.guarda()
                except Exception:
                    continue
                poi = diverse(impronta, nuova, soglie)
                if poi is not None:
                    if len(poi) < CASELLE or len(set(poi) & set(caselle)) < CASELLE // 2:
                        continue
                    caselle = poi
            if caselle is None or len(caselle) >= SPOSTATA:
                for i in range(len(soglie)):
                    soglie[i] = SOGLIA
            if fa >= 600 and not mossa:  # tutto fermo da un pezzo: piano piano torno sensibile ovunque
                for i in range(len(soglie)):
                    soglie[i] = max(SOGLIA, soglie[i] - 2)
            S.update(guarda=False, fatto=False, errore=None, persone=None)
            led.value(1)
            img = occhio.jpeg(img)
            peso = len(img)
            nota = quali(impronta, nuova, caselle, soglie)
            lab.foto(img)
            img = None
            lab.net_q.append((1, b'{"t":"vedi","modo":"cucina"}'))
            inizio = ultima = ms()
            while not S['fatto'] and lab.ws_ok and passati(inizio) < ATTESA_AI:
                if peso and not lab.net_q:   # partita: annoto quanto ci ha messo (finisce nel registro del ponte)
                    lab.log('Invio: %d kB in %.1f s, caselle %s%s' % (peso // 1000, time.ticks_diff(ms(), inizio) / 1000,
                                                                  '-' if caselle is None else len(caselle), nota))
                    peso = 0
                await aspetta(100)
            led.value(1 if S['video'] is not None else 0)
            if S['fatto'] and not S['errore']:
                impronta = nuova
                if mossa and caselle and len(caselle) < SPOSTATA and S['persone'] is not None:
                    impara(soglie, caselle, S['persone'])
            else:                        # non analizzata: la scena resta «nuova» e ci riprovo
                impronta = None
                lab.log('Analisi non riuscita:', S['errore'] or 'nessuna risposta')
            while passati(inizio) < 4:   # il ponte accetta una foto ogni 3 secondi
                await aspetta(100)
    finally:
        led.value(0)
        occhio.chiudi()
        lab._frame = normale
        if lab.ble and not lab.ble.conns:
            try:
                lab.ble.adv()            # di nuovo visibile via Bluetooth
            except Exception:
                pass
        lab.send('veglia', 0)            # fermata apposta: niente avviso «non si fa sentire»
