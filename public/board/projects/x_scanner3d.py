# Scanner 3D: stanza (la scheda gira su se stessa) o oggetto (piatto girevole)
# Motore passo-passo 28BYJ-48 + ULN2003: IN1 -> GPIO41, IN2 -> GPIO40, IN3 -> GPIO39, IN4 -> GPIO38
#     + -> 5V, - -> GND.  Stanza: fa girare la piattaforma con scheda e testa.  Oggetto: fa girare il piatto.
# Servo SG90 (inclinazione su/giu' del sensore): segnale -> GPIO42, rosso -> 5V, marrone -> GND
# Sensore laser VL53L1X sulla squadretta del servo: VIN -> 3V3, GND, SDA -> GPIO21, SCL -> GPIO47
# La fotocamera della scheda colora i punti e scatta le foto per la ricostruzione con l'AI (nel telefono):
# deve guardare nella stessa direzione del sensore.
#
# La scheda misura (angolo orizzontale, angolo verticale, distanza, colore) e manda i punti
# alla PWA, che li trasforma in 3D, li mostra e li esporta (PLY/OBJ).
from machine import Pin, PWM, I2C
import time, asyncio, math, binascii

# ---------------------------------------------------------------- regolazioni
PASSI_GIRO = 4096        # 28BYJ-48 a mezzo passo
STANZA_EL = (-30, 60)    # da quanto in basso a quanto in alto guarda nella stanza (gradi)

cfg = {'modo': 'stanza', 'passo': 5, 'raggio': 20, 'h_sensore': 8, 'h_oggetto': 15,
       'colori': True, 'capovolta': False, 'inverti_tilt': False,
       'foto_ai': True,     # una foto ogni 'foto_ogni' gradi per la ricostruzione densa con l'AI
       'foto_ogni': 30,
       'fov': 42}           # campo visivo verticale della fotocamera (gradi)
avvia = False
ferma = False
gira = 0                 # rotazione a mano richiesta (gradi)
tilt_prova = None        # inclinazione di prova richiesta (gradi)


# ---------------------------------------------------------------- sensore laser VL53L1X
# Configurazione di base dall'API ULD di ST (via openmv/vl53l1x e drakxtwo/vl53l1x_pico, licenza MIT)
_CFG = bytes([
    0x00, 0x00, 0x00, 0x01, 0x02, 0x00, 0x02, 0x08, 0x00, 0x08, 0x10, 0x01, 0x01, 0x00, 0x00, 0x00,
    0x00, 0xff, 0x00, 0x0F, 0x00, 0x00, 0x00, 0x00, 0x00, 0x20, 0x0b, 0x00, 0x00, 0x02, 0x0a, 0x21,
    0x00, 0x00, 0x05, 0x00, 0x00, 0x00, 0x00, 0xc8, 0x00, 0x00, 0x38, 0xff, 0x01, 0x00, 0x08, 0x00,
    0x00, 0x01, 0xdb, 0x0f, 0x01, 0xf1, 0x0d, 0x01, 0x68, 0x00, 0x80, 0x08, 0xb8, 0x00, 0x00, 0x00,
    0x00, 0x0f, 0x89, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0x0f, 0x0d, 0x0e, 0x0e, 0x00,
    0x00, 0x02, 0xc7, 0xff, 0x9B, 0x00, 0x00, 0x00, 0x01, 0x01, 0x40])
# stato grezzo del sensore -> 0 se la misura e' buona
_STATO = (255, 255, 255, 5, 2, 4, 1, 7, 3, 0, 255, 255, 9, 13, 255, 255, 255, 255, 10, 6, 255, 255, 11, 12)


