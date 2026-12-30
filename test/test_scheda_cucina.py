"""Prova public/cucina/scheda.py sul PC con fotocamera, orologio e ponte finti: python3 test/test_scheda_cucina.py"""
import asyncio, importlib.util, os, sys, time, types, unittest

causa = [1]
ora = [0]                                  # millisecondi finti


def modulo(nome, **k):
    m = types.ModuleType(nome)
    m.__dict__.update(k)
    sys.modules[nome] = m


class Cam:
    scena = 100
    macchia = False
    clock = []
    tenda = False
    spostata = False
    giro = 0
    vecchia = False                        # non accetta il clock lento
    def __init__(self, pixel_format, **k):
        Cam.clock.append(k.get('xclk_freq'))
        if Cam.vecchia and 'xclk_freq' in k:
            raise ValueError('xclk')
        if pixel_format == 'JPEG':
            raise OSError('GC0308')
    def get_pixel_width(self): return 640
    def get_pixel_height(self): return 480
    def get_sensor_name(self): return 'finto'
    def deinit(self): pass
    def capture(self):
        b = bytearray([Cam.scena, 128]) * (640 * 480)
        if Cam.spostata:                                # quasi tutte le caselle diverse, luce media quasi uguale
            for y in range(480):
                b[y * 1280:y * 1280 + 1280] = bytes([Cam.scena + (-20 if y % 128 < 64 else 20), 128]) * 640
        Cam.giro += 1
        if Cam.tenda and Cam.giro // Cam.tenda % 2:  # una tenda che si muove: 10 caselle un po' piu' chiare
            base = b[0]
            for y in range(0, 64):
                b[y * 1280:y * 1280 + 320] = bytes([base + 25, 128]) * 160
        if Cam.macchia:
            for y in range(100, 260):
                b[(y * 640 + 200) * 2:(y * 640 + 330) * 2] = bytes([220, 128]) * 130
        return b


class Enc:
    def __init__(self, **k): pass
    def encode(self, img): return b'\xff\xd8jpeg'


class Led:
    OUT = 1
    def __init__(self, *a, **k): pass
    def value(self, v): pass


modulo('camera', Camera=Cam, PixelFormat=types.SimpleNamespace(JPEG='JPEG', YUV422='YUV'), FrameSize=types.SimpleNamespace(VGA=1))
modulo('machine', Pin=Led, PWRON_RESET=1, reset_cause=lambda: causa[0])
modulo('jpeg', Encoder=Enc)
time.ticks_ms = lambda: ora[0]
time.ticks_add = lambda a, b: a + b
time.ticks_diff = lambda a, b: a - b
vero_sleep = asyncio.sleep


async def dormi(ms):
    ora[0] += int(ms)
    await vero_sleep(0)

asyncio.sleep_ms = dormi
spec = importlib.util.spec_from_file_location('scheda', os.path.join(os.path.dirname(__file__), '../public/cucina/scheda.py'))
scheda = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scheda)
scheda.asyncio = types.SimpleNamespace(sleep_ms=dormi, sleep=lambda s: dormi(s * 1000))


