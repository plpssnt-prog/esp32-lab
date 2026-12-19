# Orologio da Internet con meteo: ora sul display a 4 cifre, data e meteo sul display LCD 16x2.
# Scheda: ESP32 DevKit "classica" (ESP32-WROOM-32). Ora da Internet (NTP), meteo da Open-Meteo
# (gratis, senza chiave), aggiornato ogni 15 minuti.
#
# Display a 4 cifre 5641AS (catodo comune, senza chip): niente transistor. Le resistenze da 220 ohm
# stanno sulle 4 cifre e il programma accende UN SEGMENTO ALLA VOLTA (8 passi, 125 volte al secondo):
# ogni cifra porta la corrente di un solo LED e tutte le cifre hanno la stessa luce.
# Il display usa i piedini sul lato destro della scheda, l'LCD quelli sul lato sinistro.
#   segmenti a b c d e f g dp -> GPIO 19 22 16 5 18 21 4 17 (diretti)
#   cifre 1 2 3 4             -> GPIO 13 15 2 23 (ognuna tramite 220 ohm)
# Display LCD 1602 (senza modulo I2C), 4 bit:
#   RS GPIO32, E GPIO33, D4 GPIO25, D5 GPIO26, D6 GPIO27, D7 GPIO14, RW a GND,
#   VSS GND, VDD 5V, V0 al centrale del potenziometro (contrasto), A 5V tramite 220 ohm, K GND.
from machine import Pin, Timer, mem32
import asyncio, time, json, socket, sys

FILE = 'orologio.json'
CFG = {'citta': 'Lucca', 'lat': 43.84, 'lon': 10.50, 'luce': 5, 'pagina': 5, 'notte': True}
GIORNI = ('Lun', 'Mar', 'Mer', 'Gio', 'Ven', 'Sab', 'Dom')
MESI = ('Gennaio', 'Febbraio', 'Marzo', 'Aprile', 'Maggio', 'Giugno', 'Luglio', 'Agosto',
        'Settembre', 'Ottobre', 'Novembre', 'Dicembre')
METEO = {0: 'Sereno', 1: 'Quasi sereno', 2: 'Poco nuvoloso', 3: 'Coperto', 45: 'Nebbia', 48: 'Nebbia gelata',
         51: 'Pioviggine', 53: 'Pioviggine', 55: 'Pioviggine', 56: 'Pioviggine gel.', 57: 'Pioviggine gel.',
         61: 'Pioggia debole', 63: 'Pioggia', 65: 'Pioggia forte', 66: 'Pioggia gelata', 67: 'Pioggia gelata',
         71: 'Neve debole', 73: 'Neve', 75: 'Neve forte', 77: 'Nevischio', 80: 'Rovesci', 81: 'Rovesci',
         82: 'Rovesci forti', 85: 'Rovesci di neve', 86: 'Rovesci di neve', 95: 'Temporale',
         96: 'Temporale grandine', 99: 'Temporale grandine'}

# ---------------------------------------------------------------- display a 4 cifre
SEG = (19, 22, 16, 5, 18, 21, 4, 17)            # a b c d e f g dp
DIG = (13, 15, 2, 23)                           # cifra 1..4 (catodi, tramite 220 ohm)
CIFRE = {'0': 0x3F, '1': 0x06, '2': 0x5B, '3': 0x4F, '4': 0x66, '5': 0x6D, '6': 0x7D, '7': 0x07,
         '8': 0x7F, '9': 0x6F, '-': 0x40, ' ': 0, 'E': 0x79, 'r': 0x50, 'o': 0x5C, 'n': 0x54, 'C': 0x39}
# registri per scrivere piu' piedini insieme (veloce): ESP32 classica, altrimenti ESP32-S3
if 'ESP32S3' in sys.implementation._machine:
    W1TS, W1TC = 0x60004008, 0x6000400C
else:
    W1TS, W1TC = 0x3FF44008, 0x3FF4400C
for g in SEG + DIG:
    Pin(g, Pin.OUT, value=0)
TUTTI_SEG = 0
for g in SEG:
    TUTTI_SEG |= 1 << g
TUTTE_CIFRE = 0
for g in DIG:
    TUTTE_CIFRE |= 1 << g
