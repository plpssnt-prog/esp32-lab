# Distributore di crocchette temporizzato (ESP32 DevKit classica)
# Una ruota a 6 scomparti dentro un barattolo, mossa dal motore passo-passo 28BYJ-48:
# ogni sesto di giro uno scomparto pieno passa dal foro in alto (serbatoio) al foro in basso
# (ciotola). La dose e' in grammi: il programma la trasforma in scomparti con la taratura.
#
# ULN2003: IN1 -> GPIO25, IN2 -> GPIO26, IN3 -> GPIO27, IN4 -> GPIO14, + -> 5V, - -> GND
# HC-SR04 (livello, sul coperchio del serbatoio): Trig -> GPIO32,
#          Echo -> partitore 1 kOhm / 2 kOhm -> GPIO33, Vcc -> 5V, Gnd -> GND
from machine import Pin, time_pulse_us
import asyncio, time, json

BOBINE = [Pin(p, Pin.OUT, value=0) for p in (25, 26, 27, 14)]
TRIG = Pin(32, Pin.OUT, value=0)
ECHO = Pin(33, Pin.IN)
SEQ = [(1, 0, 0, 0), (1, 1, 0, 0), (0, 1, 0, 0), (0, 1, 1, 0),
       (0, 0, 1, 0), (0, 0, 1, 1), (0, 0, 0, 1), (1, 0, 0, 1)]   # mezzo passo
PASSI_GIRO = 4096
SCOMPARTI = 6
PASSI_SCOMP = PASSI_GIRO // SCOMPARTI      # 682 passi = un sesto di giro
SCOSSA = 60                               # passi indietro e avanti dopo ogni scomparto
FILE = 'cibo.json'
FATTI = 'cibo_oggi.json'
RECUPERO = 30 * 60                        # pasto saltato (scheda spenta): lo do se sono passati meno di 30 min

CFG = {'pasti': [{'o': '07:30', 'g': 120, 'on': True}, {'o': '19:00', 'g': 120, 'on': True}],
       'gps': 35.0,          # grammi per scomparto (taratura)
       'vuoto': None,        # cm misurati con il serbatoio vuoto
       'pieno': None,        # cm misurati con il serbatoio pieno
       'da_pieno': 0,        # grammi dati dall'ultima volta che era pieno (per stimare i giorni)
       'avvisi': True, 'pausa': False, 'verso': 1, 'lento': 3}
S = {'fase': 0, 'occupato': False, 'rich': [], 'offset': None, 'ora_ok': False,
     'oggi': {'d': '', 'f': [], 'g': 0, 'n': 0}, 'livello': None, 'avvisato': '', 'dist': None}


def salva():
    with open(FILE, 'w') as f:
        json.dump(CFG, f)


def salva_oggi():
    with open(FATTI, 'w') as f:
        json.dump(S['oggi'], f)


def carica():
    try:
        with open(FILE) as f:
            CFG.update(json.load(f))
    except Exception:
        pass
    try:
        with open(FATTI) as f:
            S['oggi'].update(json.load(f))
    except Exception:
        pass


# ---------------------------------------------------------------- ora italiana
def ora_italia(t):
    """Scarto tra UTC e ora italiana (CET +1 h, CEST +2 h dall'ultima domenica di marzo a quella di ottobre)."""
    y = time.localtime(t)[0]

    def ultima_domenica(mese):
        for g in range(31, 24, -1):
            s = time.mktime((y, mese, g, 1, 0, 0, 0, 0))
            if time.localtime(s)[6] == 6:
                return s
    return 7200 if ultima_domenica(3) <= t < ultima_domenica(10) else 3600


def adesso():
    t = time.time()
    return time.localtime(t + ora_italia(t))


def oggi_str(t):
    return '%04d-%02d-%02d' % (t[0], t[1], t[2])


def minuti(o):
    h, m = o.split(':')
    return int(h) * 60 + int(m)


