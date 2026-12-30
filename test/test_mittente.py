"""Prova l'invio verso il ponte (public/board/main.py) con orologio e rete finti: python3 test/test_mittente.py"""
import ast, asyncio, os, types, unittest

src = open(os.path.join(os.path.dirname(__file__), '../public/board/main.py')).read()
classe = next(n for n in ast.parse(src).body if isinstance(n, ast.ClassDef) and n.name == 'Lab')
classe.body = [n for n in classe.body if getattr(n, 'name', '') in ('_spedisci', '_ws_mittente')]
ora = [0]


async def dormi(ms):
    ora[0] += ms
    await asyncio.sleep(0)


async def wait_for(c, s):
    t = ora[0]
    await c
    if ora[0] - t > s * 1000:
        raise asyncio.TimeoutError()

amb = {'time': types.SimpleNamespace(ticks_ms=lambda: ora[0], ticks_diff=lambda a, b: a - b),
       'asyncio': types.SimpleNamespace(sleep_ms=dormi, wait_for=wait_for, CancelledError=asyncio.CancelledError)}
exec(compile(ast.Module([classe], []), 'main.py', 'exec'), amb)


class Rete:
    """ms_kb: lentezza; muto: il ponte non risponde ai ping"""
    def __init__(self, lab, ms_kb, muto=False):
        self.lab, self.ms_kb, self.muto, self.dati, self.ping, self.ultimo, self.pong = lab, ms_kb, muto, b'', 0, b'', None
    def write(self, d):
        self.ultimo = bytes(d)
        self.dati += self.ultimo
    async def drain(self):
        ora[0] += len(self.ultimo) * self.ms_kb // 1024
        if b'ping' in self.ultimo:
            self.ping += 1
            if not self.muto:
                self.pong = ora[0] + 300            # la risposta arriva un po' dopo


def gira(ms_kb, foto, durata, muto=False):
    async def f():
        ora[0] = 0
        lab = amb['Lab']()
        lab.net_q = [(2, foto)] if foto else []
        lab._frame = lambda d, op=1: d
        lab._rx_ms, lab._ws_morto, lab._lettore, lab.diario = 0, False, None, []
        lab._nlog = lab.log = lab.diario.append
        r = Rete(lab, ms_kb, muto)
        t = asyncio.ensure_future(lab._ws_mittente(r))
        while ora[0] < durata * 1000 and not t.done():
            await asyncio.sleep(0)
            if r.pong is not None and ora[0] >= r.pong:
                lab._rx_ms, r.pong = ora[0], None
        fine = ora[0]
        t.cancel()
        await asyncio.gather(t, return_exceptions=True)
        return lab, r, fine
    return asyncio.run(f())


class Prove(unittest.TestCase):
    def test_foto_lenta_non_chiude_il_collegamento(self):
        foto = bytes(60000)
        lab, r, _ = gira(1500, foto, 300)                 # circa 88 secondi per una foto
        self.assertFalse(lab._ws_morto)
        self.assertTrue(r.dati.startswith(foto))
        self.assertGreater(r.ping, 5)

    def test_ponte_muto(self):
        lab, _, fine = gira(1, b'', 300, muto=True)
        self.assertTrue(lab._ws_morto)
        self.assertLess(fine, 75000)

    def test_invio_bloccato(self):
        lab, _, _ = gira(15000, bytes(60000), 300)
        self.assertTrue(lab._ws_morto)


if __name__ == '__main__':
    unittest.main()