D = {'passi': [], 'i': 0}


def mostra(testo, punti=()):
    """testo di 4 caratteri; punti = posizioni (0..3) con il punto acceso."""
    codici = [CIFRE.get(ch, 0) for ch in (testo + '    ')[:4]]
    for p in punti:
        codici[p] |= 0x80
    passi = []
    for s, g in enumerate(SEG):
        accese = 0                               # catodi a 0 = cifra accesa per questo segmento
        for k, c in enumerate(codici):
            if c & (1 << s):
                accese |= 1 << DIG[k]
        passi.append((1 << g, TUTTE_CIFRE & ~accese, accese))
    buio = 24 if CFG['luce'] <= 1 else (12, 6, 2, 0)[min(3, CFG['luce'] - 2)]
    if S.get('notturno'):
        buio = max(buio, 12)
    passi += [(0, TUTTE_CIFRE, 0)] * buio       # passi spenti: luce piu' bassa
    D['passi'] = passi


def passo(_):
    pa = D['passi']
    if not pa:
        return
    i = D['i'] + 1
    if i >= len(pa):
        i = 0
    D['i'] = i
    seg, alte, basse = pa[i]
    mem32[W1TC] = TUTTI_SEG                      # prima spengo tutto (niente ombre)
    mem32[W1TS] = alte
    mem32[W1TC] = basse
    if seg:
        mem32[W1TS] = seg


# ---------------------------------------------------------------- display LCD 1602 (4 bit)
class LCD:
    ACCENTI = {'à': 'a', 'è': 'e', 'é': 'e', 'ì': 'i', 'ò': 'o', 'ù': 'u', '°': '\xdf'}

    def __init__(self, rs, e, d):
        self.rs, self.e = Pin(rs, Pin.OUT, value=0), Pin(e, Pin.OUT, value=0)
        self.d = [Pin(x, Pin.OUT, value=0) for x in d]
        self.righe = ['', '']
        time.sleep_ms(50)
        for t in (5, 1, 1):
            self._mezzo(3)
            time.sleep_ms(t)
        self._mezzo(2)
        for c in (0x28, 0x0C, 0x06, 0x01):      # 4 bit 2 righe, display acceso, avanti, cancella
            self._byte(c, 0)
        time.sleep_ms(2)

    def _mezzo(self, n):
        for i in range(4):
            self.d[i].value((n >> i) & 1)
        self.e.value(1)
        time.sleep_us(1)
        self.e.value(0)
        time.sleep_us(40)

    def _byte(self, b, rs):
        self.rs.value(rs)
        self._mezzo(b >> 4)
        self._mezzo(b & 15)

    def riga(self, r, testo):
        t = ''.join(self.ACCENTI.get(ch, ch) for ch in testo)
        t = (t + ' ' * 16)[:16]
        if t == self.righe[r]:
            return
        self.righe[r] = t
        self._byte(0x80 | (0x40 if r else 0), 0)
        for ch in t:
            o = ord(ch)
            self._byte(o if o < 256 else 63, 1)


# ---------------------------------------------------------------- ora e Internet
S = {'meteo': None, 'offset': None, 'agg': 0, 'errore': '', 'notturno': False}


def ora_italia(t):
    """Ora italiana (CET/CEST) da un tempo UTC: serve finche' non arriva il fuso dal meteo."""
    y = time.localtime(t)[0]

    def ultima_domenica(mese):
        for g in range(31, 24, -1):
            s = time.mktime((y, mese, g, 1, 0, 0, 0, 0))
            if time.localtime(s)[6] == 6:
                return s
    return 7200 if ultima_domenica(3) <= t < ultima_domenica(10) else 3600


def adesso():
    t = time.time()
    return time.localtime(t + (S['offset'] if S['offset'] is not None else ora_italia(t)))


def url_codifica(s):
    out = ''
    for b in s.encode():
        ch = chr(b)
        out += ch if ch.isalpha() or ch.isdigit() or ch in '-_.' else '%%%02X' % b
    return out


