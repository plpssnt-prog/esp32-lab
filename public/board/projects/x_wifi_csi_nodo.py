# Sensore Wi-Fi: scheda aggiuntiva (per il progetto «Sensore Wi-Fi: movimento e presenza»)
# Va su una seconda o terza scheda: ESP32 classica (DevKit, ESP32-WROOM-32) o ESP32-S3.
# Serve il firmware ESP32 Lab con CSI (pagina Scheda, passo 1), il runtime (passo 2),
# lo stesso Wi-Fi della scheda principale e un nome diverso (es. ESP32-Lab-B).
#
# La scheda misura il CSI delle risposte del router e dei pacchetti ESP-NOW delle altre
# schede, e manda alla principale, 2 volte al secondo, quanto si muove ogni linea.
# Calibra insieme alla principale (pulsante «Calibra» nel progetto principale).
# Nessun componente: il LED blu della scheda (GPIO2) lampeggia piano finche' non trova
# la principale, resta acceso quando tutto va, lampeggia veloce durante la calibrazione.
from machine import Pin
from array import array
import asyncio, time, json, binascii, socket, network, gc

try:
    import wificsi
except ImportError:
    wificsi = None

FILE = 'wifinodo.json'
NSC = 52
FINESTRA = 250
PORTA = 5005
SENS = [5]
CFG = {'L': {}}
blu = Pin(2, Pin.OUT, value=0)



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


async def errore(lab, testo):
    """Problema all'avvio: lo scrive e fa 3 lampeggi veloci ogni 2 s, poi si riprova."""
    lab.send('stato', testo)
    lab.log(testo)
    for _ in range(7):
        for _ in range(3):
            blu.value(1); await asyncio.sleep_ms(100)
            blu.value(0); await asyncio.sleep_ms(150)
        await asyncio.sleep_ms(1250)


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
        k = 2 + (10 - SENS[0]) * 0.8          # sensibilita' 10 -> 2 deviazioni, 1 -> 9
        return self.mu + k * max(self.sd, self.mu * 0.1, 0.5)

    def sd_(self):
        return self.dev0 * (1.1 + (10 - SENS[0]) * 0.12) + 1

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


def salva(linee):
    CFG['L'] = {k: l.dati() for k, l in linee.items()}
    try:
        with open(FILE, 'w') as f:
            json.dump(CFG, f)
    except Exception:
        pass