# ---------------------------------------------------------------- motore
def bobine_spente():
    for b in BOBINE:
        b.value(0)


async def passi(n, lento=2):
    """n passi (positivi = verso di erogazione). lento = ms tra un passo e l'altro."""
    d = (1 if n > 0 else -1) * CFG['verso']
    for _ in range(abs(n)):
        S['fase'] = (S['fase'] + d) % 8
        for b, v in zip(BOBINE, SEQ[S['fase']]):
            b.value(v)
        await asyncio.sleep_ms(lento)


async def eroga(lab, grammi, motivo):
    """Gira la ruota di quanti scomparti servono per 'grammi'. Ritorna i grammi stimati dati."""
    n = max(1, round(grammi / CFG['gps']))
    S['occupato'] = True
    lab.send('stato', 'Sto dando %d g (%d scomparti)…' % (round(n * CFG['gps']), n))
    try:
        for i in range(n):
            await passi(PASSI_SCOMP, CFG['lento'])
            # piccola scossa avanti-indietro: libera le crocchette incastrate sul bordo del foro
            await passi(-SCOSSA, CFG['lento'] + 1)
            await passi(SCOSSA, CFG['lento'] + 1)
            await asyncio.sleep_ms(250)
    finally:
        bobine_spente()
        S['occupato'] = False
    dati = round(n * CFG['gps'])
    t = adesso()
    o = '%02d:%02d' % (t[3], t[4])
    if S['ora_ok']:
        nuovo_giorno(t)
        S['oggi']['g'] += dati
        S['oggi']['n'] += 1
        salva_oggi()
    CFG['da_pieno'] += dati
    salva()
    lab.send('ultimo', '%s · %d g (%s)' % (o if S['ora_ok'] else '—', dati, motivo))
    lab.log('Pasto: %d g, %s' % (dati, motivo))
    if CFG['avvisi']:
        lab.notifica('Pasto dato ai gatti', '%d g alle %s (%s)' % (dati, o, motivo))
    mostra_oggi(lab)
    lab.send('stato', 'Pronto')
    return dati