class Laser:
    def __init__(self, i2c, addr=0x29):
        self.i2c, self.a = i2c, addr
        if self.r16(0x010F) != 0xEACC:
            raise OSError('VL53L1X non trovato: controlla SDA (GPIO21), SCL (GPIO47) e 3V3')
        t = time.ticks_ms()
        while not self.r8(0x00E5) & 1:          # aspetta l'avvio del sensore
            if time.ticks_diff(time.ticks_ms(), t) > 1000:
                raise OSError('VL53L1X non si avvia')
            time.sleep_ms(5)
        self.i2c.writeto_mem(self.a, 0x2D, _CFG, addrsize=16)
        self.w16(0x001E, self.r16(0x0022) * 4)
        time.sleep_ms(100)
        self.modo(False)

    def r8(self, reg):
        return self.i2c.readfrom_mem(self.a, reg, 1, addrsize=16)[0]

    def r16(self, reg):
        d = self.i2c.readfrom_mem(self.a, reg, 2, addrsize=16)
        return d[0] << 8 | d[1]

    def w8(self, reg, v):
        self.i2c.writeto_mem(self.a, reg, bytes([v & 0xFF]), addrsize=16)

    def w16(self, reg, v):
        self.i2c.writeto_mem(self.a, reg, bytes([(v >> 8) & 0xFF, v & 0xFF]), addrsize=16)

    def w32(self, reg, v):
        self.i2c.writeto_mem(self.a, reg, bytes([(v >> 24) & 0xFF, (v >> 16) & 0xFF, (v >> 8) & 0xFF, v & 0xFF]), addrsize=16)

    def modo(self, vicino):
        """vicino=True: distanze corte (fino a ~1,3 m, oggetti); False: lunghe (fino a ~4 m, stanza).
        Tempo di misura 50 ms e fascio stretto (ROI 4x4 per gli oggetti, 8x8 per la stanza)."""
        self.w8(0x0087, 0x00)                    # ferma le misure
        if vicino:
            self.w8(0x004B, 0x14); self.w8(0x0060, 0x07); self.w8(0x0063, 0x05); self.w8(0x0069, 0x38)
            self.w16(0x0078, 0x0705); self.w16(0x007A, 0x0606)
            self.w16(0x005E, 0x01AE); self.w16(0x0061, 0x01E8)
            self.w8(0x0080, 0x33)
        else:
            self.w8(0x004B, 0x0A); self.w8(0x0060, 0x0F); self.w8(0x0063, 0x0D); self.w8(0x0069, 0xB8)
            self.w16(0x0078, 0x0F0D); self.w16(0x007A, 0x0E0E)
            self.w16(0x005E, 0x00AD); self.w16(0x0061, 0x00C6)
            self.w8(0x0080, 0x77)
        self.w8(0x007F, 199)                     # centro del fascio
        pll = self.r16(0x00DE) & 0x3FF
        self.w32(0x006C, int(pll * 55 * 1.075))  # una misura ogni 55 ms
        self.w8(0x0086, 0x01)
        self.w8(0x0087, 0x40)                    # riparte

    def pronta(self):
        return self.r8(0x0031) & 1 == 1

    async def _aspetta(self):
        t = time.ticks_ms()
        while not self.pronta():
            if time.ticks_diff(time.ticks_ms(), t) > 300:
                return False
            await asyncio.sleep_ms(3)
        return True

    async def misura(self):
        """Distanza in mm di una misura fatta tutta da adesso in poi (-1 se niente)."""
        self.w8(0x0086, 0x01)                    # scarto quella in corso
        if not await self._aspetta():
            return -1
        self.w8(0x0086, 0x01)
        if not await self._aspetta():
            return -1
        d = self.i2c.readfrom_mem(self.a, 0x0089, 17, addrsize=16)
        s = d[0] & 0x1F
        stato = _STATO[s] if s < len(_STATO) else 255
        mm = d[13] << 8 | d[14]
        self.w8(0x0086, 0x01)
        return mm if stato == 0 and mm > 0 else -1


# ---------------------------------------------------------------- motore passo-passo
class Passo:
    SEQ = ((1, 0, 0, 0), (1, 1, 0, 0), (0, 1, 0, 0), (0, 1, 1, 0),
           (0, 0, 1, 0), (0, 0, 1, 1), (0, 0, 0, 1), (1, 0, 0, 1))

    def __init__(self, pins):
        self.b = [Pin(p, Pin.OUT, value=0) for p in pins]
        self.fase = 0
        self.pos = 0        # passi dall'inizio

    async def vai(self, dest, us=1900):
        """Va alla posizione dest (in passi), con pause per lasciar lavorare il Bluetooth."""
        n = 0
        while self.pos != dest:
            d = 1 if dest > self.pos else -1
            self.fase = (self.fase + d) % 8
            for b, v in zip(self.b, self.SEQ[self.fase]):
                b.value(v)
            self.pos += d
            time.sleep_us(us)
            n += 1
            if n % 24 == 0:
                await asyncio.sleep_ms(0)

    def spegni(self):
        for b in self.b:
            b.value(0)


# ---------------------------------------------------------------- fotocamera (solo per i colori)
def apri_camera(lab):
    try:
        from camera import Camera, PixelFormat, FrameSize
    except ImportError:
        lab.log('Firmware senza fotocamera: punti senza colore')
        return None, None
    for pf, fmt in ((PixelFormat.RGB565, 'rgb'), (PixelFormat.YUV422, 'yuv'), (PixelFormat.GRAYSCALE, 'gray')):
        for fs in (FrameSize.VGA, FrameSize.QVGA):
            try:
                cam = Camera(pixel_format=pf, frame_size=fs, fb_count=1)
                lab.log('Fotocamera', cam.get_sensor_name(), 'in', fmt, cam.get_pixel_width(), 'x', cam.get_pixel_height())
                return cam, fmt
            except Exception as e:
                lab.log('Fotocamera: formato', fmt, 'non usabile:', e)
    return None, None