async def main(lab):
    try:
        with open(FILE) as f:
            CFG.update(json.load(f))
    except Exception:
        pass
    S = {'cal': False, 'prov': False, 'fine': 0, 'meta': 0, 'cs': 0, 'princ': None, 'princ_t': 0}
    lab.on('calibra', lambda v: S.update(chiesta=True))

    for _ in range(3):                      # 3 lampeggi: il progetto e' partito
        blu.value(1); await asyncio.sleep_ms(80)
        blu.value(0); await asyncio.sleep_ms(120)
    while wificsi is None:
        await errore(lab, 'Firmware senza sensore Wi-Fi: reinstallalo dalla pagina Scheda (passo 1)')
    while not await lab.wifi():
        await errore(lab, 'Wi-Fi non collegato: imposta lo stesso Wi-Fi della principale (pagina Scheda, passo 3)')
    wlan = network.WLAN(network.STA_IF)
    MIO = binascii.hexlify(wlan.config('mac')).decode()
    a, m = wlan.ifconfig()[0:2]
    bcast = '.'.join(str(int(x) | (~int(y) & 255)) for x, y in zip(a.split('.'), m.split('.')))
    # nome mostrato sulla mappa: se non e' stato cambiato, uno diverso per ogni scheda
    NOME = lab.name if lab.name not in ('ESP32-Lab', '') else 'Scheda ' + MIO[-4:].upper()
    lab.log('Questa scheda: %s (indirizzo %s, Wi-Fi %s)' % (NOME, a, MIO[-6:]))
    gc.collect()
    sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sk.setsockopt(socket.SOL_SOCKET, getattr(socket, 'SO_BROADCAST', 0x20), 1)
    except OSError:
        pass
    sk.bind(('0.0.0.0', PORTA))
    sk.setblocking(False)

    linee = {'R': Linea()}
    if 'R' in CFG['L']:
        linee['R'].carica(CFG['L']['R'])
    altre = {}                              # id -> ms dell'ultimo messaggio

    def canale():
        try:
            return wlan.config('channel')
        except Exception:
            return '?'

    def memoria():
        try:
            import esp32
            h = esp32.idf_heap_info(esp32.HEAP_DATA)
            return 'RAM libera %d KB (blocco max %d KB), Python %d KB' % (
                sum(x[1] for x in h) // 1024, max(x[2] for x in h) // 1024, gc.mem_free() // 1024)
        except Exception:
            return ''

    def avvia():
        gc.collect()
        ok = wificsi.start(hz=50)
        wificsi.mesh(20 if S.get('mesh', True) else 1)
        S['ping'] = ok is not False        # firmware vecchio: None
        S['ping_t'] = time.ticks_ms()
        if S['ping'] and S.get('avvisato'):
            S['avvisato'] = False
            lab.log('Linea verso il router avviata')
        if not S['ping'] and not S.get('avvisato'):
            S['avvisato'] = True
            lab.log('Linea verso il router non avviata (poca memoria o socket): uso solo le linee tra le schede. ' + memoria())

    def aggiorna_peers():
        vivi = sorted(altre)[:4]
        for k in vivi:
            if k not in linee:
                l = Linea(binascii.unhexlify(k))
                if k in CFG['L']:
                    l.carica(CFG['L'][k])
                linee[k] = l
        for k in [k for k in linee if k != 'R' and k not in vivi]:
            del linee[k]
        wificsi.peers([linee[k].mac for k in vivi])

    def calibra(secondi, prov):
        S['cal'], S['prov'] = True, prov
        S['fine'] = time.ticks_add(time.ticks_ms(), secondi * 1000)
        S['meta'] = time.ticks_add(time.ticks_ms(), secondi * 500)
        for l in linee.values():
            l.inizia_cal()

    while True:
        try:
            avvia()
            break
        except (OSError, AttributeError) as e:
            await errore(lab, 'Sensore Wi-Fi non avviato: %s %s' % (e, memoria()))
    try:
        S['mesh'] = await prova_espnow(lab)
    except OSError as e:
        lab.log('Prova del sensore non riuscita:', e)
    lab.log('Scheda aggiuntiva pronta: cerco la scheda principale…')
    if linee['R'].mu is None:
        calibra(20, True)

    giro = 0
    try:
        while True:
            ora = time.ticks_ms()
            # messaggi delle altre schede
            cambiato = False
            for b in ricevi_tutto(sk, S):
                try:
                    d = json.loads(b.decode())
                except (ValueError, UnicodeError):
                    continue
                k = d.get('id')
                if d.get('t') != 'csi' or not k or k == MIO:
                    continue
                if k not in altre:
                    cambiato = True
                altre[k] = ora
                if d.get('main'):
                    if S['princ'] != k:
                        lab.log('Scheda principale trovata:', d.get('n', k))
                    S['princ'], S['princ_t'] = k, ora
                    SENS[0] = d.get('sens', SENS[0])
                    lab.send('principale', d.get('n', k))
                    cs = d.get('cs', 0)
                    if cs and cs != S['cs']:
                        S['cs'] = cs
                        lab.log('Calibrazione insieme alla principale')
                        calibra(max(10, d.get('cd', 30)), False)
            for k in [k for k, t in altre.items() if time.ticks_diff(ora, t) > 8000]:
                del altre[k]
                cambiato = True
                if k == S['princ']:
                    S['princ'] = None
                    lab.send('principale', 'non trovata')
            if cambiato:
                aggiorna_peers()
            if S.pop('chiesta', False):
                calibra(30, False)

            meta = S['cal'] and time.ticks_diff(ora, S['meta']) >= 0
            for l in linee.values():
                l.leggi(S['cal'])
            giro += 1
            if giro % 4 == 0:
                for l in linee.values():
                    l.secondo(S['cal'], meta, False)
                    l.pk_s = l.pk
                    l.pk = 0
                if giro % 60 == 0 and S.get('diag', 0) < 8 and (linee['R'].pk_s == 0 or not S['princ']):
                    S['diag'] = S.get('diag', 0) + 1
                    try:
                        dg = wificsi.diag()
                        cb, corti, altri, vuoti, mac, tx, rx, bssid = dg[:8]
                        extra = ', di cui 11n %d, STBC %d, ultimo MCS %d, RSSI %d' % dg[8:12] if len(dg) >= 12 else ''
                        lab.log('Diagnosi: CSI visti %d (corti %d, da altri %d, vuoti %d; ultimo altro %s%s), router %s, '
                                'ping %d inviati %d risposte, messaggi ricevuti %d via router e %d via ESP-NOW (pacchetti ESP-NOW %s), '
                                'Wi-Fi %d dBm canale %s' % (
                                    cb, corti, altri, vuoti, binascii.hexlify(mac).decode(), extra,
                                    binascii.hexlify(bssid).decode(), tx, rx, S.get('rx', 0), S.get('rx_now', 0),
                                    dg[12] if len(dg) >= 14 else '?',
                                    wlan.status('rssi'), canale()))
                    except AttributeError:
                        lab.log('Diagnosi: firmware senza wificsi.diag (reinstalla il passo 1)')
                    except Exception as e:
                        lab.log('Diagnosi non riuscita:', e)
                lab.send('linee', ' · '.join('%s %d/s' % ('router' if k == 'R' else k[-4:], l.pk_s)
                                              for k, l in linee.items()))
            if S['cal'] and time.ticks_diff(S['fine'], ora) <= 0:
                ok = [k for k, l in linee.items() if l.fine_cal(not S['prov'])]
                S['cal'] = False
                salva(linee)
                lab.log('Calibrazione finita su %d linee' % len(ok))
            if giro % 2 == 0:
                L = {k: [round(l.rm(), 2), round(l.rd(), 2), l.pk_s]
                     for k, l in linee.items() if l.mu is not None}
                msg = {'t': 'csi', 'id': MIO, 'n': NOME, 'L': L,
                       'ok': 1 if L and not S['cal'] else 0}
                manda_tutto(lab, sk, S, msg, (bcast, '255.255.255.255'))
                lab.send('mov', round(linee['R'].mov, 1))
                lab.send('stato', 'Calibrazione…' if S['cal'] else
                         ('Collegata alla principale' if S['princ'] else 'Cerco la scheda principale…'))
            # senza ping riprovo dopo 30 s, poi ogni 5 minuti (mai durante la calibrazione)
            attesa = 30000 if S.get('tentativi', 0) < 3 else 300000
            riprova = not S['ping'] and not S['cal'] and time.ticks_diff(ora, S['ping_t']) > attesa
            if riprova:
                S['tentativi'] = S.get('tentativi', 0) + 1
            if riprova or (S['ping'] and linee['R'].zero and linee['R'].zero % 80 == 79):
                try:
                    wificsi.stop()
                    if await lab.wifi():
                        avvia()
                        aggiorna_peers()
                except OSError as e:
                    lab.log('Riavvio del sensore non riuscito:', e)
            # LED blu: veloce = calibrazione, acceso = collegata, lento = cerco la principale
            blu.value(((ora // 150) % 2) if S['cal'] else (1 if S['princ'] else (ora // 1000) % 2))
            await asyncio.sleep_ms(FINESTRA)
    finally:
        wificsi.stop()
        sk.close()
        blu.value(0)
