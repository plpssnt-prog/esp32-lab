"""Prova public/cucina/scheda.py sul PC con fotocamera, orologio e ponte finti: python3 test/test_scheda_cucina.py"""
import asyncio, importlib.util, os, sys, time, types, unittest

ora = [0]                                  # millisecondi finti


def modulo(nome, **k):
    m = types.ModuleType(nome)
    m.__dict__.update(k)
    sys.modules[nome] = m


class Cam:
    scena = 100
    macchia = False
    def __init__(self, pixel_format, **k):
        if pixel_format == 'JPEG':
            raise OSError('GC0308')
    def get_pixel_width(self): return 640
    def get_pixel_height(self): return 480
    def get_sensor_name(self): return 'finto'
    def deinit(self): pass
    def capture(self):
        b = bytearray([Cam.scena, 128]) * (640 * 480)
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
modulo('machine', Pin=Led)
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
            self.lab.h['cucina'](dict(self.lab.ordini, fatto=True, **({'errore': 'x'} if self.lab.rotta else {})))
        elif b'"cucina"' in m[1]:
            self.lab.ciao.append(m[1])


class Lab:
    def __init__(self):
        self.h, self.analisi, self.ciao, self.inviati = {}, [], [], []
        self.ws_ok, self.rotta = True, False
        self.ordini = {'sempre': 600, 'risparmia': False, 'pausa': 0}
        self.net_q = Coda(self)
    def on(self, n, f): self.h[n] = f
    def log(self, *a): pass
    def foto(self, j): pass
    def send(self, k, v): self.inviati.append((k, v))


def gira(copione, durata, lab=None):
    """copione: {secondo: funzione(lab)}"""
    async def f():
        ora[0] = 0
        Cam.scena, Cam.macchia = 100, False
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
        self.assertEqual(l.ciao, [b'{"t":"cucina","avvio":true}', b'{"t":"cucina"}'])


if __name__ == '__main__':
    unittest.main()