async def http_json(host, path):
    """GET in HTTP semplice (poca memoria, va bene sulla ESP32 classica); se non va, HTTPS."""
    for tls in (False, True):
        s = None
        try:
            ai = socket.getaddrinfo(host, 443 if tls else 80)[0][-1]
            s = socket.socket()
            s.settimeout(10)
            s.connect(ai)
            if tls:
                import ssl
                s = ssl.wrap_socket(s, server_hostname=host)
            s.write(('GET %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: ESP32-Lab\r\nConnection: close\r\n\r\n'
                     % (path, host)).encode())
            dati = b''
            while True:
                b = s.read(512)
                if not b:
                    break
                dati += b
                await asyncio.sleep_ms(0)
            s.close()
            testa, _, corpo = dati.partition(b'\r\n\r\n')
            if b' 200 ' not in testa.split(b'\r\n')[0]:
                raise OSError('risposta ' + testa.split(b'\r\n')[0].decode())
            return json.loads(corpo.decode())
        except Exception as e:
            err = e
            try:
                s.close()
            except Exception:
                pass
    raise OSError('%s: %s' % (host, err))


async def cerca_citta(lab, nome):
    d = await http_json('geocoding-api.open-meteo.com',
                        '/v1/search?count=1&language=it&format=json&name=' + url_codifica(nome))
    r = (d.get('results') or [None])[0]
    if not r:
        lab.log('Città non trovata: ' + nome)
        return False
    CFG['citta'], CFG['lat'], CFG['lon'] = r['name'], round(r['latitude'], 3), round(r['longitude'], 3)
    lab.log('Città: %s (%s) %.2f, %.2f' % (r['name'], r.get('admin1') or r.get('country', ''), CFG['lat'], CFG['lon']))
    salva()
    return True


async def scarica_meteo():
    path = ('/v1/forecast?latitude=%s&longitude=%s&timezone=auto&forecast_days=2'
            '&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m'
            '&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset'
            % (CFG['lat'], CFG['lon']))
    d = await http_json('api.open-meteo.com', path)
    S['offset'] = d.get('utc_offset_seconds', S['offset'])
    S['meteo'] = d
    S['agg'] = time.time()


def salva():
    try:
        with open(FILE, 'w') as f:
            json.dump(CFG, f)
    except OSError:
        pass


# ---------------------------------------------------------------- pagine dell'LCD
def hhmm(iso):
    return iso[-5:] if iso else '--:--'


def pagine(t):
    m = S['meteo']
    data = '%s %d %s' % (GIORNI[t[6]], t[2], MESI[t[1] - 1])
    if not m:
        return [(data, S['errore'] or 'Meteo in arrivo')]
    c, g = m['current'], m['daily']
    desc = METEO.get(c['weather_code'], 'Codice %d' % c['weather_code'])
    p = [(data, '%d°C %s' % (round(c['temperature_2m']), desc))]

    def prev(i, nome):
        pr = g['precipitation_probability_max'][i]
        return '%s %d/%d° %s' % (nome, round(g['temperature_2m_min'][i]), round(g['temperature_2m_max'][i]),
                                  ('%d%%' % pr) if pr is not None else '')
    p.append((prev(0, 'Oggi  '), prev(1, 'Domani')))
    p.append(('Domani:', METEO.get(g['weather_code'][1], '')))
    p.append(('Percepiti %d°C' % round(c['apparent_temperature']),
              'Umid.%d%% %dkm/h' % (c['relative_humidity_2m'], round(c['wind_speed_10m']))))
    p.append(('Alba     ' + hhmm(g['sunrise'][0]), 'Tramonto ' + hhmm(g['sunset'][0])))
    return p