class Coda(list):
    def __init__(self, lab): self.lab = lab
    def append(self, m):
        if b'"vedi"' in m[1]:
            self.lab.analisi.append(ora[0] // 1000)
            if self.lab.muta:
                return                           # l'AI ci mette tanto a rispondere
            self.lab.h['cucina'](dict(self.lab.ordini, fatto=True, **({'errore': 'x'} if self.lab.rotta else {})))
        elif m[0] == 2:
            self.lab.video.append((ora[0] / 1000, m[1]))
            ora[0] += self.lab.rete              # tempo per spedirlo
        elif b'"ping"' in m[1]:
            self.lab.ping += 1
        elif b'"cucina"' in m[1]:
            self.lab.ciao.append(m[1])


class Ble:
    def __init__(self): self.conns, self.ble, self.visibile = {}, self, True
    def adv(self): self.visibile = True
    def gap_advertise(self, n): self.visibile = False


class Lab:
    def __init__(self):
        self.ble = Ble()
        self.h, self.analisi, self.ciao, self.inviati = {}, [], [], []
        self.video, self.ping, self.rete = [], 0, 300
        self.registro, self.muta = [], False
        self.ws_ok, self.rotta = True, False
        self.ordini = {'sempre': 600, 'risparmia': False, 'pausa': 0}
        self.net_q = Coda(self)
    def _frame(self, d, op=1): return b'normale' + d
    def on(self, n, f): self.h[n] = f
    def log(self, *a): self.registro.append(' '.join(str(x) for x in a))

    def foto(self, j): pass
    def send(self, k, v): self.inviati.append((k, v))


def gira(copione, durata, lab=None):
    """copione: {secondo: funzione(lab)}"""
    async def f():
        ora[0] = 0
        Cam.scena, Cam.macchia, Cam.tenda, Cam.spostata, Cam.giro = 100, False, False, False, 0
        l = lab or Lab()
        t = asyncio.ensure_future(scheda.main(l))
        passi = sorted(copione.items())
        while ora[0] < durata * 1000:
            while passi and ora[0] >= passi[0][0] * 1000:
                passi.pop(0)[1](l)
            await vero_sleep(0)
            if t.done():
                t.result()
        t.cancel()
        try:
            await t
        except asyncio.CancelledError:
            pass
        return l
    return asyncio.run(f())


class Prove(unittest.TestCase):
    def test_scena_ferma(self):
        l = gira({}, 1300)
        self.assertEqual(len(l.analisi), 3)                       # avvio, 10 min, 20 min
        self.assertIn(('veglia', 0), l.inviati)

    def test_qualcosa_si_muove(self):
        l = gira({100: lambda l: setattr(Cam, 'macchia', True)}, 400)
        self.assertEqual(len(l.analisi), 2)
        self.assertLess(l.analisi[1], 115)

    def test_poca_luce_in_piu_non_conta_molta_si(self):
        self.assertEqual(len(gira({100: lambda l: setattr(Cam, 'scena', 112)}, 400).analisi), 1)
        self.assertEqual(len(gira({100: lambda l: setattr(Cam, 'scena', 180)}, 400).analisi), 2)

    def test_risparmio_tiene_i_controlli_fissi(self):
        l = Lab()
        l.ordini['risparmia'] = True
        gira({100: lambda l: setattr(Cam, 'macchia', True)}, 700, l)
        self.assertEqual(len(l.analisi), 2)
        self.assertGreater(l.analisi[1], 590)

    def test_pausa(self):
        def pausa(l):
            l.h['cucina']({'pausa': 1000})
        l = gira({100: pausa, 200: lambda l: setattr(Cam, 'macchia', True), 300: lambda l: l.h['foto'](1)}, 1090)
        self.assertEqual(len(l.analisi), 1)
        l = gira({100: pausa, 200: lambda l: l.h['cucina']({'pausa': 0})}, 230)
        self.assertEqual(len(l.analisi), 2)

    def test_se_l_ai_non_risponde_riprova(self):
        l = Lab()
        l.rotta = True
        gira({}, 200, l)
        self.assertGreaterEqual(len(l.analisi), 4)

    def test_si_ripresenta_dopo_una_caduta(self):
        l = gira({50: lambda l: setattr(l, 'ws_ok', False), 60: lambda l: setattr(l, 'ws_ok', True)}, 100)
        self.assertEqual(l.ciao, [b'{"t":"cucina","ver":9,"avvio":"corrente"}', b'{"t":"cucina","ver":9}'])

    def test_motivo_della_partenza(self):
        ora[0] = 5000
        self.assertEqual(scheda.partenza(), 'corrente')
        causa[0] = 5
        self.assertEqual(scheda.partenza(), 'riavvio')
        ora[0] = 90000
        self.assertEqual(scheda.partenza(), 'programma')
        causa[0] = 1

    def test_bluetooth_zitto_mentre_e_collegata(self):
        visto = {}
        annota = lambda n: lambda l: visto.update({n: l.ble.visibile})
        rete = lambda v: lambda l: setattr(l, 'ws_ok', v)
        l = gira({20: annota('su'), 21: rete(False), 60: annota('giu da poco'), 95: annota('giu da tanto'),
                  96: rete(True), 110: annota('tornata')}, 120)
        self.assertEqual(visto, {'su': False, 'giu da poco': False, 'giu da tanto': True, 'tornata': False})
        self.assertTrue(l.ble.visibile)                           # programma fermato: di nuovo visibile
        l = Lab()
        l.ble.conns = {1: 23}                                     # telefono collegato: non si tocca
        gira({}, 30, l)
        self.assertTrue(l.ble.visibile)

    def test_impara_a_ignorare_la_tenda(self):
        l = Lab()
        l.ordini['persone'] = 0
        gira({20: lambda l: setattr(Cam, 'tenda', 22), 3000: lambda l: setattr(Cam, 'macchia', True)}, 3100, l)
        prime = [t for t in l.analisi if t < 300]
        dopo = [t for t in l.analisi if 300 <= t < 3000]
        self.assertGreater(len(prime), 1)                         # all'inizio la tenda inganna...
        self.assertLessEqual(len(dopo), 6)                        # ...poi restano quasi solo i controlli fissi
        self.assertTrue([t for t in l.analisi if 3000 <= t < 3035])   # ma una persona si vede ancora
        l = Lab()
        l.ordini['persone'] = 1                                   # se invece e' una persona resto sensibile
        gira({20: lambda l: setattr(Cam, 'tenda', 22)}, 1200, l)
        self.assertGreater(len(l.analisi), 20)

    def test_sfarfallio_scartato(self):
        l = gira({20: lambda l: setattr(Cam, 'tenda', 2)}, 500)   # c'e' in uno scatto e nel successivo no
        self.assertEqual(len(l.analisi), 1)

    def test_telecamera_spostata_dimentica_la_tenda(self):
        l = Lab()
        l.ordini['persone'] = 0
        def sposta(l):
            Cam.tenda, Cam.spostata = False, True
        gira({20: lambda l: setattr(Cam, 'tenda', 22), 900: sposta, 1000: lambda l: setattr(Cam, 'tenda', 22)}, 1300, l)
        self.assertTrue([t for t in l.analisi if 900 <= t < 910])
        self.assertTrue([t for t in l.analisi if 1000 <= t < 1100])   # di nuovo sensibile dove c'era la tenda

    def test_spostata_resta_sensibile_ovunque(self):
        l = Lab()
        l.ordini['persone'] = 0
        gira({100: lambda l: setattr(Cam, 'spostata', True), 200: lambda l: setattr(Cam, 'tenda', 22)}, 300, l)
        self.assertTrue([t for t in l.analisi if 200 <= t < 300])

    def test_registro_dice_quali_caselle(self):
        def tenda(l):
            Cam.tenda, l.muta = 22, True
        l = gira({20: tenda}, 100)
        righe = [r for r in l.registro if ' luce' in r]
        self.assertRegex(righe[0], r'caselle 10 luce[+-]\d+ (\d+[+-]\d+/14 ?){10}$')
        self.assertLess(max(map(len, l.registro)), 300)

    def test_clock_lento(self):
        Cam.clock.clear()
        gira({}, 5)
        self.assertEqual(Cam.clock[-1], 8000000)
        Cam.vecchia = True
        try:
            self.assertEqual(len(gira({}, 20).analisi), 1)
            self.assertIsNone(Cam.clock[-1])
        finally:
            Cam.vecchia = False

    def test_video(self):
        l = gira({50: lambda l: l.h['cucina']({'video': 60}), 70: lambda l: setattr(Cam, 'macchia', True)}, 300)
        tempi = [t for t, _ in l.video]
        self.assertGreater(len(tempi), 60)
        self.assertGreaterEqual(tempi[0], 50)
        self.assertLess(tempi[-1], 111)                           # si spegne da solo
        self.assertTrue(l.video[0][1].startswith(b'V\xff\xd8'))
        self.assertGreaterEqual(l.ping, 3)
        self.assertEqual(len(l.analisi), 2)                       # intanto i controlli continuano
        self.assertEqual(l._frame(b'x'), b'normalex')             # alla fine rimette a posto il runtime

    def test_video_spento_e_pausa(self):
        for basta in ({'video': 0}, {'pausa': 500}):
            l = gira({50: lambda l: l.h['cucina']({'video': 300}), 60: lambda l: l.h['cucina'](basta)}, 200)
            self.assertLess(l.video[-1][0], 62)

    def test_pacchetto_websocket(self):
        for n in (5, 300, 70000):
            d = bytes(range(256)) * (n // 256) + bytes(n % 256)
            p = scheda.pacchetto(d, 2)
            self.assertEqual(p[0], 0x82)
            k = p[1] & 127
            testa = 2 if k < 126 else 4 if k == 126 else 10
            lung = k if k < 126 else int.from_bytes(p[2:testa], 'big')
            self.assertEqual((lung, p[1] >> 7, p[testa:testa + 4], p[testa + 4:]), (n, 1, bytes(4), d))
        self.assertEqual(scheda.pacchetto(b'a', 1, lambda d, op: (d, op)), (b'a', 1))


if __name__ == '__main__':
    unittest.main()