# ---------------------------------------------------------------- livello (HC-SR04)
def misura_cm():
    vals = []
    for _ in range(5):
        TRIG.value(0); time.sleep_us(4)
        TRIG.value(1); time.sleep_us(10); TRIG.value(0)
        try:
            us = time_pulse_us(ECHO, 1, 30000)
        except OSError:
            us = -1
        if us > 0:
            vals.append(us / 58.0)
        time.sleep_ms(60)
    if not vals:
        return None
    vals.sort()
    return round(vals[len(vals) // 2], 1)


def aggiorna_livello(lab):
    d = misura_cm()
    S['dist'] = d
    lab.send('dist', d if d is not None else -1)
    if d is None:
        lab.send('livello', 'sensore non risponde')
        return
    v, p = CFG['vuoto'], CFG['pieno']
    if v is None or p is None or v - p < 3:
        lab.send('livello', '%.1f cm (fai la taratura: vuoto e pieno)' % d)
        return
    pct = max(0, min(100, round((v - d) * 100 / (v - p))))
    S['livello'] = pct
    testo = '%d %%' % pct
    # stima: quanti grammi per ogni punto percentuale, da quanto e' sceso dall'ultimo «pieno»
    giorno = sum(x['g'] for x in CFG['pasti'] if x.get('on'))
    if CFG['da_pieno'] >= 150 and pct < 95 and giorno:
        resto = pct * CFG['da_pieno'] / max(1, 100 - pct)
        testo += ' · circa %d g, %.1f giorni' % (resto, resto / giorno)
    lab.send('livello', testo)
    lab.send('liv', pct)
    t = adesso()
    oggi = oggi_str(t)
    if pct <= 20 and S['avvisato'] != oggi and S['ora_ok']:
        S['avvisato'] = oggi
        lab.notifica('Crocchette in esaurimento', 'Nel serbatoio resta circa il %d %%: riempilo presto.' % pct)
        lab.log('Crocchette in esaurimento: %d %%' % pct)


# ---------------------------------------------------------------- pasti
def nuovo_giorno(t):
    d = oggi_str(t)
    if S['oggi']['d'] != d:
        S['oggi'] = {'d': d, 'f': [], 'g': 0, 'n': 0}
        salva_oggi()


def mostra_oggi(lab):
    o = S['oggi']
    lab.send('oggi', '%d g in %d pasti' % (o['g'], o['n']) if o['n'] else 'nessun pasto ancora')


def prossimo(t):
    if CFG['pausa']:
        return 'pasti programmati in pausa'
    ora = t[3] * 60 + t[4]
    attivi = sorted((minuti(x['o']), x) for x in CFG['pasti'] if x.get('on'))
    if not attivi:
        return 'nessun pasto programmato'
    for m, x in attivi:
        if m > ora or (m == ora and x['o'] not in S['oggi']['f']):
            return '%s · %d g' % (x['o'], x['g'])
    return 'domani %s · %d g' % (attivi[0][1]['o'], attivi[0][1]['g'])


def da_dare(t):
    """Pasti programmati da dare adesso: anche in ritardo (fino a 30 min) se la scheda era spenta
    o il motore era occupato proprio in quel minuto."""
    if CFG['pausa']:
        return []
    ora = t[3] * 60 + t[4]
    out = []
    for x in CFG['pasti']:
        if not x.get('on') or x['o'] in S['oggi']['f']:
            continue
        m = minuti(x['o'])
        if 0 <= ora - m <= RECUPERO // 60:
            out.append(x)
    return out


def leggi_pasti(v):
    out = []
    for x in (v or [])[:8]:
        try:
            o = str(x.get('o', ''))
            h, m = o.split(':')
            h, m = int(h), int(m)
            if not (0 <= h < 24 and 0 <= m < 60):
                continue
            g = max(5, min(500, int(float(x.get('g', 0)))))
            out.append({'o': '%02d:%02d' % (h, m), 'g': g, 'on': bool(x.get('on', True))})
        except Exception:
            pass
    out.sort(key=lambda x: x['o'])
    return out


async def main(lab):
    carica()
    bobine_spente()

    def on(nome):
        def f(v):
            S['rich'].append((nome, v))
        lab.on(nome, f)
    for nome in ('pasti', 'subito', 'giro', 'tara', 'muovi', 'liv_tara'):
        on(nome)

    def imposta(k, conv):
        def f(v):
            CFG[k] = conv(v)
            salva()
            S['rich'].append(('agg', None))
        lab.on(k, f)
    imposta('pausa', bool)
    imposta('avvisi', bool)
    imposta('verso', lambda v: -1 if v else 1)

    lab.send('pasti', CFG['pasti'])
    lab.send('taratura', '%.0f g per scomparto · %d g per giro' % (CFG['gps'], CFG['gps'] * SCOMPARTI))
    lab.send('stato', 'Collego il Wi-Fi…')
    mostra_oggi(lab)

    import ntptime
    sinc = 0
    prova_ntp = None
    ultimo_min = -1
    ultimo_liv = 0
    liv_subito = True
    try:
        while True:
            # ora esatta da Internet: all'avvio e poi ogni 6 ore
            if ((not sinc or time.time() - sinc > 6 * 3600) and lab.ip
                    and (prova_ntp is None or time.ticks_diff(time.ticks_ms(), prova_ntp) > 30000)):
                prova_ntp = time.ticks_ms()
                try:
                    ntptime.settime()
                    sinc = time.time()
                    if not S['ora_ok']:
                        S['ora_ok'] = True
                        lab.log('Ora da Internet: %02d:%02d' % adesso()[3:5])
                except Exception:
                    pass
            if not S['ora_ok'] and time.localtime()[0] >= 2025:
                S['ora_ok'] = True            # ora gia' nell'orologio della scheda (riavvio senza togliere corrente)
            t = adesso()

            # richieste dal telefono
            while S['rich'] and not S['occupato']:
                k, v = S['rich'].pop(0)
                if k == 'pasti':
                    CFG['pasti'] = leggi_pasti(v)
                    salva()
                    if S['ora_ok']:
                        # gli orari gia' passati oggi non partono adesso: valgono da domani
                        nuovo_giorno(t)
                        ora = t[3] * 60 + t[4]
                        for x in CFG['pasti']:
                            if minuti(x['o']) < ora and x['o'] not in S['oggi']['f']:
                                S['oggi']['f'].append(x['o'])
                        salva_oggi()
                    lab.send('pasti', CFG['pasti'])
                    ultimo_min = -1
                    lab.log('Orari salvati: ' + (', '.join('%s %d g' % (x['o'], x['g']) for x in CFG['pasti'] if x['on']) or 'nessuno'))
                elif k == 'agg':
                    ultimo_min = -1
                elif k == 'subito':
                    await eroga(lab, float(v), 'dal telefono')
                    liv_subito = True
                elif k == 'giro':
                    n = int(v)
                    await eroga(lab, n * CFG['gps'], 'prova: %d scomparti' % n)
                elif k == 'tara':
                    try:
                        g = float(str(v).replace(',', '.'))
                    except ValueError:
                        g = 0
                    if 10 <= g <= 2000:
                        CFG['gps'] = round(g / SCOMPARTI, 1)
                        salva()
                        lab.send('taratura', '%.1f g per scomparto · %d g per giro' % (CFG['gps'], CFG['gps'] * SCOMPARTI))
                        lab.log('Taratura: %.1f g per scomparto' % CFG['gps'])
                    else:
                        lab.log('Taratura: scrivi i grammi pesati dopo «Prova: 1 giro» (tra 10 e 2000)')
                elif k == 'muovi':
                    S['occupato'] = True
                    try:
                        await passi(int(v) * PASSI_SCOMP // 4, 3)
                    finally:
                        bobine_spente()
                        S['occupato'] = False
                elif k == 'liv_tara':
                    d = misura_cm()
                    if d is None:
                        lab.log('Livello: il sensore non risponde, controlla i fili')
                    else:
                        CFG['vuoto' if v == 'vuoto' else 'pieno'] = d
                        if v == 'pieno':
                            CFG['da_pieno'] = 0
                        salva()
                        lab.log('Livello: %s = %.1f cm' % (v, d))
                        liv_subito = True

            # pasti programmati: controllo una volta al minuto
            if S['ora_ok'] and t[4] != ultimo_min and not S['occupato']:
                ultimo_min = t[4]
                nuovo_giorno(t)
                for x in da_dare(t):
                    S['oggi']['f'].append(x['o'])
                    salva_oggi()
                    await eroga(lab, x['g'], 'pasto delle ' + x['o'] + (' recuperato' if minuti(x['o']) != t[3] * 60 + t[4] else ''))
                    liv_subito = True
                lab.send('ora', '%02d:%02d' % (t[3], t[4]))
                lab.send('prossimo', prossimo(t))
                mostra_oggi(lab)
                lab.send('stato', 'Pronto' + (' · in pausa' if CFG['pausa'] else ''))
            elif not S['ora_ok']:
                lab.send('stato', 'Aspetto l’ora da Internet: senza, i pasti programmati non partono (il pasto dal telefono sì)')

            # livello ogni 5 minuti (e subito dopo un pasto)
            if (liv_subito or time.ticks_diff(time.ticks_ms(), ultimo_liv) > 300000) and not S['occupato']:
                liv_subito = False
                ultimo_liv = time.ticks_ms()
                aggiorna_livello(lab)

            await asyncio.sleep_ms(500)
    finally:
        bobine_spente()