def codificatore(cam, fmt):
    """JPEG via software dai pixel grezzi (cosi' la stessa foto serve per i colori e per l'AI)."""
    try:
        import jpeg
        return jpeg.Encoder(width=cam.get_pixel_width(), height=cam.get_pixel_height(),
                            pixel_format={'rgb': 'RGB565_BE', 'yuv': 'YCbYCr', 'gray': 'GRAY'}[fmt], quality=80)
    except Exception:
        return None


async def manda_foto(lab, enc, img, idx, az):
    """Manda una foto JPEG al telefono a pezzi (funziona via Bluetooth, USB e Internet)."""
    jp = enc.encode(img)
    PEZZO = 1800
    n = (len(jp) + PEZZO - 1) // PEZZO
    for k in range(n):
        d = binascii.b2a_base64(jp[k * PEZZO:(k + 1) * PEZZO]).decode().strip()
        lab.send('foto3d', {'i': idx, 'az': int(az * 10), 'k': k, 'n': n, 'd': d})
        await asyncio.sleep_ms(15)
    return len(jp)


def colore(img, fmt, w, h, x, y):
    """Colore medio (0xRRGGBB) di un quadratino 5x5 intorno a (x, y)."""
    r = g = b = n = 0
    for yy in range(max(0, y - 2), min(h, y + 3)):
        for xx in range(max(0, x - 2), min(w, x + 3)):
            if fmt == 'rgb':
                i = (yy * w + xx) * 2
                v = img[i] << 8 | img[i + 1]                 # RGB565 big-endian
                r += (v >> 11) * 255 // 31
                g += ((v >> 5) & 63) * 255 // 63
                b += (v & 31) * 255 // 31
            elif fmt == 'yuv':
                i = (yy * w + (xx & ~1)) * 2                 # Y0 U Y1 V
                Y = img[i + 2 * (xx & 1)]
                U = img[i + 1] - 128
                V = img[i + 3] - 128
                r += max(0, min(255, Y + (V * 359 >> 8)))
                g += max(0, min(255, Y - ((U * 88 + V * 183) >> 8)))
                b += max(0, min(255, Y + (U * 454 >> 8)))
            else:
                Y = img[yy * w + xx]
                r += Y; g += Y; b += Y
            n += 1
    if not n:
        return -1
    return (r // n) << 16 | (g // n) << 8 | (b // n)


# ---------------------------------------------------------------- comandi dalla PWA
def scelta():
    return ('Stanza' if cfg['modo'] == 'stanza' else 'Oggetto') + ' · passo %s°' % cfg['passo']


def imposta(lab, k):
    def f(v):
        cfg[k] = v
        if k in ('modo', 'passo'):
            lab.send('scelta', scelta())
    return f


def on_avvia(v):
    global avvia, ferma
    avvia, ferma = True, False


def on_ferma(v):
    global ferma
    ferma = True


def on_gira(v):
    global gira
    gira += int(v)


def on_tilt(v):
    global tilt_prova
    tilt_prova = int(v)


# ---------------------------------------------------------------- scansione
def angoli_el():
    p = cfg['passo']
    if cfg['modo'] == 'stanza':
        lo, hi = STANZA_EL
    else:
        R = max(5, cfg['raggio'])
        hs = cfg['h_sensore']
        lo = math.degrees(math.atan2(-hs, R)) - 4                       # base dell'oggetto
        hi = math.degrees(math.atan2(cfg['h_oggetto'] - hs, R * 0.6)) + 4   # cima, anche sul bordo vicino
        lo, hi = max(-60, lo), min(70, hi)
    n = max(2, int((hi - lo) / p) + 1)
    return [lo + i * (hi - lo) / (n - 1) for i in range(n)]


async def scansione(lab, laser, motore, servo_el, cam, fmt, enc):
    global ferma
    p = max(1, int(cfg['passo']))
    els = angoli_el()
    ncol = int(round(360 / p))
    oggetto = cfg['modo'] == 'oggetto'
    laser.modo(oggetto)
    totale, trovati = ncol * len(els), 0
    fotoai = bool(cam and enc and cfg['foto_ai'])
    ogni = max(p, int(cfg['foto_ogni']))
    lab.send('scan', {'modo': cfg['modo'], 'passo': p, 'R': cfg['raggio'] * 10, 'hs': cfg['h_sensore'] * 10,
                      'n': totale, 'id': time.ticks_ms(), 'fov': cfg['fov'], 'foto_ogni': ogni})
    nfoto, ultima = 0, -1
    lab.send('stato', 'In scansione…')
    W = H = 0
    if cam:
        W, H = cam.get_pixel_width(), cam.get_pixel_height()
    k = math.tan(math.radians(cfg['fov'] / 2))
    t0 = time.ticks_ms()
    el_prec = None
    for i in range(ncol):
        if ferma:
            break
        az = i * p
        await motore.vai(round(az * PASSI_GIRO / 360))
        img = None
        scatta = fotoai and int(az // ogni) != ultima
        if cam and (cfg['colori'] or scatta):
            await asyncio.sleep_ms(120)              # la piattaforma smette di oscillare
            try:
                cam.capture()                        # la prima puo' essere vecchia
                img = cam.capture()
            except Exception as e:
                lab.log('Foto non riuscita:', e)
        if scatta and img is not None:
            ultima = int(az // ogni)
            try:
                await manda_foto(lab, enc, img, nfoto, az)
                nfoto += 1
            except Exception as e:
                lab.log('Foto per l’AI non inviata:', e)
        if not cfg['colori']:
            img = None
        punti = []
        fila = els if i % 2 == 0 else els[::-1]      # a serpentina: il servo fa meno strada
        for el in fila:
            if ferma:
                break
            await servo_el(el)
            if el_prec is not None:
                await asyncio.sleep_ms(40 + int(abs(el - el_prec) * 3))
            else:
                await asyncio.sleep_ms(400)
            el_prec = el
            mm = await laser.misura()
            if mm < 0:
                continue
            rgb = -1
            if img is not None:
                y = int(H / 2 - math.tan(math.radians(el)) / k * H / 2)
                if 0 <= y < H:
                    if cfg['capovolta']:
                        y = H - 1 - y
                    rgb = colore(img, fmt, W, H, W // 2, y)
            punti.append([int(az * 10), int(el * 10), mm, rgb])
        trovati += len(punti)
        lab.send('p3d', punti)
        pct = (i + 1) * 100 // ncol
        resto = time.ticks_diff(time.ticks_ms(), t0) * (ncol - i - 1) // (i + 1) // 1000
        lab.send('progresso', pct)
        lab.send('stato', 'In scansione… %d%% · mancano circa %d min %02d s' % (pct, resto // 60, resto % 60))
        img = None
    fermata = ferma
    lab.send('stato', 'Torno all’inizio…')
    await servo_el(0)
    await motore.vai(0)                              # torna indietro: i cavi non si attorcigliano
    motore.spegni()
    ferma = False
    lab.send('scan', {'fine': True, 'punti': trovati, 'fermata': fermata, 'foto': nfoto})
    lab.send('stato', ('Fermata: ' if fermata else 'Finita: ') + '%d punti' % trovati)
    lab.log('Scansione', 'fermata' if fermata else 'finita', '-', trovati, 'punti in', time.ticks_diff(time.ticks_ms(), t0) // 1000, 's')


async def main(lab):
    global avvia, gira, tilt_prova
    for k in ('modo', 'passo', 'raggio', 'h_sensore', 'h_oggetto', 'colori', 'capovolta', 'inverti_tilt', 'foto_ai', 'fov'):
        lab.on(k, imposta(lab, k))
    lab.on('avvia', on_avvia)
    lab.on('ferma', on_ferma)
    lab.on('gira', on_gira)
    lab.on('tilt', on_tilt)

    servo = PWM(Pin(42), freq=50)
    motore = Passo((41, 40, 39, 38))
    cam = None

    async def servo_el(el):
        a = 90 - el if cfg['inverti_tilt'] else 90 + el
        servo.duty_ns(500000 + int(max(0, min(180, a)) * 2000000 / 180))

    try:
        await servo_el(0)
        laser = Laser(I2C(0, sda=Pin(21), scl=Pin(47), freq=400000))
        lab.log('Sensore laser VL53L1X pronto')
        cam, fmt = apri_camera(lab)
        enc = codificatore(cam, fmt) if cam else None
        if cam and not enc:
            lab.log('Encoder JPEG non disponibile: niente foto per l’AI')
        lab.send('stato', 'Pronto: premi «Avvia la scansione»')
        lab.send('scelta', scelta())
        while True:
            if avvia:
                avvia = False
                await scansione(lab, laser, motore, servo_el, cam, fmt, enc)
            elif gira:
                g, gira = gira, 0
                await motore.vai(motore.pos + round(g * PASSI_GIRO / 360))
                motore.pos = 0                       # la nuova posizione diventa l'inizio
                motore.spegni()
            elif tilt_prova is not None:
                await servo_el(tilt_prova)
                tilt_prova = None
            else:
                mm = await laser.misura()            # distanza dal vivo, per montare e puntare
                lab.send('dist', round(mm / 10, 1) if mm > 0 else '—')
                await asyncio.sleep_ms(250)
    finally:
        motore.spegni()
        servo.deinit()
        if cam:
            cam.deinit()