# ---------------------------------------------------------------- programma
async def main(lab):
    try:
        with open(FILE) as f:
            CFG.update(json.load(f))
    except Exception:
        pass
    lcd = LCD(32, 33, (25, 26, 27, 14))
    lcd.riga(0, 'ESP32 Lab')
    lcd.riga(1, 'Orologio e meteo')
    mostra('----')
    tim = Timer(0)
    tim.init(mode=Timer.PERIODIC, period=1, callback=passo)
    rich = []
    lab.on('citta', lambda v: rich.append(('citta', str(v or '').strip())))
    lab.on('aggiorna', lambda v: rich.append(('aggiorna', 1)))

    def imposta(k, conv):
        def f(v):
            CFG[k] = conv(v)
            salva()
            S['ridisegna'] = True
        return f
    lab.on('luce', imposta('luce', int))
    lab.on('pagina', imposta('pagina', int))
    lab.on('notte', imposta('notte', bool))
    lab.send('luce', CFG['luce'])
    lab.send('pagina', CFG['pagina'])
    lab.send('notte', CFG['notte'])
    lab.send('luogo', CFG['citta'])

    try:
        while not await lab.wifi():
            lcd.riga(0, 'Wi-Fi non')
            lcd.riga(1, 'collegato...')
            mostra('no  ')
            await asyncio.sleep(10)
        lcd.riga(0, 'Ora da Internet')
        lcd.riga(1, '...')
        import ntptime
        sinc = 0
        for _ in range(5):
            try:
                ntptime.settime()
                sinc = time.time()
                break
            except Exception:
                await asyncio.sleep(2)
        if not sinc:
            lab.log('Ora da Internet non disponibile: riprovo tra poco')
        ultimo_meteo = -10 ** 9
        pag, pag_t, prima = 0, 0, None
        while True:
            ora = time.time()
            # richieste dal telefono
            while rich:
                k, v = rich.pop(0)
                if k == 'citta' and v:
                    lcd.riga(0, 'Cerco ' + v)
                    lcd.riga(1, '')
                    try:
                        if await cerca_citta(lab, v):
                            lab.send('luogo', CFG['citta'])
                            ultimo_meteo = -10 ** 9
                    except Exception as e:
                        lab.log('Ricerca della città non riuscita:', e)
                elif k == 'aggiorna':
                    ultimo_meteo = -10 ** 9
            # ora esatta ogni 6 ore, meteo ogni 15 minuti
            if not sinc or ora - sinc > 6 * 3600:
                try:
                    ntptime.settime()
                    sinc = time.time()
                except Exception:
                    pass
            if ora - ultimo_meteo > 900 and sinc:
                ultimo_meteo = ora
                try:
                    await scarica_meteo()
                    S['errore'] = ''
                    t = adesso()
                    lab.send('agg', '%02d:%02d' % (t[3], t[4]))
                    c = S['meteo']['current']
                    lab.send('meteo', '%d°C %s · umidità %d%% · vento %d km/h' % (
                        round(c['temperature_2m']), METEO.get(c['weather_code'], ''),
                        c['relative_humidity_2m'], round(c['wind_speed_10m'])))
                    lab.send('temp', round(c['temperature_2m'], 1))
                    g = S['meteo']['daily']
                    lab.send('prev', 'Domani %s, %d–%d°C' % (METEO.get(g['weather_code'][1], ''),
                                                            round(g['temperature_2m_min'][1]),
                                                            round(g['temperature_2m_max'][1])))
                except Exception as e:
                    S['errore'] = 'Meteo: errore'
                    lab.log('Meteo non scaricato:', e)
                    ultimo_meteo = ora - 900 + 120          # riprovo tra 2 minuti

            t = adesso()
            if sinc:
                S['notturno'] = CFG['notte'] and (t[3] >= 23 or t[3] < 7)
                chiave = (t[3], t[4], t[5] % 2, S['notturno'], CFG['luce'])
                if chiave != prima or S.pop('ridisegna', False):
                    prima = chiave
                    mostra('%2d%02d' % (t[3], t[4]), (1,) if t[5] % 2 == 0 else ())
                    lab.send('ora', '%02d:%02d:%02d' % (t[3], t[4], t[5]))
            # LCD: una pagina ogni CFG['pagina'] secondi
            if sinc:
                pp = pagine(t)
                if ora - pag_t >= CFG['pagina']:
                    pag, pag_t = (pag + 1) % len(pp), ora
                pag %= len(pp)
                lcd.riga(0, pp[pag][0])
                lcd.riga(1, pp[pag][1])
            await asyncio.sleep_ms(200)
    finally:
        tim.deinit()
        D['passi'] = []
        mem32[W1TC] = TUTTI_SEG
        mem32[W1TC] = TUTTE_CIFRE
