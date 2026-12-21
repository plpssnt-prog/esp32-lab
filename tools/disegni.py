"""Disegni realistici dei collegamenti per le guide PDF di ESP32 Lab (stile UNO Lab).

Coordinate: ogni disegno lavora in un riquadro naturale FW x FH punti; guide.py lo
scala e lo posiziona nello spazio libero della pagina.
I primitivi della breadboard vengono da UNO Lab (plpssnt-prog/elegoo, strumenti/guide.py).
"""
import math
from reportlab.lib.colors import HexColor, white, black

c = None          # canvas, impostato da guide.py
FW, FH = 515, 530

RED = HexColor('#d62828'); ORANGE = HexColor('#f28c18'); BROWN = HexColor('#7a4a21')
GREEN = HexColor('#2a9d3a'); BLUEW = HexColor('#1f5fd1'); YEL = HexColor('#d4a100')
BLK = HexColor('#222222'); GREY = HexColor('#555b66'); ACC = HexColor('#1f6fd1')
VIOLA = HexColor('#7b3fc4'); CYAN = HexColor('#0891b2'); PINK = HexColor('#db2777')
SERVO = HexColor('#2f6bd8')

B220 = ['#d62828', '#d62828', '#111111', '#111111', '#7a4a21']
B10K = ['#7a4a21', '#111111', '#111111', '#d62828', '#7a4a21']
B1K = ['#7a4a21', '#111111', '#111111', '#7a4a21', '#7a4a21']
B2K = ['#d62828', '#111111', '#111111', '#7a4a21', '#7a4a21']
B100K = ['#7a4a21', '#111111', '#111111', '#ea580c', '#7a4a21']


def text(x, y, s, size=10, font='S', color=black, anchor='l'):
    c.setFont(font, size); c.setFillColor(color)
    {'c': c.drawCentredString, 'r': c.drawRightString}.get(anchor, c.drawString)(x, y, s)


def wire(p0, p1, col, c1=None, c2=None, w=3.0):
    c.setStrokeColor(col); c.setLineWidth(w); c.setLineCap(1)
    if c1 is None:
        c.line(*p0, *p1)
    else:
        c.bezier(*p0, *c1, *c2, *p1)
    c.setFillColor(col)
    c.circle(*p0, 3.0, stroke=0, fill=1); c.circle(*p1, 3.0, stroke=0, fill=1)


DIRS = {'l': (-1, 0), 'r': (1, 0), 'u': (0, 1), 'd': (0, -1)}


def filo(a, b, col, da='u', a_='d', k=60, k2=None, w=3.0):
    """Filo curvo: esce da a nella direzione da, entra in b dalla direzione a_."""
    k2 = k if k2 is None else k2
    d1, d2 = DIRS[da], DIRS[a_]
    wire(a, b, col, (a[0] + d1[0] * k, a[1] + d1[1] * k), (b[0] - d2[0] * k2, b[1] - d2[1] * k2), w)


def etichetta(x, y, s, col, anchor='c', size=8):
    c.setFont('SB', size)
    tw = c.stringWidth(s, 'SB', size)
    bx = x - tw / 2 - 4 if anchor == 'c' else (x - tw - 8 if anchor == 'r' else x)
    c.setFillColor(white); c.setStrokeColor(col); c.setLineWidth(1.2)
    c.roundRect(bx, y - 4, tw + 8, size + 5, 3, stroke=1, fill=1)
    text(bx + 4, y, s, size, 'SB', col)


def resistenza(p1, p2, bande):
    c.setStrokeColor(HexColor('#8a8a8a')); c.setLineWidth(1.6); c.line(*p1, *p2)
    mx, my = (p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2
    ang = math.degrees(math.atan2(p2[1] - p1[1], p2[0] - p1[0]))
    c.saveState(); c.translate(mx, my); c.rotate(ang)
    c.setFillColor(HexColor('#d9c49a')); c.roundRect(-16, -5.5, 32, 11, 5, stroke=0, fill=1)
    for i, col in enumerate(bande):
        c.setFillColor(HexColor(col)); c.rect(-11 + i * 5, -5.5, 2.6, 11, stroke=0, fill=1)
    c.restoreState()
    c.setFillColor(HexColor('#8a8a8a')); c.circle(*p1, 2.2, stroke=0, fill=1); c.circle(*p2, 2.2, stroke=0, fill=1)


# ------------------------------------------------------------------ breadboard (da UNO Lab)
SP = 16
RIGHE = 'abcdefghij'
ETICHETTA_RIGA = dict(zip('abcdefghij', 'jihgfedcba'))


def bb(x0, y0, ncol=20, sopra=False, sotto=True):
    """Breadboard. foro(col, riga): riga in 'abcdefghij' oppure '+s','-s','+b','-b'.
    Righe a-e = meta' alta, f-j = meta' bassa (vicino alle righe + e – in basso)."""
    w, h = ncol * SP + 44, 11 * SP + 52
    top = y0 + h - 26

    def foro(col, r):
        x = x0 + 30 + (col - 1) * SP
        if r == '-s': return (x, y0 + h + 14)
        if r == '+s': return (x, y0 + h + 30)
        if r == '-b': return (x, y0 - 14)
        if r == '+b': return (x, y0 - 30)
        k = RIGHE.index(r)
        return (x, top - (k if k < 5 else k + 2) * SP)

    c.setFillColor(HexColor('#f6f6f3')); c.setStrokeColor(HexColor('#c8c8c0')); c.setLineWidth(1)
    c.roundRect(x0, y0 - (40 if sotto else 0), w, h + (40 if sotto else 0) + (40 if sopra else 0), 6, stroke=1, fill=1)
    ce = (foro(1, 'e')[1] + foro(1, 'f')[1]) / 2
    c.setFillColor(HexColor('#e2e2dc')); c.rect(x0 + 6, ce - 5, w - 12, 10, stroke=0, fill=1)
    rails = (['-s', '+s'] if sopra else []) + (['-b', '+b'] if sotto else [])
    for r in rails:
        yy = foro(1, r)[1]
        col = RED if r[0] == '+' else ACC
        c.setStrokeColor(col); c.setLineWidth(1)
        off = 7 if (r in ('+s', '-b')) else -7
        c.line(x0 + 10, yy + off, x0 + w - 24, yy + off)
        text(x0 + w - 10, yy - 4, '+' if r[0] == '+' else '–', 11, 'SB', col, 'c')
        for i in range(1, ncol + 1):
            fx, fy = foro(i, r)
            c.setFillColor(HexColor('#9a9a92')); c.rect(fx - 2, fy - 2, 4, 4, stroke=0, fill=1)
    for col in range(1, ncol + 1):
        for r in RIGHE:
            fx, fy = foro(col, r)
            c.setFillColor(HexColor('#9a9a92')); c.rect(fx - 2, fy - 2, 4, 4, stroke=0, fill=1)
        fx, fy = foro(col, 'a'); text(fx, fy + 9, str(col), 6, 'S', GREY, 'c')
        fx, fy = foro(col, 'j'); text(fx, fy - 15, str(col), 6, 'S', GREY, 'c')
    for r in RIGHE:
        fx, fy = foro(1, r); text(fx - 12, fy - 2.5, ETICHETTA_RIGA[r], 7, 'S', GREY, 'c')
    return foro


def ponticello(p0, p1, col=BLK):
    wire(p0, p1, col, w=2.4)


def led_bb(foro, ca, colore, nome=None, gambe='h', corpo='f'):
    """LED nella meta' bassa: anodo (lungo) in colonna ca, catodo in ca+1."""
    pa, pk = foro(ca, gambe), foro(ca + 1, gambe)
    cx, cy = (pa[0] + pk[0]) / 2, foro(ca, corpo)[1] + 4
    c.setStrokeColor(HexColor('#9a9a9a')); c.setLineWidth(1.8)
    c.line(pa[0], cy, pa[0], pa[1]); c.line(pk[0], cy, pk[0], pk[1])
    c.setFillColor(HexColor('#9a9a9a')); c.circle(*pa, 2.2, stroke=0, fill=1); c.circle(*pk, 2.2, stroke=0, fill=1)
    c.setFillColor(HexColor(colore)); c.setStrokeColor(HexColor('#555555')); c.setLineWidth(0.6)
    c.circle(cx, cy, 10, stroke=1, fill=1)
    c.setFillColor(white); c.circle(cx - 3, cy + 3, 2.5, stroke=0, fill=1)
    text(pa[0] - 5, cy - 18, '+', 8, 'SB', RED, 'c')
    if nome: text(cx, cy + 14, nome, 7, 'SB', GREY, 'c')


def res_vert(foro, col, r_da='j', r_a='-b', bande=None):
    resistenza(foro(col, r_da), foro(col, r_a), bande or B220)


def pulsante_bb(foro, col):
    pts = [foro(col, 'e'), foro(col + 2, 'e'), foro(col, 'f'), foro(col + 2, 'f')]
    x0, x1 = pts[0][0] - 6, pts[1][0] + 6
    y0, y1 = pts[2][1] - 6, pts[0][1] + 6
    c.setFillColor(HexColor('#2b2b2b')); c.roundRect(x0, y0, x1 - x0, y1 - y0, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#555555')); c.circle((x0 + x1) / 2, (y0 + y1) / 2, 9, stroke=0, fill=1)
    for p in pts:
        c.setFillColor(HexColor('#bbbbbb')); c.circle(*p, 2.3, stroke=0, fill=1)


def due_piedini(foro, c1, c2, riga, corpo, etich=None):
    p1, p2 = foro(c1, riga), foro(c2, riga)
    cx, cy = (p1[0] + p2[0]) / 2, foro(c1, 'f')[1] + 2
    c.setStrokeColor(HexColor('#9a9a9a')); c.setLineWidth(1.8)
    c.line(p1[0], cy, p1[0], p1[1]); c.line(p2[0], cy, p2[0], p2[1])
    c.setFillColor(HexColor('#9a9a9a')); c.circle(*p1, 2.2, stroke=0, fill=1); c.circle(*p2, 2.2, stroke=0, fill=1)
    corpo(cx, cy)
    if etich: text(cx, cy + 18, etich, 7, 'SB', GREY, 'c')


def corpo_buzzer(cx, cy):
    c.setFillColor(HexColor('#1e1e1e')); c.circle(cx, cy, 13, stroke=0, fill=1)
    c.setFillColor(HexColor('#3d3d3d')); c.circle(cx, cy, 4, stroke=0, fill=1)
    text(cx - 9, cy + 9, '+', 7, 'SB', RED, 'c')


def corpo_ldr(cx, cy):
    c.setFillColor(HexColor('#f3e3c3')); c.circle(cx, cy, 9, stroke=0, fill=1)
    c.setStrokeColor(HexColor('#b45309')); c.setLineWidth(1.1)
    p = c.beginPath(); p.moveTo(cx - 6, cy)
    for i in range(7): p.lineTo(cx - 5 + i * 1.8, cy + (3 if i % 2 else -3))
    c.drawPath(p, stroke=1, fill=0)


def potenziometro_bb(foro, col, riga='h'):
    pts = [foro(col + 2 * i, riga) for i in range(3)]
    cx, cy = pts[1][0], foro(col, 'f')[1] + 4
    c.setStrokeColor(HexColor('#9a9a9a')); c.setLineWidth(1.8)
    for p in pts: c.line(p[0], cy, p[0], p[1])
    c.setFillColor(HexColor('#2a5fb0')); c.roundRect(cx - 24, cy - 8, 48, 22, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#222222')); c.circle(cx, cy + 3, 9, stroke=0, fill=1)
    c.setFillColor(white); c.rect(cx - 1, cy + 3, 2, 8, stroke=0, fill=1)
    for p in pts: c.setFillColor(HexColor('#9a9a9a')); c.circle(*p, 2.2, stroke=0, fill=1)
    return pts


def chip_bb(foro, col, nome):
    """Chip DIP16 a cavallo della scanalatura, tacca a sinistra. pin(n) -> (colonna, riga)."""
    def pin(n):
        if n <= 8: return (col + n - 1, 'f')
        return (col + 16 - n, 'e')
    xa, xb = foro(col, 'e')[0] - 7, foro(col + 7, 'e')[0] + 7
    ya, yb = foro(col, 'f')[1] - 2, foro(col, 'e')[1] + 2
    c.setFillColor(HexColor('#1b1b1b')); c.rect(xa, ya, xb - xa, yb - ya, stroke=0, fill=1)
    c.setFillColor(HexColor('#555555')); c.circle(xa, (ya + yb) / 2, 5, stroke=0, fill=1)
    text((xa + xb) / 2, (ya + yb) / 2 - 3, nome, 7.5, 'SB', white, 'c')
    for n in range(1, 17):
        cc, r = pin(n)
        fx, fy = foro(cc, r)
        c.setFillColor(HexColor('#c0c0c0')); c.rect(fx - 3, fy - 3, 6, 6, stroke=0, fill=1)
        text(fx, fy + (-13 if r == 'f' else 7), str(n), 6, 'SB', HexColor('#c03030'), 'c')
    return pin


def wire_res(p0, p1, col, c1=None, c2=None, bande=None):
    wire(p0, p1, col, c1, c2, w=2.4)
    if c1 is None:
        mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
        ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    else:
        t = 0.5
        bz = lambda a, b, cc, d: (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t ** 2 * cc + t ** 3 * d
        mx, my = bz(p0[0], c1[0], c2[0], p1[0]), bz(p0[1], c1[1], c2[1], p1[1])
        ang = math.atan2(c2[1] - c1[1], c2[0] - c1[0])
    c.saveState(); c.translate(mx, my); c.rotate(math.degrees(ang))
    c.setFillColor(HexColor('#d9c49a')); c.roundRect(-12, -4.5, 24, 9, 4, stroke=0, fill=1)
    for i, cl in enumerate(bande or B220):
        c.setFillColor(HexColor(cl)); c.rect(-8 + i * 3.6, -4.5, 1.8, 9, stroke=0, fill=1)
    c.restoreState()


def modulo(x, y, w, hh, nome, pin_nomi, colore='#1f4fa8', sotto=True, nome_col=white, step=13):
    """Modulo con i piedini in basso (o in alto). Ritorna dict nome -> punta del piedino."""
    c.setFillColor(HexColor(colore)); c.roundRect(x, y, w, hh, 4, stroke=0, fill=1)
    text(x + w / 2, y + hh - 14 if sotto else y + 8, nome, 8, 'SB', nome_col, 'c')
    n = len(pin_nomi)
    x0 = x + w / 2 - (n - 1) * step / 2
    pins = {}
    for i, pn in enumerate(pin_nomi):
        px = x0 + i * step
        py = y if sotto else y + hh
        c.saveState(); c.translate(px + 2.5, (y + 6) if sotto else (y + hh - 6)); c.rotate(90)
        c.setFont('S', 5.5); c.setFillColor(nome_col)
        (c.drawString if sotto else c.drawRightString)(0, 0, pn); c.restoreState()
        c.setStrokeColor(HexColor('#a0a0a0')); c.setLineWidth(1.8)
        c.line(px, py, px, py - 12 if sotto else py + 12)
        pins[pn] = (px, py - 12 if sotto else py + 12)
    return pins


def hcsr04(x, y):
    c.setFillColor(HexColor('#1f4fa8')); c.roundRect(x, y, 150, 62, 4, stroke=0, fill=1)
    for cx in (x + 33, x + 117):
        c.setFillColor(HexColor('#c9ccd1')); c.circle(cx, y + 36, 24, stroke=0, fill=1)
        c.setFillColor(HexColor('#3a3f47')); c.circle(cx, y + 36, 18, stroke=0, fill=1)
    text(x + 75, y + 50, 'HC-SR04', 7, 'SB', white, 'c')
    nomi = ['Vcc', 'Trig', 'Echo', 'Gnd']
    pins = []
    for i, n in enumerate(nomi):
        px = x + 55 + i * 13
        c.saveState(); c.translate(px + 2.5, y + 8); c.rotate(90)
        c.setFont('S', 5.5); c.setFillColor(white); c.drawString(0, 0, n); c.restoreState()
        c.setStrokeColor(HexColor('#a0a0a0')); c.setLineWidth(1.8); c.line(px, y, px, y - 14)
        pins.append((px, y - 14))
    return dict(zip(nomi, pins))


def servo(cx, cy, cavo=70):
    """Servo SG90 con il cavo a 3 fili che termina nello spinotto. Ritorna i 3 punti dello spinotto
    (marrone, rosso, arancione) e la funzione per disegnare lo spinotto in una posizione."""
    c.setFillColor(SERVO); c.roundRect(cx - 45, cy - 22, 90, 44, 4, stroke=0, fill=1)
    c.roundRect(cx - 60, cy - 6, 120, 12, 3, stroke=0, fill=1)
    c.setFillColor(white); c.circle(cx + 20, cy, 9, stroke=0, fill=1)
    c.roundRect(cx + 14, cy - 4, 48, 8, 4, stroke=0, fill=1)
    text(cx, cy + 28, 'Servo SG90', 9, 'SB', black, 'c')
    return {'arancione': (cx - 45, cy + 6), 'rosso': (cx - 45, cy), 'marrone': (cx - 45, cy - 6)}


def motore_dc(cx, cy, nome='motore'):
    c.setFillColor(HexColor('#c0c4cc')); c.roundRect(cx - 22, cy - 15, 44, 30, 8, stroke=0, fill=1)
    c.setFillColor(HexColor('#9aa0aa')); c.rect(cx + 22, cy - 3, 12, 6, stroke=0, fill=1)
    text(cx, cy - 27, nome, 7, 'SB', GREY, 'c')
    return (cx - 22, cy + 8), (cx - 22, cy - 8)


def motoriduttore(cx, cy, nome):
    c.setFillColor(HexColor('#222222')); c.roundRect(cx - 14, cy + 12, 28, 18, 4, stroke=0, fill=1)
    c.setFillColor(HexColor('#f2c230')); c.roundRect(cx - 28, cy - 12, 56, 24, 3, stroke=0, fill=1)
    text(cx, cy - 2, nome, 7, 'SB', black, 'c')
    return (cx - 28, cy + 5), (cx - 28, cy - 5)


def batterie(x, y, nome='4×AA 6 V'):
    c.setFillColor(HexColor('#2b2b2b')); c.roundRect(x, y, 70, 40, 4, stroke=0, fill=1)
    for i in range(4):
        c.setFillColor(HexColor('#c9a227')); c.roundRect(x + 6 + i * 16, y + 8, 12, 24, 3, stroke=0, fill=1)
    text(x + 35, y - 10, nome, 7, 'SB', GREY, 'c')
    return {'+': (x + 70, y + 30), '-': (x + 70, y + 10)}


def powerbank(x, y):
    c.setFillColor(HexColor('#4b5563')); c.roundRect(x, y, 80, 34, 6, stroke=0, fill=1)
    text(x + 40, y + 14, 'power bank', 7, 'SB', white, 'c')
    return (x + 80, y + 17)


# ------------------------------------------------------------------ breakout Freenove
SINISTRA = ['3V3', 'EN', '4', '5', '6', '7', '15', '16', '17', '18', '8', '3', '46', '9', '10', '11', '12', '13', '14', '5V']
DESTRA = ['TX', 'RX', '1', '2', '42', '41', '40', '39', '38', '37', '36', '35', '0', '45', '48', '47', '21', '20', '19', 'GND']
BW, BH, RS = 280, 260, 10


def breakout(x, y, usati=(), alim=False, evid=None):
    """Breakout Freenove con la scheda ESP32-S3 sopra (vista dall'alto, USB in basso).
    Ogni riga: morsetto verde, piedino giallo S (segnale), rosso V (5V0), nero G (GND).
    Ritorna P: P['S','42'], P['V','42'], P['G','42'], P['3V3'][i], P['JACK'], P['LED'], P['RGB'], P['CAM']."""
    P = {}
    c.setFillColor(HexColor('#15191e')); c.roundRect(x, y, BW, BH, 10, stroke=0, fill=1)
    for hx, hy in ((x + 9, y + 9), (x + BW - 9, y + 9), (x + 9, y + BH - 9), (x + BW - 9, y + BH - 9)):
        c.setFillColor(HexColor('#c9ccd1')); c.circle(hx, hy, 4, stroke=0, fill=1)
        c.setFillColor(HexColor('#15191e')); c.circle(hx, hy, 2, stroke=0, fill=1)
    text(x + BW / 2, y + BH - 13, 'FREENOVE  Breakout Board ESP32-S3', 6.5, 'SB', HexColor('#cbd5e1'), 'c')
    top = y + BH - 30
    ys = [top - i * RS for i in range(20)]

    def colonna(nomi, lato):
        if lato == 'l':
            xt, xs, xv, xg, xl = x + 12, x + 31, x + 41, x + 51, x + 66
        else:
            xt, xs, xv, xg, xl = x + BW - 12, x + BW - 31, x + BW - 41, x + BW - 51, x + BW - 66
        c.setFillColor(HexColor('#2f9e57'))
        c.rect(xt - 7, ys[-1] - 6, 14, ys[0] - ys[-1] + 12, stroke=0, fill=1)
        for nome, yy in zip(nomi, ys):
            c.setFillColor(HexColor('#cfd6dc')); c.circle(xt, yy, 3.2, stroke=0, fill=1)
            c.setStrokeColor(HexColor('#6b7280')); c.setLineWidth(0.8); c.line(xt - 2, yy, xt + 2, yy)
            for xx, col in ((xs, '#e8c547'), (xv, '#e05a5a'), (xg, '#3a3a3a')):
                c.setFillColor(HexColor(col)); c.rect(xx - 3.2, yy - 3.2, 6.4, 6.4, stroke=0, fill=1)
                c.setFillColor(HexColor('#d9d9d9')); c.rect(xx - 1, yy - 1, 2, 2, stroke=0, fill=1)
            on = nome in usati
            text(xl, yy - 2.3, nome, 6.2, 'SB' if on else 'S', HexColor('#ffd166') if on else HexColor('#cbd5e1'), 'c')
            P['S', nome] = (xs, yy); P['V', nome] = (xv, yy); P['G', nome] = (xg, yy); P['T', nome] = (xt, yy)
            if on:
                c.setStrokeColor(HexColor('#ffd166')); c.setLineWidth(1.2)
                c.roundRect(xl - 9, yy - 5, 18, 10, 2, stroke=1, fill=0)
        # intestazioni colonne
        for xx, lab in ((xs, 'S'), (xv, '5V0'), (xg, 'GND')):
            text(xx, ys[-1] - 15, lab, 4.6, 'SB', HexColor('#94a3b8'), 'c')

    colonna(SINISTRA, 'l')
    colonna(DESTRA, 'r')
    # scheda ESP32-S3 CAM al centro
    ex, ew = x + 84, BW - 168
    ey, eh = y + 44, BH - 66
    c.setFillColor(HexColor('#0b0d10')); c.roundRect(ex, ey, ew, eh, 5, stroke=0, fill=1)
    c.setFillColor(HexColor('#cbd5e1')); c.roundRect(ex + 10, ey + eh - 70, ew - 20, 62, 3, stroke=0, fill=1)
    text(ex + ew / 2, ey + eh - 30, 'ESP32-S3', 8, 'SB', HexColor('#1f2937'), 'c')
    text(ex + ew / 2, ey + eh - 41, 'WROOM-1', 6, 'S', HexColor('#475569'), 'c')
    cy = ey + eh - 95
    c.setFillColor(HexColor('#111827')); c.setStrokeColor(HexColor('#64748b')); c.setLineWidth(2.2)
    c.circle(ex + ew / 2, cy, 12, stroke=1, fill=1)
    c.setFillColor(HexColor('#334155')); c.circle(ex + ew / 2, cy, 4.5, stroke=0, fill=1)
    c.setFillColor(HexColor('#e85d04')); c.rect(ex + ew / 2 - 6, cy - 34, 12, 22, stroke=0, fill=1)
    P['CAM'] = (ex + ew / 2, cy)
    # pulsanti, LED e USB
    c.setFillColor(HexColor('#4b5563')); c.rect(ex + 6, ey + 26, 12, 9, stroke=0, fill=1); c.rect(ex + ew - 18, ey + 26, 12, 9, stroke=0, fill=1)
    text(ex + 12, ey + 38, 'RST', 4.8, 'S', HexColor('#9ca3af'), 'c'); text(ex + ew - 12, ey + 38, 'BOOT', 4.8, 'S', HexColor('#9ca3af'), 'c')
    led_x = ex + ew / 2 - 14
    for i, col in enumerate(('#22c55e', '#e5e7eb', '#e5e7eb', '#60a5fa', '#f8fafc')):
        c.setFillColor(HexColor(col)); c.rect(led_x + i * 7, ey + 28, 4, 4, stroke=0, fill=1)
    P['LED'] = (led_x + 3 * 7 + 2, ey + 30); P['RGB'] = (led_x + 4 * 7 + 2, ey + 30)
    for ux in (ex + ew / 2 - 22, ex + ew / 2 + 6):
        c.setFillColor(HexColor('#9ca3af')); c.roundRect(ux, ey - 4, 16, 14, 3, stroke=0, fill=1)
    P['USB'] = (ex + ew / 2 + 14, ey + 4)
    text(ex + ew / 2 - 14, ey - 13, 'UART', 5, 'S', HexColor('#94a3b8'), 'c'); text(ex + ew / 2 + 14, ey - 13, 'USB', 5, 'S', HexColor('#94a3b8'), 'c')
    # in basso: GND (sx), jack 7-12 V e 3.3V (dx)
    gx, gy = x + 24, y + 14
    for i in range(4):
        for j in range(2):
            c.setFillColor(HexColor('#3a3a3a')); c.rect(gx + i * 9 - 3, gy + j * 9 - 3, 6, 6, stroke=0, fill=1)
    text(gx + 13, gy - 9, 'GND', 5.5, 'SB', HexColor('#cbd5e1'), 'c')
    P['GNDb'] = [(gx + i * 9, gy + 9) for i in range(4)]
    jx, jy = x + BW - 112, y + 6
    c.setFillColor(HexColor('#111111')); c.rect(jx, jy, 26, 30, stroke=0, fill=1)
    c.setFillColor(HexColor('#3f3f46')); c.circle(jx + 13, jy + 15, 6, stroke=0, fill=1)
    text(jx + 13, jy - 4, '7–12V', 5.5, 'SB', HexColor('#cbd5e1'), 'c')
    P['JACK'] = (jx + 13, jy + 2)
    px, py = x + BW - 70, y + 14
    for i in range(4):
        for j in range(2):
            c.setFillColor(HexColor('#f0a0b4')); c.rect(px + i * 9 - 3, py + j * 9 - 3, 6, 6, stroke=0, fill=1)
    text(px + 13, py - 9, '3.3V', 5.5, 'SB', HexColor('#cbd5e1'), 'c')
    P['3V3'] = [(px + i * 9, py + 9) for i in range(4)]
    if alim:
        alimentatore(P['JACK'])
    if evid:
        sx, sy = P[evid]
        lab = {'LED': 'LED blu (GPIO2)', 'RGB': 'LED RGB (GPIO48)', 'CAM': 'fotocamera'}[evid]
        c.setStrokeColor(ORANGE); c.setLineWidth(2.4); c.circle(sx, sy, 10 if evid != 'CAM' else 16, stroke=1, fill=0)
        c.setLineWidth(2); c.bezier(sx + 10, sy, sx + 90, sy + 10, x + BW + 20, sy + 40, x + BW + 40, sy + 40)
        etichetta(x + BW + 44, sy + 37, lab, ORANGE, 'l', 9)
    return P


def alimentatore(jack):
    """Alimentatore 12 V con spinotto nel jack della breakout."""
    jx, jy = jack
    ax, ay = jx + 150, jy - 2
    c.setStrokeColor(BLK); c.setLineWidth(3)
    c.bezier(jx, jy, jx, jy - 12, ax - 40, ay + 14, ax, ay + 14)
    c.setFillColor(HexColor('#1f2937')); c.roundRect(ax, ay, 60, 30, 5, stroke=0, fill=1)
    text(ax + 30, ay + 17, '12 V', 8, 'SB', white, 'c')
    text(ax + 30, ay + 6, 'alimentatore', 5.5, 'S', HexColor('#cbd5e1'), 'c')


def lab_pin(P, nome, col, lato='r', dx=0):
    """Etichetta del GPIO accanto al morsetto."""
    x, y = P['T', nome]
    etichetta(x + (14 if lato == 'r' else -14) + dx, y - 3, nome, col, 'l' if lato == 'r' else 'r', 7)


# ------------------------------------------------------------------ disegni dei progetti
D = {}


def disegno(fn):
    D[fn.__name__[2:]] = fn
    return fn


BX, BY = 0, 0           # breakout in basso a sinistra (280 x 260)


def bb_std(ncol=16, x0=210):
    """Breadboard in alto a destra."""
    return bb(x0, 300, ncol)


def bb_mini(x0, y0, ncol=8, s=0.7, sotto=True):
    """Breadboard rimpicciolita (per i disegni affollati). foro() restituisce coordinate del disegno."""
    c.saveState(); c.translate(x0, y0); c.scale(s, s)
    f = bb(0, 0, ncol, sotto=sotto)
    c.restoreState()
    return lambda col, r: (x0 + f(col, r)[0] * s, y0 + f(col, r)[1] * s)


def partitore_mini(foro, ingresso, nome_in, uscita, gnd, col_in=ORANGE):
    """Partitore 1 kOhm / 2 kOhm sulla breadboard piccola: segnale in e6, 1 kOhm c6-c3, 2 kOhm a3 -> fila -,
    da d3 all'ingresso della scheda. ingresso/uscita/gnd: liste di punti per i fili."""
    resistenza(F(foro, 'c6'), F(foro, 'c3'), B1K)
    text((F(foro, 'b4')[0] + F(foro, 'b5')[0]) / 2, F(foro, 'b4')[1] - 2, '1 kΩ', 6.5, 'SB', GREY, 'c')
    resistenza(F(foro, 'a3'), F(foro, '-3'), B2K)
    text(F(foro, 'a3')[0] - 7, (F(foro, 'a3')[1] + F(foro, '-3')[1]) / 2 - 2, '2 kΩ', 6.5, 'SB', GREY, 'r')
    via(ingresso + [F(foro, 'e6')], col_in)
    text(F(foro, 'e6')[0] + 8, F(foro, 'e6')[1] + 6, nome_in, 6.5, 'SB', col_in, 'l')
    via([F(foro, 'd3')] + uscita, YEL)
    via([F(foro, '-1')] + gnd, BLK)


def gnd_bb(P, foro, row='19', col=1):
    filo(P['G', row], foro(col, '-b'), BLK, 'r', 'd', 30, 40)


@disegno
def d_blink():
    breakout(100, 150, evid='LED')


@disegno
def d_rgb():
    breakout(100, 150, evid='RGB')


@disegno
def d_photo():
    breakout(100, 150, evid='CAM')


@disegno
def d_visione_ai():
    breakout(100, 150, evid='CAM')


@disegno
def d_stream():
    breakout(100, 150, evid='CAM')


@disegno
def d_dimmer():
    P = breakout(BX, BY, usati=('21',))
    foro = bb_std()
    led_bb(foro, 6, '#e33b3b', 'LED')
    res_vert(foro, 7)
    filo(P['S', '21'], foro(6, 'j'), BLUEW, 'r', 'd', 70, 120)
    gnd_bb(P, foro, '20', 3)


@disegno
def d_button():
    P = breakout(BX, BY, usati=('47',))
    foro = bb_std()
    pulsante_bb(foro, 6)
    filo(P['S', '47'], foro(6, 'j'), GREEN, 'r', 'd', 70, 120)
    filo(foro(8, 'j'), foro(8, '-b'), BLK, 'd', 'd', 4, 4)
    gnd_bb(P, foro, '20', 3)


def _buzzer(P, foro, c1=8):
    due_piedini(foro, c1, c1 + 2, 'h', corpo_buzzer, 'buzzer passivo')
    filo(P['S', '14'], foro(c1, 'j'), VIOLA, 'l', 'd', 20, 330)
    filo(foro(c1 + 2, 'j'), foro(c1 + 2, '-b'), BLK, 'd', 'd', 4, 4)
    lab_pin(P, '14', VIOLA, 'l')


@disegno
def d_buzzer():
    P = breakout(BX, BY, usati=('14',))
    foro = bb_std()
    _buzzer(P, foro)
    gnd_bb(P, foro, '20', 3)


@disegno
def d_clock():
    d_buzzer()


@disegno
def d_pot():
    P = breakout(BX, BY, usati=('1',))
    foro = bb_std()
    potenziometro_bb(foro, 6)
    filo(P['3V3'][3], foro(6, 'j'), RED, 'r', 'd', 60, 150)
    filo(P['S', '1'], foro(8, 'j'), CYAN, 'r', 'd', 60, 60)
    filo(foro(10, 'j'), foro(10, '-b'), BLK, 'd', 'd', 4, 4)
    gnd_bb(P, foro, '20', 3)
    etichetta(P['3V3'][0][0] + 12, P['3V3'][0][1] + 12, '3.3V', RED, 'c', 6)


def _ldr(P, foro, col=6, segn='1'):
    due_piedini(foro, col, col + 2, 'h', corpo_ldr, 'fotoresistenza')
    filo(P['3V3'][3], foro(col, 'j'), RED, 'r', 'd', 60, 150)
    res_vert(foro, col + 2, 'i', '-b', B10K)
    filo(P['S', segn], foro(col + 2, 'g'), CYAN, 'r', 'd', 50, 90)
    etichetta(P['3V3'][0][0] + 12, P['3V3'][0][1] + 12, '3.3V', RED, 'c', 6)


@disegno
def d_light():
    P = breakout(BX, BY, usati=('1',))
    foro = bb_std()
    _ldr(P, foro)
    gnd_bb(P, foro, '20', 3)


def dht11(x, y):
    c.setFillColor(HexColor('#1f4fa8')); c.roundRect(x, y, 46, 30, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#2563eb')); c.roundRect(x + 8, y + 30, 30, 34, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#bfdbfe'))
    for i in range(4):
        for j in range(3): c.rect(x + 12 + j * 8, y + 36 + i * 7, 5, 4, stroke=0, fill=1)
    text(x + 23, y + 16, 'DHT11', 6.5, 'SB', white, 'c')
    pins = {}
    for i, n in enumerate(['S', '+', '–']):
        px = x + 10 + i * 13
        c.setStrokeColor(HexColor('#a0a0a0')); c.setLineWidth(1.8); c.line(px, y, px, y - 12)
        text(px, y + 3, n, 6, 'SB', white, 'c')
        pins[n] = (px, y - 12)
    return pins


@disegno
def d_dht():
    P = breakout(BX, BY, usati=('39',))
    d = dht11(390, 300)
    filo(P['S', '39'], d['S'], GREEN, 'r', 'd', 80, 90)
    filo(P['3V3'][3], d['+'], RED, 'r', 'd', 60, 140)
    filo(P['G', '37'], d['–'], BLK, 'r', 'd', 120, 70)


@disegno
def d_distance():
    P = breakout(BX, BY, usati=('41', '40', '14'), alim=True)
    foro = bb_std()
    h = hcsr04(330, 120)
    filo(h['Vcc'], P['V', '41'], RED, 'd', 'r', 30, 60)
    filo(h['Trig'], P['S', '41'], BLUEW, 'd', 'r', 40, 50)
    # partitore: Echo in e14 -> 1 kOhm (c14-c11) -> colonna 11: 2 kOhm (b11 -> fila -) e filo da d11 al GPIO40
    resistenza(F(foro, 'c14'), F(foro, 'c11'), B1K)
    text(F(foro, 'c12')[0] + 8, F(foro, 'c12')[1] + 9, '1 kΩ', 7, 'SB', GREY, 'c')
    res_vert(foro, 11, 'i', '-b', B2K)
    text(F(foro, 'b11')[0] - 10, F(foro, 'b11')[1] - 6, '2 kΩ', 7, 'SB', GREY, 'r')
    e = F(foro, 'e14')
    via([h['Echo'], (h['Echo'][0], 96), (478, 130), (506, 300), (470, e[1] + 30), e], ORANGE)
    text(e[0] + 8, e[1] + 8, 'Echo', 7, 'SB', ORANGE, 'l')
    filo(foro(11, 'g'), P['S', '40'], YEL, 'l', 'r', 60, 90)
    filo(h['Gnd'], P['G', '40'], BLK, 'd', 'r', 50, 40)
    _buzzer(P, foro, 4)
    gnd_bb(P, foro, '20', 2)


@disegno
def d_joystick():
    P = breakout(BX, BY, usati=('1', '3', '47'))
    m = modulo(340, 330, 130, 80, 'Joystick', ['GND', '+5V', 'VRx', 'VRy', 'SW'], '#111827', step=16)
    c.setFillColor(HexColor('#4b5563')); c.circle(405, 382, 18, stroke=0, fill=1)
    c.setFillColor(HexColor('#111')); c.circle(405, 382, 9, stroke=0, fill=1)
    filo(P['G', '2'], m['GND'], BLK, 'r', 'd', 60, 120)
    filo(P['3V3'][3], m['+5V'], RED, 'r', 'd', 50, 200)
    filo(P['S', '1'], m['VRx'], CYAN, 'r', 'd', 80, 140)
    filo(P['S', '3'], m['VRy'], BLUEW, 'l', 'u', 20, 30)
    filo(P['S', '47'], m['SW'], GREEN, 'r', 'd', 120, 220)
    lab_pin(P, '3', BLUEW, 'l')
    text(404, 270, '+5V del joystick → 3.3V della breakout', 7, 'S', GREY, 'c')


@disegno
def d_ir():
    P = breakout(BX, BY, usati=('38',))
    m = modulo(390, 300, 70, 50, 'IR', ['G', 'R', 'Y'], '#111827', step=16)
    c.setFillColor(HexColor('#374151')); c.circle(425, 330, 9, stroke=0, fill=1)
    filo(P['G', '36'], m['G'], BLK, 'r', 'd', 90, 70)
    filo(P['3V3'][3], m['R'], RED, 'r', 'd', 60, 160)
    filo(P['S', '38'], m['Y'], GREEN, 'r', 'd', 110, 100)


@disegno
def d_mpu6050():
    P = breakout(BX, BY, usati=('21', '47'))
    m = modulo(350, 330, 120, 60, 'MPU-6050 (GY-521)', ['VCC', 'GND', 'SCL', 'SDA', 'XDA', 'XCL', 'AD0', 'INT'], '#1d4ed8', step=12)
    filo(P['3V3'][3], m['VCC'], RED, 'r', 'd', 50, 200)
    filo(P['G', '2'], m['GND'], BLK, 'r', 'd', 60, 120)
    filo(P['S', '47'], m['SCL'], GREEN, 'r', 'd', 80, 200)
    filo(P['S', '21'], m['SDA'], BLUEW, 'r', 'd', 100, 220)


def servo_spinotto(P, riga, sx=430, sy=330):
    s = servo(sx, sy)
    g, v, si = P['G', riga], P['V', riga], P['S', riga]
    c.setFillColor(HexColor('#111111')); c.rect(g[0] - 5, g[1] - 6, (si[0] - g[0]) + 10, 12, stroke=0, fill=1)
    for (a, col, k) in ((si, ORANGE, 0), (v, RED, 1), (g, BROWN, 2)):
        b = s[['arancione', 'rosso', 'marrone'][k]]
        wire(a, b, col, (a[0] + 60 - k * 6, a[1] + 40), (b[0] - 70, b[1]), w=2.6)
    etichetta(sx, sy - 40, 'spinotto nella riga ' + riga + ' (marrone su nero)', ORANGE, 'c', 7)


@disegno
def d_servo():
    P = breakout(BX, BY, usati=('42',), alim=True)
    servo_spinotto(P, '42')


@disegno
def d_webled():
    d_servo()


@disegno
def d_pancam():
    P = breakout(BX, BY, usati=('42',), alim=True)
    servo_spinotto(P, '42')
    c.setStrokeColor(ORANGE); c.setLineWidth(2); c.circle(*P['CAM'], 16, stroke=1, fill=0)


@disegno
def d_radar():
    P = breakout(BX, BY, usati=('42', '41', '40'), alim=True)
    s = servo(420, 80)
    for (k, col) in ((0, ORANGE), (1, RED), (2, BROWN)):
        a = P[['S', 'V', 'G'][k], '42']
        b = s[['arancione', 'rosso', 'marrone'][k]]
        wire(a, b, col, (a[0] + 50 + k * 6, a[1] - 20), (b[0] - 60, b[1]), w=2.4)
    foro = bb(270, 310, 12)
    h = hcsr04(330, 150)
    # cavetti maschio-femmina dal sensore: Vcc e Gnd alle file + e - della breadboard, Trig al morsetto 41
    via([h['Vcc'], (h['Vcc'][0], 120), (F(foro, '+12')[0] + 14, 250), F(foro, '+12')], RED)
    via([h['Gnd'], (h['Gnd'][0], 118), (F(foro, '-12')[0] + 22, 262), F(foro, '-12')], BLK)
    t41 = P['T', '41']
    via([h['Trig'], (h['Trig'][0], 112), (t41[0] + 40, t41[1] + 30), (t41[0] + 14, t41[1]), t41], BLUEW)
    # partitore sulla breadboard: Echo in e11 -> 1 kOhm (c11-c7) -> 2 kOhm (a7 -> fila -); da e7 al GPIO40
    resistenza(F(foro, 'c7'), F(foro, 'c11'), B1K)
    text(F(foro, 'c9')[0], F(foro, 'c9')[1] + 10, '1 kΩ', 7, 'SB', GREY, 'c')
    resistenza(F(foro, 'a7'), F(foro, '-7'), B2K)
    text(F(foro, 'a7')[0] - 10, F(foro, 'a7')[1] - 14, '2 kΩ', 7, 'SB', GREY, 'r')
    e = F(foro, 'e11')
    via([h['Echo'], (h['Echo'][0], 126), (480, 170), (496, 300), (484, e[1] + 22), e], ORANGE)
    text(e[0] + 8, e[1] + 10, 'Echo', 7, 'SB', ORANGE, 'l')
    t40, tg, t5 = P['T', '40'], P['T', 'GND'], P['T', '5V']
    via([F(foro, 'e7'), (F(foro, 'e7')[0] - 30, F(foro, 'e7')[1] + 10), (t40[0] + 50, t40[1] + 20), (t40[0] + 14, t40[1]), t40], YEL)
    via([F(foro, '-2'), (F(foro, '-2')[0] - 10, 285), (tg[0] + 40, tg[1] + 10), (tg[0] + 12, tg[1]), tg], BLK)
    via([F(foro, '+1'), (F(foro, '+1')[0] - 20, 290), (140, 268), (20, 255), (2, 120), (4, t5[1] + 12), t5], RED)
    text(395, 255, 'dal sensore: cavetti maschio-femmina', 6.5, 'S', GREY, 'c')
    text(395, 245, 'verso i morsetti verdi: maschio-maschio', 6.5, 'S', GREY, 'c')
    text(420, 230, 'sensore fissato sopra il servo', 7, 'S', GREY, 'c')


@disegno
def d_dcmotor():
    P = breakout(BX, BY, usati=('21', '47'), alim=True)
    foro = bb(200, 300, 16)
    pin = chip_bb(foro, 5, 'L293D')
    col = lambda n: pin(n)[0]
    filo(P['V', '19'], foro(1, '+b'), RED, 'r', 'd', 30, 40)
    filo(P['G', '20'], foro(2, '-b'), BLK, 'r', 'd', 30, 40)
    for n, r in ((1, '+b'), (8, '+b'), (4, '-b'), (5, '-b')):
        filo(foro(col(n), 'j'), foro(col(n), r), RED if r == '+b' else BLK, 'd', 'd', 4, 4)
    filo(foro(col(16), 'a'), foro(15, 'a'), RED, 'u', 'u', 18, 18)
    filo(foro(15, 'j'), foro(15, '+b'), RED, 'd', 'd', 4, 4)
    filo(P['S', '21'], foro(col(2), 'i'), BLUEW, 'r', 'd', 60, 90)
    filo(P['S', '47'], foro(col(7), 'i'), GREEN, 'r', 'd', 80, 100)
    m1, m2 = motore_dc(450, 150, 'motore + elica')
    filo(foro(col(3), 'h'), m1, HexColor('#6b7280'), 'd', 'l', 120, 60, w=2.4)
    filo(foro(col(6), 'h'), m2, HexColor('#6b7280'), 'd', 'l', 110, 50, w=2.4)


@disegno
def d_stepper():
    P = breakout(BX, BY, usati=('21', '47', '14', '1'), alim=True)
    m = modulo(320, 320, 150, 90, 'ULN2003', ['IN1', 'IN2', 'IN3', 'IN4', '+', '–'], '#15803d', step=16)
    for i in range(4):
        c.setFillColor(HexColor('#ef4444')); c.circle(340 + i * 12, 395, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#c0c4cc')); c.circle(460, 450, 30, stroke=0, fill=1)
    c.setFillColor(HexColor('#6b7280')); c.circle(460, 450, 5, stroke=0, fill=1)
    text(400, 450, '28BYJ-48', 7, 'SB', GREY, 'c')
    filo(P['S', '21'], m['IN1'], BLUEW, 'r', 'd', 50, 150)
    filo(P['S', '47'], m['IN2'], GREEN, 'r', 'd', 70, 150)
    filo(P['S', '14'], m['IN3'], VIOLA, 'l', 'u', 20, 60)
    filo(P['S', '1'], m['IN4'], CYAN, 'r', 'd', 60, 200)
    filo(P['V', '19'], m['+'], RED, 'r', 'd', 90, 140)
    filo(P['G', '20'], m['–'], BLK, 'r', 'd', 110, 150)
    lab_pin(P, '14', VIOLA, 'l')


@disegno
def d_matrix():
    P = breakout(BX, BY, usati=('21', '47', '14'), alim=True)
    c.setFillColor(HexColor('#111827')); c.rect(350, 340, 110, 110, stroke=0, fill=1)
    for i in range(8):
        for j in range(8):
            c.setFillColor(HexColor('#ef4444') if (i + j) % 3 == 0 else HexColor('#4b1d1d'))
            c.circle(358 + j * 13.5, 348 + i * 13.5, 4, stroke=0, fill=1)
    m = modulo(350, 300, 110, 40, 'MAX7219', ['VCC', 'GND', 'DIN', 'CS', 'CLK'], '#1d4ed8', step=16)
    filo(P['V', '19'], m['VCC'], RED, 'r', 'd', 60, 120)
    filo(P['G', '20'], m['GND'], BLK, 'r', 'd', 80, 120)
    filo(P['S', '21'], m['DIN'], BLUEW, 'r', 'd', 100, 150)
    filo(P['S', '47'], m['CS'], GREEN, 'r', 'd', 120, 150)
    filo(P['S', '14'], m['CLK'], VIOLA, 'l', 'u', 20, 60)
    lab_pin(P, '14', VIOLA, 'l')


@disegno
def d_oled():
    P = breakout(BX, BY, usati=('21', '47', '39'))
    c.setFillColor(HexColor('#1e3a8a')); c.roundRect(320, 380, 100, 70, 4, stroke=0, fill=1)
    c.setFillColor(HexColor('#0b0f19')); c.rect(328, 390, 84, 48, stroke=0, fill=1)
    c.setFillColor(HexColor('#7dd3fc'))
    for i in range(3): c.rect(334, 426 - i * 12, 60 - i * 12, 4, stroke=0, fill=1)
    m = modulo(320, 360, 100, 20, 'OLED', ['GND', 'VCC', 'SCL', 'SDA'], '#1e3a8a', step=16)
    filo(P['G', '2'], m['GND'], BLK, 'r', 'd', 50, 160)
    filo(P['3V3'][3], m['VCC'], RED, 'r', 'd', 40, 240)
    filo(P['S', '47'], m['SCL'], GREEN, 'r', 'd', 70, 200)
    filo(P['S', '21'], m['SDA'], BLUEW, 'r', 'd', 90, 210)
    d = dht11(450, 220)
    filo(P['S', '39'], d['S'], CYAN, 'r', 'd', 80, 60)
    filo(P['3V3'][2], d['+'], RED, 'r', 'd', 30, 140)
    filo(P['G', '37'], d['–'], BLK, 'r', 'd', 120, 50)
    text(473, 300, 'facoltativo', 6.5, 'S', GREY, 'c')


@disegno
def d_ring():
    P = breakout(BX, BY, usati=('21',), alim=True)
    cx, cy = 420, 380
    c.setFillColor(HexColor('#111827')); c.circle(cx, cy, 52, stroke=0, fill=1)
    c.setFillColor(white); c.circle(cx, cy, 30, stroke=0, fill=1)
    cols = ['#ef4444', '#f59e0b', '#22c55e', '#06b6d4', '#3b82f6', '#a855f7']
    for i in range(16):
        a = i * math.pi / 8
        c.setFillColor(HexColor(cols[i % 6])); c.circle(cx + 41 * math.cos(a), cy + 41 * math.sin(a), 5, stroke=0, fill=1)
    m = modulo(380, 310, 80, 20, '', ['5V', 'GND', 'DIN'], '#111827', step=18)
    filo(P['V', '21'], m['5V'], RED, 'r', 'd', 60, 100)
    filo(P['G', '19'], m['GND'], BLK, 'r', 'd', 80, 110)
    filo(P['S', '21'], m['DIN'], BLUEW, 'r', 'd', 100, 120)


@disegno
def d_meteo():
    P = breakout(BX, BY, usati=('39', '1'))
    foro = bb(200, 300, 11)
    _ldr(P, foro, 4)
    gnd_bb(P, foro, '20', 2)
    d = dht11(450, 330)
    filo(P['S', '39'], d['S'], GREEN, 'r', 'd', 140, 160)
    filo(P['3V3'][2], d['+'], RED, 'r', 'd', 140, 200)
    filo(P['G', '37'], d['–'], BLK, 'r', 'd', 160, 170)


def pir(x, y):
    c.setFillColor(HexColor('#15803d')); c.rect(x, y, 70, 40, stroke=0, fill=1)
    c.setFillColor(HexColor('#f3f4f6')); c.setStrokeColor(HexColor('#d1d5db')); c.setLineWidth(1)
    c.wedge(x + 8, y + 10, x + 62, y + 64, 0, 180, stroke=1, fill=1)
    pins = {}
    for i, n in enumerate(['VCC', 'OUT', 'GND']):
        px = x + 19 + i * 16
        c.setStrokeColor(HexColor('#a0a0a0')); c.setLineWidth(1.8); c.line(px, y, px, y - 12)
        text(px, y + 3, n, 5.5, 'SB', white, 'c')
        pins[n] = (px, y - 12)
    text(x + 35, y + 70, 'sensore PIR', 7, 'SB', GREY, 'c')
    return pins


@disegno
def d_pircam():
    P = breakout(BX, BY, usati=('41',), alim=True)
    m = pir(390, 300)
    filo(P['V', '41'], m['VCC'], RED, 'r', 'd', 60, 90)
    filo(P['S', '41'], m['OUT'], GREEN, 'r', 'd', 80, 100)
    filo(P['G', '41'], m['GND'], BLK, 'r', 'd', 100, 110)
    c.setStrokeColor(ORANGE); c.setLineWidth(2); c.circle(*P['CAM'], 16, stroke=1, fill=0)


def l298n(x, y):
    c.setFillColor(HexColor('#b91c1c')); c.roundRect(x, y, 140, 110, 5, stroke=0, fill=1)
    c.setFillColor(HexColor('#111827')); c.rect(x + 50, y + 45, 40, 50, stroke=0, fill=1)
    for i in range(6):
        c.setFillColor(HexColor('#374151')); c.rect(x + 52 + i * 6, y + 80, 4, 20, stroke=0, fill=1)
    text(x + 70, y + 34, 'L298N', 8, 'SB', white, 'c')
    pins = {}
    for n, px, py in (('OUT1', x, y + 86), ('OUT2', x, y + 70), ('OUT3', x + 140, y + 86), ('OUT4', x + 140, y + 70)):
        c.setFillColor(HexColor('#2563eb')); c.rect(px - 5, py - 5, 10, 10, stroke=0, fill=1)
        pins[n] = (px + (-5 if px == x else 5), py)
    for i, n in enumerate(['+12V', 'GND', '+5V']):
        px = x + 14 + i * 14
        c.setFillColor(HexColor('#2563eb')); c.rect(px - 5, y + 2, 10, 12, stroke=0, fill=1)
        text(px, y + 18, n, 5, 'SB', white, 'c')
        pins[n] = (px, y + 2)
    for i, n in enumerate(['ENA', 'IN1', 'IN2', 'IN3', 'IN4', 'ENB']):
        px = x + 70 + i * 11
        c.setStrokeColor(HexColor('#a0a0a0')); c.setLineWidth(1.6); c.line(px, y, px, y - 10)
        c.saveState(); c.translate(px + 2, y + 4); c.rotate(90); c.setFont('S', 5); c.setFillColor(white)
        c.drawString(0, 0, n); c.restoreState()
        pins[n] = (px, y - 10)
    for px in (pins['ENA'], pins['ENB']):
        c.setFillColor(HexColor('#111111')); c.rect(px[0] - 3, px[1] - 4, 6, 10, stroke=0, fill=1)
    return pins


def _robot(P, motori_y=430):
    m = l298n(330, 150)
    ma = motoriduttore(300, motori_y, 'motore SX')
    mb = motoriduttore(470, motori_y, 'motore DX')
    grey = HexColor('#6b7280')
    filo(m['OUT1'], ma[1], grey, 'l', 'l', 30, 40, w=2.4)
    filo(m['OUT2'], ma[0], grey, 'l', 'l', 50, 50, w=2.4)
    filo(m['OUT3'], (mb[1][0] + 56, mb[1][1]), grey, 'r', 'r', 20, 20, w=2.4)
    filo(m['OUT4'], (mb[0][0] + 56, mb[0][1]), grey, 'r', 'r', 30, 30, w=2.4)
    b = batterie(300, 40)
    filo(b['+'], m['+12V'], RED, 'r', 'd', 20, 60)
    filo(b['-'], m['GND'], BLK, 'r', 'd', 30, 70)
    filo(P['S', '21'], m['IN1'], BLUEW, 'r', 'd', 40, 60)
    filo(P['S', '47'], m['IN2'], GREEN, 'r', 'd', 50, 70)
    filo(P['S', '14'], m['IN3'], VIOLA, 'l', 'd', 20, 150)
    filo(P['S', '1'], m['IN4'], CYAN, 'r', 'd', 60, 90)
    filo(P['G', '20'], m['GND'], BLK, 'r', 'd', 40, 90)
    lab_pin(P, '14', VIOLA, 'l')
    pb = powerbank(170, 300)
    usb = P['USB'] if 'USB' in P else (BX + BW / 2 + 14, BY + 44)
    c.setStrokeColor(HexColor('#9ca3af')); c.setLineWidth(3)
    c.bezier(pb[0] - 40, 300, pb[0] - 40, 250, usb[0], usb[1] + 60, usb[0], usb[1])
    text(210, 345, 'power bank → porta USB della scheda', 6.5, 'S', GREY, 'c')
    return m


@disegno
def d_car():
    P = breakout(BX, BY, usati=('21', '47', '14', '1'))
    _robot(P)


@disegno
def d_fpvcar():
    P = breakout(BX, BY, usati=('21', '47', '14', '1'))
    _robot(P)
    c.setStrokeColor(ORANGE); c.setLineWidth(2); c.circle(*P['CAM'], 16, stroke=1, fill=0)


@disegno
def d_autocar():
    P = breakout(BX, BY, usati=('21', '47', '14', '1', '42', '41', '40'))
    m = _robot(P, motori_y=490)
    s = servo(410, 330)
    filo(P['S', '42'], s['arancione'], ORANGE, 'r', 'r', 70, 60, w=2.4)
    filo(m['+5V'], s['rosso'], RED, 'd', 'r', 30, 90, w=2.4)
    filo(P['G', '42'], s['marrone'], BROWN, 'r', 'r', 80, 70, w=2.4)
    c.setFillColor(HexColor('#1f4fa8')); c.roundRect(370, 395, 80, 30, 3, stroke=0, fill=1)
    for cx in (388, 432):
        c.setFillColor(HexColor('#c9ccd1')); c.circle(cx, 410, 11, stroke=0, fill=1)
    text(410, 429, 'HC-SR04 sul servo', 6.5, 'SB', GREY, 'c')
    hp = {'Vcc': (392, 395), 'Trig': (402, 395), 'Echo': (416, 395), 'Gnd': (428, 395)}
    filo(hp['Trig'], P['S', '41'], BLUEW, 'd', 'r', 40, 140, w=2.2)
    fm = bb_mini(8, 320, 8)
    text(F(fm, 'j4')[0] + 8, F(fm, 'j4')[1] + 22, 'breadboard piccola: partitore Echo', 7, 'SB', GREY, 'c')
    e = hp['Echo']
    partitore_mini(fm, [e, (e[0] + 6, 470), (200, 505), (150, 470), (F(fm, 'e6')[0] + 30, F(fm, 'e6')[1] + 10)], 'Echo',
                   [(F(fm, 'd3')[0] - 14, 300), (200, 240), (P['S', '40'][0] + 30, P['S', '40'][1] + 10), P['S', '40']],
                   [(F(fm, '-1')[0] - 6, 290), (170, 250), (P['G', '40'][0] + 20, P['G', '40'][1] + 14), P['G', '40']])
    filo(hp['Vcc'], m['+5V'], RED, 'd', 'd', 60, 40, w=2.2)
    filo(hp['Gnd'], P['G', '41'], BLK, 'd', 'r', 60, 170, w=2.2)


def tcrt(x, y, nome):
    c.setFillColor(HexColor('#1d4ed8')); c.roundRect(x, y, 46, 50, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#111827')); c.circle(x + 15, y + 38, 5, stroke=0, fill=1)
    c.setFillColor(HexColor('#60a5fa')); c.circle(x + 31, y + 38, 5, stroke=0, fill=1)
    text(x + 23, y + 56, nome, 6.5, 'SB', GREY, 'c')
    pins = {}
    for i, n in enumerate(['VCC', 'GND', 'DO']):
        px = x + 9 + i * 14
        c.setStrokeColor(HexColor('#a0a0a0')); c.setLineWidth(1.8); c.line(px, y, px, y - 12)
        text(px, y + 4, n, 5, 'SB', white, 'c')
        pins[n] = (px, y - 12)
    return pins


@disegno
def d_line():
    P = breakout(BX, BY, usati=('21', '47', '14', '1', '41', '42'))
    _robot(P)
    a = tcrt(40, 400, 'sensore SX')
    b = tcrt(110, 400, 'sensore DX')
    filo(P['S', '41'], a['DO'], GREEN, 'r', 'd', 30, 60, w=2.4)
    filo(P['S', '42'], b['DO'], YEL, 'r', 'd', 20, 50, w=2.4)
    filo(P['3V3'][3], a['VCC'], RED, 'r', 'd', 20, 240, w=2.2)
    filo(P['3V3'][2], b['VCC'], RED, 'r', 'd', 15, 230, w=2.2)
    filo(P['G', '35'], a['GND'], BLK, 'r', 'd', 15, 80, w=2.2)
    filo(P['G', '36'], b['GND'], BLK, 'r', 'd', 10, 70, w=2.2)


# ------------------------------------------------------------------ domotica
def bme280(x, y):
    m = modulo(x, y, 64, 52, 'BME280', ['VIN', 'GND', 'SCL', 'SDA'], '#7c3aed', step=13)
    c.setFillColor(HexColor('#d1d5db')); c.rect(x + 26, y + 18, 12, 12, stroke=0, fill=1)
    c.setFillColor(HexColor('#111827')); c.circle(x + 35, y + 21, 1.4, stroke=0, fill=1)
    return m


@disegno
def d_clima():
    P = breakout(BX, BY, usati=('21', '47'))
    m = bme280(380, 340)
    filo(P['3V3'][3], m['VIN'], RED, 'r', 'd', 60, 200)
    filo(P['G', '20'], m['GND'], BLK, 'r', 'd', 70, 160)
    filo(P['S', '47'], m['SCL'], GREEN, 'r', 'd', 90, 190)
    filo(P['S', '21'], m['SDA'], BLUEW, 'r', 'd', 110, 200)
    text(412, 420, 'lontano dalla scheda: scalda', 6.5, 'S', GREY, 'c')


def contatto(x, y, nome):
    """Contatto magnetico MC-38: corpo con due fili + magnete separato."""
    c.setFillColor(HexColor('#f3f4f6')); c.setStrokeColor(HexColor('#9ca3af')); c.setLineWidth(1)
    c.roundRect(x, y, 56, 16, 3, stroke=1, fill=1)
    c.roundRect(x, y + 22, 56, 12, 3, stroke=1, fill=1)
    text(x + 28, y + 25, 'magnete', 5.5, 'S', GREY, 'c')
    text(x + 28, y + 42, nome, 7, 'SB', GREY, 'c')
    return {'1': (x + 18, y), '2': (x + 38, y)}


def _buzzer_volante(P, x, y):
    c.setFillColor(HexColor('#1e1e1e')); c.circle(x, y, 14, stroke=0, fill=1)
    c.setFillColor(HexColor('#3d3d3d')); c.circle(x, y, 4, stroke=0, fill=1)
    text(x - 10, y + 10, '+', 7, 'SB', RED, 'c')
    text(x, y + 20, 'buzzer passivo', 6.5, 'SB', GREY, 'c')
    pp, pm = (x - 5, y - 26), (x + 5, y - 26)
    c.setStrokeColor(HexColor('#9a9a9a')); c.setLineWidth(1.8)
    c.line(x - 5, y - 13, *pp); c.line(x + 5, y - 13, *pm)
    return pp, pm


@disegno
def d_allarme():
    P = breakout(BX, BY, usati=('39', '40', '41', '14'), alim=True)
    a = contatto(320, 440, 'porta')
    b = contatto(420, 440, 'finestra')
    filo(P['S', '39'], a['1'], GREEN, 'r', 'd', 60, 120)
    filo(P['G', '39'], a['2'], BLK, 'r', 'd', 80, 110)
    filo(P['S', '40'], b['1'], BLUEW, 'r', 'd', 120, 140)
    filo(P['G', '40'], b['2'], BLK, 'r', 'd', 140, 130)
    m = pir(410, 300)
    filo(P['V', '41'], m['VCC'], RED, 'r', 'd', 50, 70)
    filo(P['S', '41'], m['OUT'], YEL, 'r', 'd', 70, 80)
    filo(P['G', '41'], m['GND'], BLK, 'r', 'd', 90, 90)
    pp, pm = _buzzer_volante(P, 120, 340)
    filo(P['S', '14'], pp, VIOLA, 'r', 'd', 40, 60)
    filo(P['G', '14'], pm, BLK, 'r', 'd', 30, 70)
    c.setStrokeColor(ORANGE); c.setLineWidth(2); c.circle(*P['CAM'], 16, stroke=1, fill=0)


@disegno
def d_wifi_csi():
    P = breakout(BX, BY, usati=('21', '14'))
    foro = bb_std()
    led_bb(foro, 4, '#16a34a', 'LED')
    res_vert(foro, 5)
    filo(P['S', '21'], foro(4, 'j'), BLUEW, 'r', 'd', 70, 120)
    _buzzer(P, foro, 9)
    gnd_bb(P, foro, '20', 2)


def _devkit(x, y, nome, col='#0ea5e9'):
    """ESP32 DevKit sulla basetta con il jack, vista dall'alto (in piccolo)."""
    c.setFillColor(HexColor('#111827')); c.roundRect(x - 34, y - 22, 68, 44, 5, stroke=0, fill=1)
    c.setFillColor(HexColor('#1e3a8a')); c.roundRect(x - 22, y - 16, 44, 32, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#cbd5e1')); c.rect(x - 12, y - 6, 24, 18, stroke=0, fill=1)
    text(x, y + 1, 'ESP32', 5.5, 'SB', HexColor('#1e3a8a'), 'c')
    c.setFillColor(HexColor('#9ca3af')); c.rect(x - 4, y - 22, 8, 6, stroke=0, fill=1)
    c.setFillColor(HexColor(col)); c.circle(x + 16, y - 10, 2.2, stroke=0, fill=1)
    text(x, y - 36, nome, 8, 'SB', black, 'c')
    return (x, y)


@disegno
def d_wifi_csi_nodo():
    # pianta della stanza
    c.setFillColor(HexColor('#f8fafc')); c.setStrokeColor(HexColor('#94a3b8')); c.setLineWidth(4)
    c.rect(40, 60, 440, 400, stroke=1, fill=1)
    c.setStrokeColor(HexColor('#f8fafc')); c.setLineWidth(6); c.line(330, 60, 400, 60)
    c.setStrokeColor(HexColor('#94a3b8')); c.setLineWidth(1.5); c.arc(330, -10, 470, 130, 90, 90)
    text(365, 70, 'porta', 7, 'S', GREY, 'c')
    text(260, 480, 'Stanza vista dall’alto: le tre schede a triangolo, la stanza in mezzo', 9, 'SB', GREY, 'c')
    F = (110, 380); A = (420, 390); B = (120, 120); R = (420, 150)
    linee = [(F, A), (F, B), (A, B), (F, R), (A, R), (B, R)]
    c.setDash(5, 4)
    for a, b in linee:
        c.setStrokeColor(HexColor('#60a5fa')); c.setLineWidth(1.6); c.line(a[0], a[1], b[0], b[1])
    c.setDash()
    # Freenove
    c.setFillColor(HexColor('#1f2937')); c.roundRect(F[0] - 22, F[1] - 30, 44, 60, 5, stroke=0, fill=1)
    c.setFillColor(HexColor('#93c5fd')); c.rect(F[0] - 14, F[1] - 2, 28, 16, stroke=0, fill=1)
    text(F[0], F[1] - 18, 'S3 CAM', 6, 'SB', white, 'c')
    text(F[0], F[1] + 40, 'Freenove (principale)', 8, 'SB', black, 'c')
    _devkit(*A, 'scheda aggiuntiva «Angolo»')
    _devkit(*B, 'scheda aggiuntiva «Porta»')
    # router
    x, y = R
    c.setStrokeColor(HexColor('#374151')); c.setLineWidth(3)
    c.line(x - 14, y + 12, x - 20, y + 36); c.line(x + 14, y + 12, x + 20, y + 36)
    c.setFillColor(HexColor('#374151')); c.roundRect(x - 30, y - 12, 60, 26, 6, stroke=0, fill=1)
    c.setFillColor(HexColor('#22c55e'))
    for i in range(4):
        c.circle(x - 15 + i * 10, y + 1, 2.5, stroke=0, fill=1)
    text(x, y - 28, 'router Wi-Fi', 8, 'SB', black, 'c')
    # divano / zona
    c.setFillColor(HexColor('#e0e7ff')); c.roundRect(220, 250, 110, 46, 10, stroke=0, fill=1)
    text(275, 270, 'zona «Divano»', 8, 'SB', HexColor('#4338ca'), 'c')
    text(260, 32, '6 linee Wi-Fi: chi attraversa una linea la disturba. Dall’insieme delle linee disturbate si capisce la zona.', 7.5, 'S', GREY, 'c')
    text(260, 18, 'Alimentazione: caricatore USB da muro per ogni scheda aggiuntiva. Nessun filo da collegare.', 7.5, 'S', GREY, 'c')


# ------------------------------------------------------------------ ESP32 DevKit classica
DEVKIT_SX = ['3V3', 'EN', 'VP', 'VN', '34', '35', '32', '33', '25', '26', '27', '14', '12', 'GND', '13', 'D2', 'D3', 'CMD', '5V']
DEVKIT_DX = ['GND', '23', '22', 'TX', 'RX', '21', 'GND', '19', '18', '5', '17', '16', '4', '0', '2', '15', 'D1', 'D0', 'CLK']


def devkit(x, y, colori):
    """ESP32 DevKit a 38 piedini vista dall'alto, antenna in alto. colori: {etichetta: colore}."""
    w, h = 112, 410
    c.setFillColor(HexColor('#111827')); c.roundRect(x, y, w, h, 6, stroke=0, fill=1)
    c.setFillColor(HexColor('#9ca3af')); c.roundRect(x + 22, y + h - 92, w - 44, 80, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#d1d5db')); c.rect(x + 28, y + h - 30, w - 56, 14, stroke=0, fill=1)
    text(x + w / 2, y + h - 58, 'ESP-WROOM-32', 7, 'SB', HexColor('#1f2937'), 'c')
    c.setFillColor(HexColor('#6b7280')); c.roundRect(x + w / 2 - 12, y - 4, 24, 14, 2, stroke=0, fill=1)
    text(x + w / 2, y + 16, 'USB', 6, 'SB', HexColor('#e5e7eb'), 'c')
    pos = {}
    for lato, nomi in ((0, DEVKIT_SX), (1, DEVKIT_DX)):
        px = x + 9 if lato == 0 else x + w - 9
        for i, n in enumerate(nomi):
            py = y + h - 110 - i * (h - 130) / 18
            col = colori.get(n)
            c.setFillColor(HexColor(col) if col else HexColor('#d4a100'))
            c.circle(px, py, 3.6 if col else 2.6, stroke=0, fill=1)
            text(px + (8 if lato == 0 else -8), py - 2.5, n, 6.5 if col else 5.5, 'SB' if col else 'S',
                 HexColor(col) if col else HexColor('#cbd5e1'), 'l' if lato == 0 else 'r')
            pos[(lato, n)] = (px, py)
    text(x + w / 2, y - 16, 'ESP32 DevKit', 9, 'SB', black, 'c')
    return pos


# ------------------------------------------------------------------ orologio e meteo (ESP32 DevKit, due breadboard)
INT_RIGA = {v: k for k, v in ETICHETTA_RIGA.items()}     # lettera stampata -> riga interna di bb()


def F(foro, nome):
    """Foro per nome stampato: 'j9', 'a28', '+30', '-29'."""
    if nome[0] in '+-':
        return foro(int(nome[1:]), nome[0] + 'b')
    return foro(int(nome[1:]), INT_RIGA[nome[0]])


def via(pts, col, w=3.0):
    """Filo morbido che passa per i punti (Catmull-Rom)."""
    c.setStrokeColor(col); c.setLineWidth(w); c.setLineCap(1); c.setLineJoin(1)
    pa = c.beginPath(); pa.moveTo(*pts[0])
    P = [pts[0]] + list(pts) + [pts[-1]]
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        pa.curveTo(p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6,
                   p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, *p2)
    c.drawPath(pa, stroke=1, fill=0)
    c.setFillColor(col)
    for q in (pts[0], pts[-1]):
        c.circle(*q, 3.0, stroke=0, fill=1)


def ponte(p0, p1, col, h):
    """Ponticello ad arco (h > 0 verso l'alto, < 0 verso il basso)."""
    d = 6 if p1[0] > p0[0] else -6
    mx = (p0[0] + p1[0]) / 2
    via([p0, (p0[0] + d, p0[1] + h * 0.75), (mx, p0[1] + h), (p1[0] - d, p1[1] + h * 0.75), p1], col, 2.6)


# Breadboard di destra: display a 4 cifre (piedini 1-6 nella fila d, 7-12 nella fila h, colonne 8-13)
MO_SEG = [  # (foro, GPIO, colore, cosa)  in alto: dal piedino piu' alto; in basso: dal piu' alto
    ('j22', '23', '#65a30d', 'cifra 4, dopo la resistenza'),
    ('j13', '22', '#ea580c', 'segmento b, piedino 7'),
    ('j10', '21', '#2563eb', 'segmento f, piedino 10'),
    ('j9', '19', '#dc2626', 'segmento a, piedino 11'),
    ('a8', '18', '#0891b2', 'segmento e, piedino 1'),
    ('a9', '5', '#16a34a', 'segmento d, piedino 2'),
    ('a10', '17', '#db2777', 'punto, piedino 3'),
    ('a11', '16', '#ca8a04', 'segmento c, piedino 4'),
    ('a12', '4', '#7c3aed', 'segmento g, piedino 5'),
    ('a24', '2', '#0d9488', 'cifra 3, dopo la resistenza'),
    ('a26', '15', '#a16207', 'cifra 2, dopo la resistenza'),
    ('a28', '13', '#4b5563', 'cifra 1, dopo la resistenza'),
]
MO_PONTI = [('i8', 'i28', '#4b5563', 'cifra 1, piedino 12', 44), ('i11', 'i26', '#a16207', 'cifra 2, piedino 9', 30),
            ('i12', 'i24', '#0d9488', 'cifra 3, piedino 8', 16), ('c13', 'c22', '#65a30d', 'cifra 4, piedino 6', -16)]
MO_RES = [22, 24, 26, 28]

# LCD fuori dalla breadboard (cavetti con la femmina sui suoi piedini); breadboard di sinistra: potenziometro e resistenza
MO_LCD = ['VSS', 'VDD', 'V0', 'RS', 'RW', 'E', 'D0', 'D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7', 'A', 'K']
MO_LCD_FILI = [('RS', '32', '#16a34a'), ('E', '33', '#ca8a04'), ('D4', '25', '#2563eb'),
               ('D5', '26', '#0891b2'), ('D6', '27', '#7c3aed'), ('D7', '14', '#db2777')]
MO_LCD_BB = [('VSS', '-2'), ('VDD', '+3'), ('V0', 'b8'), ('RW', '-5'), ('A', 'b14'), ('K', '-16')]
MO_LCD_PONTI = [('a6', '-6', 'potenziometro, piedino sinistro'), ('a10', '+10', 'potenziometro, piedino destro')]
ROSSO, NERO = HexColor('#dc2626'), HexColor('#111827')


def _display_bb(foro, P=8):
    """5641AS a dimensione vera (50 x 19 mm): copre le colonne 1-20 tra le file d e h."""
    top, bot = F(foro, 'h%d' % P), F(foro, 'd%d' % P)
    cx = top[0] + 2.5 * SP; cy = (top[1] + bot[1]) / 2
    w, h = 19.8 * SP, 7.5 * SP
    c.saveState(); c.setFillAlpha(0.92)
    c.setFillColor(HexColor('#18181b')); c.roundRect(cx - w / 2, cy - h / 2, w, h, 3, stroke=0, fill=1)
    c.restoreState()
    for k in range(4):
        dx = cx - w / 2 + 34 + k * 74
        c.setStrokeColor(HexColor('#3f3f46')); c.setLineWidth(6)
        c.rect(dx, cy - 28, 30, 58, stroke=1, fill=0); c.line(dx, cy + 1, dx + 30, cy + 1)
        c.setFillColor(HexColor('#3f3f46')); c.circle(dx + 42, cy - 32, 3, stroke=0, fill=1)
    text(cx + w / 2 - 6, cy + h / 2 - 11, '5641AS', 7, 'SB', HexColor('#a1a1aa'), 'r')
    text(cx - w / 2 + 6, cy - h / 2 + 5, 'punti in basso', 6.5, 'S', HexColor('#a1a1aa'))
    for n in range(1, 13):
        q = F(foro, ('d%d' % (P + n - 1)) if n <= 6 else ('h%d' % (P + 12 - n)))
        c.setFillColor(HexColor('#d4a100')); c.circle(*q, 3.4, stroke=0, fill=1)
        text(q[0], q[1] + (8 if n <= 6 else -13), str(n), 7, 'SB', white, 'c')


@disegno
def d_meteo_orologio_dx():
    """Breadboard di destra: display a 4 cifre. ESP32 a sinistra: si usano i piedini del lato destro."""
    usati = {g: col for _, g, col, _ in MO_SEG}
    pos = devkit(10, 115, usati)
    foro = bb(200, 210, 30, sotto=False)
    text(462, 446, 'Breadboard di destra', 9, 'SB', black, 'c')
    _display_bb(foro)
    for col in MO_RES:
        resistenza(F(foro, 'f%d' % col), F(foro, 'e%d' % col), B220)
    for a, b, col, _, h in MO_PONTI:
        ponte(F(foro, a), F(foro, b), HexColor(col), h)
    alti = [m for m in MO_SEG if m[0][0] == 'j']
    bassi = [m for m in MO_SEG if m[0][0] == 'a']
    n = len(alti)
    for i, (h, g, col, _) in enumerate(alti):
        p, q = pos[(1, g)], F(foro, h)
        yt = 478 + 16 * (n - i)
        via([p, (p[0] + 24 + 8 * (n - i), p[1] + 6), (p[0] + 44 + 10 * (n - i), yt - 20), (q[0] - 30, yt), (q[0], yt - 30), q], HexColor(col))
    for i, (h, g, col, _) in enumerate(bassi):
        q = F(foro, h)
        if g == '13':   # e' sul lato sinistro: il filo passa sotto la scheda
            p = pos[(0, g)]
            via([p, (p[0] - 20, p[1] - 12), (p[0] - 22, 104), (40, 82), (150, 70), (q[0] - 40, 84), (q[0], 150), q], HexColor(col))
            continue
        p = pos[(1, g)]
        yb = 196 - 14 * i
        via([p, (p[0] + 22 + 6 * i, p[1] - 4), (p[0] + 40 + 9 * i, yb + 12), (q[0] - 16, yb), q], HexColor(col))
    text(462, 40, 'Resistenze da 220 Ω a cavallo del solco nelle colonne 22, 24, 26 e 28; i ponticelli portano le cifre alle resistenze.', 7.5, 'S', GREY, 'c')


d_meteo_orologio_dx.size = (740, 590)


@disegno
def d_meteo_orologio_sx():
    """Lato sinistro: LCD (fuori dalla breadboard) e breadboard con potenziometro. ESP32 a destra."""
    usati = {g: col for _, g, col in MO_LCD_FILI}
    usati.update({'5V': '#dc2626', 'GND': '#94a3b8'})
    pos = devkit(612, 40, usati)
    foro = bb(40, 330, 20)
    text(222, 568, 'Breadboard di sinistra', 9, 'SB', black, 'c')
    pts = potenziometro_bb(foro, 6)
    text(pts[2][0] + 34, pts[2][1] + 20, 'potenziometro (contrasto)', 7, 'SB', GREY, 'l')
    resistenza(F(foro, 'a14'), F(foro, '+14'), B220)
    for a, b, _ in MO_LCD_PONTI:
        via([F(foro, a), F(foro, b)], ROSSO if b[0] == '+' else NERO, 2.6)
    # LCD 1602 visto davanti: i piedini sono sul bordo in alto
    lx, ly, lw, lh = 40, 40, 504, 190
    c.setFillColor(HexColor('#15803d')); c.roundRect(lx, ly, lw, lh, 6, stroke=0, fill=1)
    c.setFillColor(HexColor('#1e293b')); c.roundRect(lx + 50, ly + 34, lw - 100, 92, 4, stroke=0, fill=1)
    c.setFillColor(HexColor('#3b82f6')); c.roundRect(lx + 60, ly + 44, lw - 120, 72, 3, stroke=0, fill=1)
    text(lx + 74, ly + 86, 'Sab 19 Dicembre', 18, 'M', white)
    text(lx + 74, ly + 56, '12°C Coperto', 18, 'M', white)
    text(lx + lw / 2, ly + 14, 'Display LCD 1602 (fuori dalla breadboard: cavetti con la femmina sui suoi piedini)', 8, 'SB', white, 'c')
    P = {}
    for i, nome in enumerate(MO_LCD):
        q = (lx + 48 + i * SP, ly + lh - 12)
        P[nome] = q
        c.setFillColor(HexColor('#d4a100')); c.circle(*q, 3.4, stroke=0, fill=1)
        text(q[0], ly + lh - 26, str(i + 1), 5.8, 'SB', white, 'c')
        c.saveState(); c.translate(q[0] + 2.5, ly + lh - 32); c.rotate(-90)
        text(0, 0, nome, 6.2, 'SB', HexColor('#d1fae5'))
        c.restoreState()
    for nome, h in MO_LCD_BB:
        p, q = P[nome], F(foro, h)
        col = ROSSO if h[0] == '+' or nome == 'A' else (NERO if h[0] == '-' else HexColor('#6b7280'))
        via([p, (p[0], p[1] + 24), (q[0], q[1] - 30), q], col)
    n = len(MO_LCD_FILI)
    for i, (nome, g, col) in enumerate(MO_LCD_FILI):
        p, q = P[nome], pos[(0, g)]
        via([p, (p[0], p[1] + 14 + 8 * (n - i)), (p[0] + 30, q[1]), (q[0] - 40, q[1]), q], HexColor(col))
    p5, pg = pos[(0, '5V')], pos[(0, 'GND')]
    pp, pm = F(foro, '+20'), F(foro, '-19')
    via([p5, (p5[0] - 26, p5[1] + 4), (pp[0] + 60, pp[1] - 30), (pp[0] + 10, pp[1] - 16), pp], ROSSO)
    via([pg, (pg[0] - 26, pg[1] + 4), (pm[0] + 70, pm[1] - 40), (pm[0] + 6, pm[1] - 22), pm], NERO)
    text(290, 590, 'Fili rossi alla fila +, neri alla fila –. Resistenza da 220 Ω da a14 alla fila + (luce dello schermo).', 7.5, 'S', GREY, 'c')


d_meteo_orologio_sx.size = (740, 610)


@disegno
def d_meteo_orologio():
    """Immagine della PWA: le due breadboard una sopra l'altra."""
    c.saveState(); c.translate(0, 600); d_meteo_orologio_dx(); c.restoreState()
    d_meteo_orologio_sx()


d_meteo_orologio.size = (740, 1190)

PAGINE = {'meteo_orologio': [('Breadboard di destra: il display a 4 cifre', 'meteo_orologio_dx'),
                             ('Lato sinistro: LCD e potenziometro', 'meteo_orologio_sx')],
          'cibo_gatti': [('Costruzione: il dosatore a ruota', 'cibo_gatti_meccanica'),
                         ('Collegamenti foro per foro', 'cibo_gatti_fili')]}
PAGINE_NOTA = {'cibo_gatti': 'Nelle 2 pagine seguenti, a tutta pagina: come costruire il dosatore e i collegamenti. Nel «Passo passo» trovi la costruzione e gli stessi fili foro per foro.'}


def montaggio(pid):
    """Passi foro per foro, dagli stessi dati del disegno."""
    if pid == 'radar':
        return [
            ('Servo', 'Spinotto del servo sui piedini 42 della breakout: arancione su S, rosso su V, marrone su G.'),
            ('Morsetti verdi', 'I fili che vanno alla breakout finiscono nei morsetti a vite verdi: allenta la vite, infila la punta maschio del cavetto, stringi e tira piano per controllare che tenga.'),
            ('Sensore (cavetti maschio-femmina)', 'Femmina sui piedini dell’HC-SR04. Vcc → fila + della breadboard (colonna 12) · Gnd → fila – (colonna 12) · Trig → morsetto 41. Lascia i cavetti un po’ morbidi: il sensore gira col servo.'),
            ('Resistenza da 1 kΩ', 'Marrone-nero-nero-marrone: una gamba nel foro c11, l’altra nel foro c7.'),
            ('Resistenza da 2 kΩ', 'Rosso-nero-nero-marrone: una gamba nel foro a7, l’altra nella fila – (colonna 7).'),
            ('Echo e GPIO40', 'HC-SR04 Echo (maschio-femmina) → foro e11 (colonna della 1 kΩ). Dal foro e7 (colonna dove si toccano le due resistenze) un maschio-maschio al morsetto 40.'),
            ('Massa e 5 V della breadboard', 'Maschio-maschio nero dalla fila – (colonna 2) al morsetto GND; maschio-maschio rosso dalla fila + (colonna 1) al morsetto 5V (in basso a sinistra). Il 5V c’è solo con l’alimentatore nel jack.'),
        ]
    if pid == 'distance':
        return [
            ('Sensore: alimentazione e Trig', 'HC-SR04 Vcc → V del 41 · Trig → S del 41 · Gnd → G del 40.'),
            ('Resistenza da 1 kΩ', 'Marrone-nero-nero-marrone: una gamba nel foro c14, l’altra nel foro c11.'),
            ('Resistenza da 2 kΩ', 'Rosso-nero-nero-marrone: una gamba nel foro b11, l’altra nella fila – (colonna 11).'),
            ('Echo e GPIO40', 'HC-SR04 Echo → foro e14 (colonna della 1 kΩ). Dal foro d11 (colonna dove si toccano le due resistenze) un filo al piedino S del 40.'),
            ('Massa della breadboard', 'Dalla G del 20 un filo nero alla fila – della breadboard: così la 2 kΩ arriva a GND.'),
            ('Buzzer', 'Buzzer passivo con le gambe nei fori c4 (+) e c6. Dal foro a4 un filo al piedino S del 14; dal foro a6 un filo nero alla fila –.'),
        ]
    if pid == 'autocar':
        return [
            ('Parti dalla macchinina', 'Motori, L298N e servo come nella «Macchinina telecomandata». Fissa una breadboard piccola sul telaio con il biadesivo.'),
            ('Sensore: alimentazione e Trig', 'HC-SR04 Vcc → 5V del L298N · Trig → S del 41 · Gnd → G del 41.'),
            ('Resistenza da 1 kΩ', 'Marrone-nero-nero-marrone: una gamba nel foro c6, l’altra nel foro c3.'),
            ('Resistenza da 2 kΩ', 'Rosso-nero-nero-marrone: una gamba nel foro a3, l’altra nella fila – (colonna 3).'),
            ('Echo e GPIO40', 'HC-SR04 Echo → foro e6 (colonna della 1 kΩ). Dal foro d3 (colonna dove si toccano le due resistenze) un filo al piedino S del 40.'),
            ('Massa della breadboard', 'Dalla G del 40 un filo nero alla fila – della breadboard: così la 2 kΩ arriva a GND.'),
        ]
    if pid in ('fughe', 'cucina'):
        return [
            ('MQ-2: alimentazione', 'MQ-2 VCC → V del 3 · GND → G del 3. Il piedino DO resta libero.'),
            ('Resistenza da 1 kΩ', 'Marrone-nero-nero-marrone: una gamba nel foro c6, l’altra nel foro c3.'),
            ('Resistenza da 2 kΩ', 'Rosso-nero-nero-marrone: una gamba nel foro a3, l’altra nella fila – (colonna 3).'),
            ('AO e GPIO3', 'MQ-2 AO → foro e6 (colonna della 1 kΩ). Dal foro d3 (colonna dove si toccano le due resistenze) un filo al piedino S del 3.'),
            ('Massa della breadboard', 'Dalla G del 46 un filo nero alla fila – della breadboard: così la 2 kΩ arriva a GND.'),
        ]
    if pid == 'luci':
        return [
            ('Resistenza da 220 Ω', 'Rosso-rosso-nero-nero-marrone: una gamba nel foro c2, l’altra nel foro c6.'),
            ('Dal GPIO21', 'Dal piedino S del 21 un filo verde al foro a2 (stessa colonna della resistenza).'),
            ('Alla striscia', 'Dal foro e6 un filo verde al DIN della striscia (la freccia sulla striscia punta lontano da questo capo).'),
            ('Alimentazione', 'Striscia 5V → + dell’alimentatore 5 V, striscia GND → – dell’alimentatore e anche al GND della breakout. Condensatore 1000 µF tra 5V e GND della striscia, con la striscia bianca (–) sul GND.'),
        ]
    if pid == 'cibo_gatti':
        return [
            ('Prepara', 'Una breadboard accanto alla ESP32 DevKit, che resta fuori dalla breadboard. La scheda ULN2003 e l’HC-SR04 restano fuori: cavetti con la femmina sui loro piedini. Lavora con il cavo USB staccato.'),
            ('Il partitore per l’Echo', 'Resistenza da 1 kΩ (marrone-nero-nero-marrone) da h4 a h8. Resistenza da 2 kΩ (rosso-nero-nero-marrone) da j8 alla fila – (colonna 8).'),
            ('Alimentazione della breadboard', '5V della scheda (in basso a sinistra) → fila + colonna 19 · GND della scheda (lato sinistro) → fila – colonna 20.'),
            ('Motore', 'Infila il connettore bianco del 28BYJ-48 nella presa della ULN2003 (entra in un verso solo). ULN2003 + → fila + colonna 3 · ULN2003 – → fila – colonna 6.'),
            ('Comandi del motore', 'Cavetti femmina-femmina: ' + ' · '.join('%s → GPIO%s' % (n, g) for n, g, _ in CG_ULN) + '. Sono tutti sul lato sinistro della scheda.'),
            ('Sensore di livello', 'HC-SR04 Vcc → fila + colonna 16 · Gnd → fila – colonna 17 · Trig → GPIO32 (femmina-femmina) · Echo → foro i4.'),
            ('Il filo del partitore', 'Da g8 (tra le due resistenze) → GPIO33. Così l’Echo arriva alla scheda a 3,3 V invece di 5 V.'),
        ]
    if pid != 'meteo_orologio':
        return None
    seg = lambda filt: ' · '.join('%s → GPIO%s (%s)' % (h, g, cosa) for h, g, _, cosa in MO_SEG if filt(h, g))
    return [
        ('Prepara', 'Due breadboard: una a sinistra e una a destra della ESP32 DevKit, che resta fuori dalle breadboard. I fili verso la scheda hanno la femmina sul piedino della scheda. Lavora con il cavo USB staccato.'),
        ('Destra: il display a 4 cifre', 'A cavallo del solco, con i punti in basso: piedini 1–6 nella fila d, colonne 8–13 (il piedino 1 in d8); piedini 7–12 nella fila h (il 12 in h8, il 7 in h13).'),
        ('Destra: 4 resistenze da 220 Ω', 'Ognuna a cavallo del solco, da f a e, nelle colonne 22, 24, 26 e 28.'),
        ('Destra: 4 ponticelli', ' · '.join('%s → %s (%s)' % (a, b, cosa) for a, b, _, cosa, _ in MO_PONTI)),
        ('Destra: fili in alto (fila j)', seg(lambda h, g: h[0] == 'j')),
        ('Destra: fili in basso (fila a)', seg(lambda h, g: h[0] == 'a' and g != '13')),
        ('Destra: l’ultimo filo', 'a28 → GPIO13 (cifra 1). Il GPIO13 è sul lato SINISTRO della scheda, in basso: il filo passa sotto la scheda, dal lato del connettore USB.'),
        ('Sinistra: potenziometro e resistenza', 'Potenziometro con i piedini in c6, c8 e c10. Resistenza da 220 Ω da a14 alla fila + (colonna 14).'),
        ('Sinistra: ponticelli', ' · '.join('%s → fila %s colonna %s (%s)' % (a, '+' if b[0] == '+' else '–', b[1:], nome) for a, b, nome in MO_LCD_PONTI)),
        ('LCD: alimentazione e contrasto', 'L’LCD resta fuori dalla breadboard: cavetti maschio-femmina, con la femmina sui suoi piedini. ' + ' · '.join(
            '%s → %s' % (nome, ('fila %s colonna %s' % ('+' if h[0] == '+' else '–', h[1:])) if h[0] in '+-' else h) for nome, h in MO_LCD_BB) + '.'),
        ('LCD: fili verso la scheda', 'Cavetti femmina-femmina: ' + ' · '.join('%s → GPIO%s' % (nome, g) for nome, g, _ in MO_LCD_FILI) + '. Sono tutti sul lato sinistro della scheda. D0–D3 restano liberi.'),
        ('Alimentazione della breadboard di sinistra', '5V della scheda (in basso a sinistra) → fila + colonna 20 · GND della scheda (lato sinistro) → fila – colonna 19.'),
    ]





# ------------------------------------------------------------------ distributore di crocchette (ESP32 DevKit)
CG_ULN = [('IN1', '25', '#2563eb'), ('IN2', '26', '#16a34a'), ('IN3', '27', '#7c3aed'), ('IN4', '14', '#0891b2')]


@disegno
def d_cibo_gatti_fili():
    """Collegamenti: DevKit a destra, breadboard con il partitore, ULN2003 + motore e HC-SR04 fuori."""
    usati = {g: col for _, g, col in CG_ULN}
    usati.update({'32': '#ca8a04', '33': '#ea580c', '5V': '#dc2626', 'GND': '#94a3b8'})
    pos = devkit(612, 40, usati)
    fb = bb(40, 60, 20, sopra=True, sotto=False)
    foro = lambda n: fb(int(n[1:]), n[0] + 's') if n[0] in '+-' else F(fb, n)   # file + e – in alto
    text(222, 40, 'Breadboard: il partitore per l’Echo e le file + e – che danno 5 V a motore e sensore', 8, 'SB', GREY, 'c')
    resistenza(foro('h4'), foro('h8'), B1K)
    text(foro('h6')[0], foro('h6')[1] - 16, '1 kΩ', 7, 'SB', GREY, 'c')
    resistenza(foro('j8'), foro('-8'), B2K)
    text(foro('j8')[0] + 22, foro('j8')[1] + 14, '2 kΩ', 7, 'SB', GREY, 'l')
    # ULN2003 e motore
    m = modulo(50, 400, 150, 90, 'ULN2003', ['IN1', 'IN2', 'IN3', 'IN4', '+', '–'], '#15803d', step=16)
    for i in range(4):
        c.setFillColor(HexColor('#ef4444')); c.circle(78 + i * 12, 470, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#f5f5f4')); c.rect(150, 455, 40, 18, stroke=0, fill=1)
    c.setStrokeColor(HexColor('#9ca3af')); c.setLineWidth(5); c.line(170, 473, 170, 520); c.line(170, 520, 240, 548)
    c.setFillColor(HexColor('#c0c4cc')); c.circle(285, 548, 34, stroke=0, fill=1)
    c.setFillColor(HexColor('#a8adb5')); c.rect(240, 541, 16, 14, stroke=0, fill=1)
    c.setFillColor(HexColor('#6b7280')); c.circle(285, 556, 6, stroke=0, fill=1)
    text(285, 528, '28BYJ-48', 7, 'SB', HexColor('#374151'), 'c')
    text(345, 552, 'motore: va nel dosatore', 7, 'S', GREY, 'l')
    for nome, g, col in CG_ULN:
        k = int(nome[-1]) - 1
        p0, q = m[nome], pos[(0, g)]
        yy = 382 - k * 9
        via([p0, (p0[0], yy + 3), (p0[0] + 30, yy), (540, yy), (585, q[1] + 6), q], HexColor(col))
    via([m['+'], (m['+'][0], 352), foro('+3')], ROSSO)
    via([m['–'], (m['–'][0], 346), (foro('-6')[0] + 12, 318), foro('-6')], NERO)
    # HC-SR04 (va sul coperchio del serbatoio)
    hp = hcsr04(420, 470)
    text(495, 540, 'sul coperchio del serbatoio, rivolto in giù', 6.5, 'S', GREY, 'c')
    via([hp['Trig'], (hp['Trig'][0], 420), (560, 300), (600, pos[(0, '32')][1] + 4), pos[(0, '32')]], HexColor('#ca8a04'))
    via([hp['Echo'], (hp['Echo'][0], 425), (330, 405), (foro('i4')[0], 345), foro('i4')], HexColor('#db2777'))
    via([hp['Vcc'], (hp['Vcc'][0], 420), (345, 372), foro('+16')], ROSSO)
    via([hp['Gnd'], (hp['Gnd'][0], 414), (370, 360), foro('-17')], NERO)
    # partitore -> GPIO33
    q = pos[(0, '33')]
    via([foro('g8'), (foro('g8')[0] + 20, 200), (420, 200), (590, q[1] - 4), q], HexColor('#ea580c'))
    # alimentazione della breadboard
    p5, pg = pos[(0, '5V')], pos[(0, 'GND')]
    via([p5, (575, 72), (440, 120), (395, 300), foro('+19')], ROSSO)
    via([pg, (570, 150), (450, 230), (392, 312), foro('-20')], NERO)
    text(370, 20, 'Fili rossi alla fila +, neri alla fila –. Echo in i4 → resistenza 1 kΩ (h4–h8) → 2 kΩ (j8 → fila –); da g8 il filo per il GPIO33.', 7.2, 'S', GREY, 'c')


d_cibo_gatti_fili.size = (740, 610)


def _freccia(x0, y0, x1, y1, col, w=1.4):
    c.setStrokeColor(col); c.setLineWidth(w); c.line(x0, y0, x1, y1)
    a = math.atan2(y1 - y0, x1 - x0)
    c.setFillColor(col)
    pa = c.beginPath(); pa.moveTo(x1, y1)
    pa.lineTo(x1 - 8 * math.cos(a - 0.4), y1 - 8 * math.sin(a - 0.4))
    pa.lineTo(x1 - 8 * math.cos(a + 0.4), y1 - 8 * math.sin(a + 0.4)); pa.close()
    c.drawPath(pa, stroke=0, fill=1)


def _nota(x, y, tx, ty, s, anchor='l'):
    c.setStrokeColor(HexColor('#94a3b8')); c.setLineWidth(0.8); c.line(x, y, tx, ty)
    c.setFillColor(HexColor('#94a3b8')); c.circle(x, y, 2, stroke=0, fill=1)
    for i, riga in enumerate(s.split('\n')):
        text(tx + (3 if anchor == 'l' else -3), ty - 3 - i * 9, riga, 7, 'S', HexColor('#334155'), anchor)


def _crocchette(x0, y0, x1, y1, n, seme=1):
    r = seme * 9973
    for i in range(n):
        r = (r * 1103515245 + 12345) & 0x7fffffff
        x = x0 + (r % 1000) / 1000 * (x1 - x0)
        r = (r * 1103515245 + 12345) & 0x7fffffff
        y = y0 + (r % 1000) / 1000 * (y1 - y0)
        c.setFillColor(HexColor('#a16207' if i % 3 else '#854d0e')); c.circle(x, y, 3.2, stroke=0, fill=1)


@disegno
def d_cibo_gatti_meccanica():
    """Costruzione: sezione del dosatore (a sinistra) e ruota smontata con il motore (a destra)."""
    LEGNO, PLAST, TRASP = HexColor('#b45309'), HexColor('#64748b'), HexColor('#e0f2fe')
    text(200, 590, 'Di fianco, tagliato a metà', 10, 'SB', black, 'c')
    # cassetta di supporto
    c.setFillColor(HexColor('#fde68a')); c.setStrokeColor(LEGNO); c.setLineWidth(2)
    c.rect(60, 40, 250, 190, stroke=1, fill=1)
    c.setFillColor(white); c.rect(80, 40, 210, 150, stroke=0, fill=1)
    text(90, 50, 'cassetta o scatola robusta (supporto)', 7, 'SB', LEGNO, 'l')
    # scivolo e ciotola
    c.setFillColor(HexColor('#cbd5e1'))
    pa = c.beginPath(); pa.moveTo(178, 230); pa.lineTo(200, 230); pa.lineTo(372, 92); pa.lineTo(354, 84); pa.close()
    c.drawPath(pa, stroke=0, fill=1)
    c.setFillColor(HexColor('#94a3b8'))
    pa = c.beginPath(); pa.moveTo(330, 40); pa.lineTo(440, 40); pa.lineTo(450, 82); pa.lineTo(320, 82); pa.close()
    c.drawPath(pa, stroke=0, fill=1)
    _crocchette(335, 70, 435, 82, 26, 3)
    _crocchette(262, 150, 292, 172, 4, 5)
    text(385, 28, 'ciotola (anche quella del distributore che hai già)', 7, 'S', GREY, 'c')
    # dosatore: barattolo coricato visto dal fondo, ruota a 6 pale
    cx, cy, R = 189, 300, 64
    c.setFillColor(HexColor('#f1f5f9')); c.setStrokeColor(PLAST); c.setLineWidth(3)
    c.circle(cx, cy, R, stroke=0, fill=1)
    # parete con i due fori (in alto e in basso, larghi 40 gradi)
    pa = c.beginPath()
    pa.arc(cx - R, cy - R, cx + R, cy + R, 110, 140)
    c.drawPath(pa, stroke=1, fill=0)
    pa = c.beginPath()
    pa.arc(cx - R, cy - R, cx + R, cy + R, -70, 140)
    c.drawPath(pa, stroke=1, fill=0)
    ang0 = 15
    for k in range(6):
        a = math.radians(ang0 + k * 60)
        x1, y1 = cx + (R - 8) * math.cos(a), cy + (R - 8) * math.sin(a)
        c.setStrokeColor(HexColor('#334155')); c.setLineWidth(3); c.line(cx, cy, x1, y1)
        c.setStrokeColor(HexColor('#f472b6')); c.setLineWidth(4.5)
        c.line(x1, y1, cx + (R - 2) * math.cos(a), cy + (R - 2) * math.sin(a))
    c.setFillColor(LEGNO); c.circle(cx, cy, 6, stroke=0, fill=1)
    for k in range(6):
        a = math.radians(ang0 + 30 + k * 60)
        if k in (0, 1, 5):
            _crocchette(cx + 22 * math.cos(a) - 9, cy + 22 * math.sin(a) - 9, cx + 34 * math.cos(a) + 9, cy + 34 * math.sin(a) + 9, 6, k + 7)
    pa = c.beginPath(); pa.arc(cx - 40, cy - 40, cx + 40, cy + 40, 200, -60)
    c.setStrokeColor(HexColor('#2563eb')); c.setLineWidth(1.6); c.drawPath(pa, stroke=1, fill=0)
    _freccia(cx + 40 * math.cos(math.radians(140)), cy + 40 * math.sin(math.radians(140)),
             cx + 40 * math.cos(math.radians(140)) + 4, cy + 40 * math.sin(math.radians(140)) + 6, HexColor('#2563eb'))
    # serbatoio: bottiglia da 5 L capovolta, collo tagliato largo dentro il foro in alto
    c.setFillColor(TRASP); c.setStrokeColor(PLAST); c.setLineWidth(2)
    pa = c.beginPath()
    pa.moveTo(cx - 16, cy + R - 2); pa.lineTo(cx - 16, cy + R + 22); pa.lineTo(cx - 70, cy + R + 80)
    pa.lineTo(cx - 70, 560); pa.lineTo(cx + 70, 560); pa.lineTo(cx + 70, cy + R + 80)
    pa.lineTo(cx + 16, cy + R + 22); pa.lineTo(cx + 16, cy + R - 2)
    c.drawPath(pa, stroke=1, fill=1)
    _crocchette(cx - 62, cy + R + 84, cx + 62, 470, 120, 11)
    _crocchette(cx - 12, cy + R + 4, cx + 12, cy + R + 60, 10, 13)
    c.setFillColor(HexColor('#cbd5e1')); c.rect(cx - 76, 560, 152, 10, stroke=0, fill=1)
    c.setFillColor(HexColor('#1f4fa8')); c.rect(cx - 26, 548, 52, 12, stroke=0, fill=1)
    c.setDash(3, 3); c.setStrokeColor(HexColor('#1f4fa8')); c.setLineWidth(1)
    c.line(cx - 14, 548, cx - 30, 480); c.line(cx + 14, 548, cx + 30, 480); c.setDash()
    _nota(cx + 62, 520, 300, 540, 'bottiglia da 5 L capovolta\n(serbatoio, fondo tagliato:\nsi riempie da sopra)')
    _nota(cx + 20, 554, 300, 572, 'HC-SR04 incollato sotto il coperchio')
    _nota(cx + 16, cy + R + 14, 300, 410, 'collo tagliato largo (5–6 cm)\nincollato nel foro in alto')
    _nota(cx + 50, cy + 40, 300, 352, 'barattolo coricato (Ø 9–12 cm)')
    _nota(cx + (R - 4) * math.cos(math.radians(15)), cy + (R - 4) * math.sin(math.radians(15)), 300, 318, 'punte delle pale in gomma\ncrepla: sfiorano la parete')
    _nota(cx, cy - 4, 300, 284, 'asse: tondino di legno Ø 8–10 mm')
    _nota(cx + 18, cy - R + 2, 300, 250, 'foro in basso: 4 cm nel verso di\nrotazione, 6 cm lungo il barattolo')
    _nota(290, 148, 330, 180, 'scivolo: mezza bottiglia o tubo')
    text(cx - 30, cy + 30, 'gira', 7, 'SB', HexColor('#2563eb'), 'r')
    # destra: la ruota smontata con il motore
    X0 = 440
    text(590, 590, 'La ruota vista di lato, con il motore', 10, 'SB', black, 'c')
    yc = 430
    # coperchio del barattolo con il motore fuori
    c.setFillColor(HexColor('#cbd5e1')); c.rect(X0 + 40, yc - 70, 10, 140, stroke=0, fill=1)
    c.setFillColor(HexColor('#c0c4cc')); c.roundRect(X0 - 8, yc - 30, 48, 60, 6, stroke=0, fill=1)
    c.setFillColor(HexColor('#9ca3af')); c.rect(X0 + 34, yc - 46, 6, 92, stroke=0, fill=1)
    for dy in (-38, 38):
        c.setFillColor(HexColor('#475569')); c.circle(X0 + 45, yc + dy, 3.4, stroke=0, fill=1)
    text(X0 + 16, yc - 2, '28BYJ', 6.5, 'SB', HexColor('#374151'), 'c')
    c.setStrokeColor(HexColor('#94a3b8')); c.setLineWidth(4); c.line(X0 + 50, yc, X0 + 66, yc)
    # asse e pale
    c.setStrokeColor(LEGNO); c.setLineWidth(9); c.line(X0 + 62, yc, X0 + 252, yc)
    c.setFillColor(HexColor('#e2e8f0')); c.setStrokeColor(HexColor('#334155')); c.setLineWidth(1.5)
    c.rect(X0 + 76, yc - 56, 160, 112, stroke=1, fill=1)
    c.setStrokeColor(HexColor('#334155')); c.setLineWidth(1)
    for dy in (-28, 0, 28):
        c.line(X0 + 76, yc + dy, X0 + 236, yc + dy)
    c.setFillColor(HexColor('#f472b6')); c.rect(X0 + 76, yc + 56, 160, 6, stroke=0, fill=1); c.rect(X0 + 76, yc - 62, 160, 6, stroke=0, fill=1)
    c.setStrokeColor(LEGNO); c.setLineWidth(9); c.line(X0 + 236, yc, X0 + 252, yc)
    c.setFillColor(HexColor('#dc2626')); c.roundRect(X0 + 252, yc - 14, 12, 28, 2, stroke=0, fill=1)
    c.setFillColor(HexColor('#cbd5e1')); c.rect(X0 + 264, yc - 70, 8, 140, stroke=0, fill=1)
    c.setDash(4, 3); c.setStrokeColor(PLAST); c.setLineWidth(1.2)
    c.rect(X0 + 50, yc - 70, 214, 140, stroke=1, fill=0); c.setDash()
    _nota(X0 + 16, yc - 30, X0 - 10, yc - 100, 'motore fuori dal coperchio,\n2 viti M4 nelle «orecchie»', 'l')
    _nota(X0 + 58, yc + 2, X0 + 30, yc + 110, 'albero del motore infilato in un foro\nda 5 mm nel tondino + colla a caldo', 'l')
    _nota(X0 + 150, yc + 62, X0 + 150, yc + 130, '6 pale di plastica rigida, larghe quanto\nil barattolo meno 3–4 mm, punte in gomma crepla', 'l')
    _nota(X0 + 258, yc + 10, X0 + 200, yc - 120, 'tappo di bottiglia incollato\nsul fondo: fa da cuscinetto', 'l')
    # consigli in fondo
    righe = ['Come funziona: la ruota gira solo all’ora del pasto. Ogni sesto di giro', 'uno scomparto pieno passa dal foro in alto a quello in basso.',
             'I due fori sono opposti e larghi al massimo 4 cm (meno di', 'uno scomparto): da fermo il cibo non scende mai.',
             'Il coperchio con il motore e la ruota si sfila tutto insieme:', 'il barattolo si pulisce e si asciuga facilmente.',
             'Gatti curiosi: fissa la cassetta al muro o metti un peso', 'dentro; fili ed elettronica in una scatolina chiusa.']
    c.setFillColor(HexColor('#f8fafc')); c.setStrokeColor(HexColor('#cbd5e1')); c.setLineWidth(1)
    c.roundRect(X0 + 12, 40, 284, 160, 8, stroke=1, fill=1)
    for i, r in enumerate(righe):
        text(X0 + 22, 182 - i * 18, r, 7.1, 'SB' if i % 2 == 0 else 'S', HexColor('#1e293b'))


d_cibo_gatti_meccanica.size = (740, 610)


@disegno
def d_cibo_gatti():
    """Immagine della PWA: costruzione sopra, collegamenti sotto."""
    c.saveState(); c.translate(0, 600); d_cibo_gatti_meccanica(); c.restoreState()
    d_cibo_gatti_fili()


d_cibo_gatti.size = (740, 1210)


def alimentatore5v(x, y):
    c.setFillColor(HexColor('#1f2937')); c.roundRect(x, y, 70, 34, 5, stroke=0, fill=1)
    text(x + 35, y + 20, '5 V  3 A', 8, 'SB', white, 'c')
    text(x + 35, y + 8, 'alimentatore', 5.5, 'S', HexColor('#cbd5e1'), 'c')
    c.setFillColor(HexColor('#2563eb')); c.rect(x + 74, y + 4, 22, 26, stroke=0, fill=1)
    text(x + 85, y + 22, '+', 7, 'SB', white, 'c'); text(x + 85, y + 8, '−', 7, 'SB', white, 'c')
    return {'+': (x + 96, y + 22), '-': (x + 96, y + 10)}


@disegno
def d_luci():
    P = breakout(BX, BY, usati=('21',))
    # striscia LED
    sx, sy = 300, 420
    c.setFillColor(HexColor('#f8fafc')); c.setStrokeColor(HexColor('#cbd5e1')); c.setLineWidth(1)
    c.rect(sx, sy, 205, 22, stroke=1, fill=1)
    cols = ['#f59e0b', '#fbbf24', '#f97316', '#fb923c']
    for i in range(8):
        c.setFillColor(HexColor('#fde68a')); c.rect(sx + 34 + i * 21, sy + 5, 12, 12, stroke=0, fill=1)
        c.setFillColor(HexColor(cols[i % 4])); c.circle(sx + 40 + i * 21, sy + 11, 3.5, stroke=0, fill=1)
    for i, n in enumerate(['5V', 'DIN', 'GND']):
        c.setFillColor(HexColor('#d4a100')); c.rect(sx + 4, sy + 16 - i * 7, 8, 5, stroke=0, fill=1)
        text(sx + 22, sy + 16 - i * 7, n, 4.8, 'SB', GREY, 'c')
    text(sx + 140, sy + 30, 'striscia WS2812B  →', 7, 'SB', GREY, 'c')
    pin = {'5V': (sx + 4, sy + 18.5), 'DIN': (sx + 4, sy + 11.5), 'GND': (sx + 4, sy + 4.5)}
    al = alimentatore5v(330, 300)
    filo(al['+'], pin['5V'], RED, 'r', 'l', 40, 60)
    filo(al['-'], pin['GND'], BLK, 'r', 'l', 30, 50)
    fm = bb_mini(40, 330, 8, sotto=False)
    resistenza(F(fm, 'c2'), F(fm, 'c6'), B220)
    text(F(fm, 'j1')[0] - 10, F(fm, 'j1')[1] + 22, 'breadboard: resistenza da 220 Ω sul DIN', 7, 'SB', GREY, 'l')
    text(F(fm, 'b4')[0], F(fm, 'b4')[1] - 6, '220 Ω', 6.5, 'SB', GREY, 'c')
    q = P['S', '21']
    via([q, (q[0] + 30, q[1] + 10), (300, 150), (280, 290), (F(fm, 'a2')[0] + 20, 312), F(fm, 'a2')], GREEN)
    via([F(fm, 'e6'), (F(fm, 'e6')[0] + 40, F(fm, 'e6')[1] + 20), (pin['DIN'][0] - 40, pin['DIN'][1]), pin['DIN']], GREEN)
    filo(P['G', '20'], al['-'], BLK, 'r', 'd', 50, 90)
    # condensatore tra 5V e GND
    cx, cy = sx - 18, sy + 50
    c.setFillColor(HexColor('#1e3a8a')); c.roundRect(cx - 8, cy, 16, 24, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#cbd5e1')); c.rect(cx + 3, cy, 4, 24, stroke=0, fill=1)
    text(cx, cy + 30, '1000 µF', 6, 'SB', GREY, 'c')
    filo((cx - 4, cy), pin['5V'], RED, 'd', 'l', 10, 20, w=1.8)
    filo((cx + 4, cy), pin['GND'], BLK, 'd', 'l', 14, 14, w=1.8)
    text(420, 280, 'GND alimentatore = GND breakout', 6.5, 'S', GREY, 'c')


def trasmettitore_ir(x, y):
    m = modulo(x, y, 54, 40, 'IR TX', ['S', '+', '−'], '#111827', step=14)
    c.setFillColor(HexColor('#a5b4fc')); c.circle(x + 27, y + 46, 7, stroke=0, fill=1)
    c.rect(x + 20, y + 38, 14, 8, stroke=0, fill=1)
    return m


@disegno
def d_ircomando():
    P = breakout(BX, BY, usati=('38', '42'))
    m = modulo(320, 360, 70, 50, 'IR RX', ['G', 'R', 'Y'], '#111827', step=16)
    c.setFillColor(HexColor('#374151')); c.circle(355, 390, 9, stroke=0, fill=1)
    filo(P['G', '36'], m['G'], BLK, 'r', 'd', 60, 70)
    filo(P['3V3'][3], m['R'], RED, 'r', 'd', 50, 200)
    filo(P['S', '38'], m['Y'], GREEN, 'r', 'd', 80, 90)
    t = trasmettitore_ir(430, 360)
    filo(P['S', '42'], t['S'], VIOLA, 'r', 'd', 120, 130)
    filo(P['G', '42'], t['−'], BLK, 'r', 'd', 150, 140)
    text(355, 440, 'ricevitore (impara)', 6.5, 'SB', GREY, 'c')
    text(457, 440, 'trasmettitore (invia)', 6.5, 'SB', GREY, 'c')


def sensore_acqua(x, y):
    c.setFillColor(HexColor('#b91c1c')); c.roundRect(x, y, 36, 90, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#e5c07b'))
    for i in range(7):
        c.rect(x + 6 + i * 4, y + 30, 1.8, 54, stroke=0, fill=1)
    pins = {}
    for i, n in enumerate(['S', '+', '–']):
        px = x + 6 + i * 12
        c.setStrokeColor(HexColor('#a0a0a0')); c.setLineWidth(1.8); c.line(px, y, px, y - 12)
        text(px, y + 4, n, 6, 'SB', white, 'c')
        pins[n] = (px, y - 12)
    text(x + 18, y + 96, 'sensore acqua', 6.5, 'SB', GREY, 'c')
    return pins


def mq2(x, y):
    m = modulo(x, y, 70, 56, 'MQ-2', ['VCC', 'GND', 'DO', 'AO'], '#1d4ed8', step=13)
    c.setFillColor(HexColor('#9ca3af')); c.circle(x + 35, y + 72, 16, stroke=0, fill=1)
    c.setFillColor(HexColor('#6b7280'))
    for i in range(-2, 3):
        for j in range(-2, 3):
            if i * i + j * j < 6:
                c.circle(x + 35 + i * 5, y + 72 + j * 5, 1.2, stroke=0, fill=1)
    return m


@disegno
def d_fughe():
    P = breakout(BX, BY, usati=('1', '42', '3', '14'), alim=True)
    w = sensore_acqua(440, 380)
    filo(P['S', '1'], w['S'], CYAN, 'r', 'd', 80, 160)
    filo(P['S', '42'], w['+'], RED, 'r', 'd', 100, 150)
    filo(P['G', '42'], w['–'], BLK, 'r', 'd', 120, 140)
    m = mq2(30, 360)
    filo(m['VCC'], P['V', '3'], RED, 'd', 'l', 60, 40)
    filo(m['GND'], P['G', '3'], BLK, 'd', 'l', 50, 30)
    fm = bb_mini(250, 345, 8)
    text(F(fm, 'j4')[0] + 8, F(fm, 'j4')[1] + 22, 'breadboard: partitore per AO (5 V → 3,3 V)', 7, 'SB', GREY, 'c')
    a = m['AO']
    partitore_mini(fm, [a, (a[0] + 30, 380), (190, 440), (F(fm, 'e6')[0] - 30, F(fm, 'e6')[1] + 10)], 'AO',
                   [(F(fm, 'd3')[0] - 30, 330), (150, 250), (P['S', '3'][0] + 40, P['S', '3'][1] + 20), P['S', '3']],
                   [(F(fm, '-1')[0] - 20, 320), (130, 260), (P['G', '46'][0] + 30, P['G', '46'][1] + 20), P['G', '46']])
    pp, pm = _buzzer_volante(P, 200, 340)
    filo(P['S', '14'], pp, VIOLA, 'r', 'd', 40, 60)
    filo(P['G', '14'], pm, BLK, 'r', 'd', 30, 70)

def display_tm1637(x, y):
    m = modulo(x, y, 150, 58, '', ['VCC', 'CLK', 'DIO', 'GND'], '#111827', step=16)
    c.setFillColor(HexColor('#1f2937')); c.rect(x + 8, y + 14, 134, 40, stroke=0, fill=1)
    c.setFont('SB', 30); c.setFillColor(HexColor('#ef4444')); c.drawCentredString(x + 75, y + 22, '12:34')
    return m


def pulsante_volante(x, y):
    c.setFillColor(HexColor('#2b2b2b')); c.roundRect(x - 11, y - 11, 22, 22, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#555555')); c.circle(x, y, 7, stroke=0, fill=1)
    text(x, y + 16, 'ci sono', 6.5, 'SB', GREY, 'c')
    c.setStrokeColor(HexColor('#9a9a9a')); c.setLineWidth(1.8)
    c.line(x - 6, y - 11, x - 6, y - 22); c.line(x + 6, y - 11, x + 6, y - 22)
    return (x - 6, y - 22), (x + 6, y - 22)


@disegno
def d_cucina():
    P = breakout(BX, BY, usati=('42', '41', '40', '1', '21', '47', '3', '14'), alim=True)
    # display e traslatore di livello
    d = display_tm1637(150, 452)
    t = modulo(205, 352, 120, 46, 'traslatore', ['HV', 'H1', 'H2', 'GND', 'LV', 'L1', 'L2'], '#334155', step=15)
    filo(P['3V3'][2], t['LV'], RED, 'r', 'd', 40, 140)
    filo(P['S', '42'], t['L1'], VIOLA, 'r', 'd', 40, 90)
    filo(P['S', '41'], t['L2'], YEL, 'r', 'd', 50, 85)
    filo(P['G', '42'], t['GND'], BLK, 'r', 'd', 60, 80)
    filo(P['V', '41'], t['HV'], RED, 'r', 'd', 70, 100)
    filo(t['H1'], d['CLK'], VIOLA, 'd', 'd', 20, 20, w=1.8)
    filo(t['H2'], d['DIO'], YEL, 'd', 'd', 26, 26, w=1.8)
    filo(t['HV'], d['VCC'], RED, 'd', 'd', 32, 32, w=1.8)
    filo(t['GND'], d['GND'], BLK, 'd', 'd', 38, 38, w=1.8)
    # sensori I2C in parallelo
    b = modulo(345, 440, 58, 46, 'BME280', ['VIN', 'GND', 'SCL', 'SDA'], '#7c3aed', step=12)
    m = modulo(420, 440, 70, 46, 'MLX90614', ['VIN', 'GND', 'SCL', 'SDA'], '#0f766e', step=12)
    filo(P['3V3'][3], b['VIN'], RED, 'r', 'd', 90, 120)
    filo(P['G', '20'], b['GND'], BLK, 'r', 'd', 110, 110)
    filo(P['S', '47'], b['SCL'], GREEN, 'r', 'd', 120, 130)
    filo(P['S', '21'], b['SDA'], BLUEW, 'r', 'd', 135, 125)
    for k, col in (('VIN', RED), ('GND', BLK), ('SCL', GREEN), ('SDA', BLUEW)):
        filo(b[k], m[k], col, 'd', 'd', 14, 14, w=1.8)
    # PIR e pulsante
    pi = pir(430, 330)
    filo(P['V', '40'], pi['VCC'], RED, 'r', 'd', 120, 60)
    filo(P['S', '40'], pi['OUT'], CYAN, 'r', 'd', 135, 55)
    filo(P['G', '40'], pi['GND'], BLK, 'r', 'd', 150, 50)
    p1, p2 = pulsante_volante(360, 320)
    filo(P['S', '1'], p1, GREEN, 'r', 'd', 60, 40)
    filo(P['G', '1'], p2, BLK, 'r', 'd', 70, 40)
    # MQ-2 con partitore e buzzer a sinistra
    q = mq2(15, 330)
    filo(q['VCC'], P['V', '3'], RED, 'd', 'l', 50, 40)
    filo(q['GND'], P['G', '3'], BLK, 'd', 'l', 40, 30)
    fm = bb_mini(10, 545, 8)
    text(F(fm, 'j1')[0] - 10, F(fm, 'j1')[1] + 22, 'breadboard piccola: partitore per AO (5 V → 3,3 V)', 7, 'SB', GREY, 'l')
    a = q['AO']
    partitore_mini(fm, [a, (a[0] + 20, 500), (F(fm, 'e6')[0] + 60, F(fm, 'e6')[1] - 20)], 'AO',
                   [(F(fm, 'd3')[0] - 10, 520), (120, 470), (P['S', '3'][0] + 40, P['S', '3'][1] + 20), P['S', '3']],
                   [(F(fm, '-1')[0] - 8, 530), (5, 420), (P['G', '46'][0] + 20, P['G', '46'][1] + 20), P['G', '46']])
    pp, pm = _buzzer_volante(P, 120, 300)
    filo(P['S', '14'], pp, VIOLA, 'r', 'd', 40, 60)
    filo(P['G', '14'], pm, BLK, 'r', 'd', 30, 70)
    c.setStrokeColor(ORANGE); c.setLineWidth(2); c.circle(*P['CAM'], 16, stroke=1, fill=0)


@disegno
def d_scanner3d():
    P = breakout(BX, BY, usati=('41', '40', '39', '38', '42', '21', '47'), alim=True)
    # motore passo-passo con ULN2003 (in alto a sinistra)
    m = modulo(40, 330, 150, 90, 'ULN2003', ['IN1', 'IN2', 'IN3', 'IN4', '+', '–'], '#15803d', step=16)
    for i in range(4):
        c.setFillColor(HexColor('#ef4444')); c.circle(60 + i * 12, 405, 3, stroke=0, fill=1)
    c.setFillColor(HexColor('#c0c4cc')); c.circle(115, 470, 30, stroke=0, fill=1)
    c.setFillColor(HexColor('#6b7280')); c.circle(115, 470, 5, stroke=0, fill=1)
    text(115, 508, '28BYJ-48 (fa girare il disco)', 7, 'SB', GREY, 'c')
    filo(P['S', '41'], m['IN1'], BLUEW, 'r', 'd', 40, 120)
    filo(P['S', '40'], m['IN2'], GREEN, 'r', 'd', 55, 130)
    filo(P['S', '39'], m['IN3'], VIOLA, 'r', 'd', 70, 140)
    filo(P['S', '38'], m['IN4'], CYAN, 'r', 'd', 85, 150)
    filo(P['V', '19'], m['+'], RED, 'r', 'd', 100, 170)
    filo(P['G', '20'], m['–'], BLK, 'r', 'd', 115, 180)
    # servo per l'inclinazione con il sensore laser sopra
    servo_spinotto(P, '42', 430, 300)
    v = modulo(380, 420, 90, 46, 'VL53L1X', ['VIN', 'GND', 'SCL', 'SDA'], '#7c3aed', step=14)
    text(425, 478, 'sensore laser sulla squadretta del servo', 6.5, 'S', GREY, 'c')
    filo(P['3V3'][2], v['VIN'], RED, 'r', 'd', 60, 150)
    filo(P['G', '21'], v['GND'], BLK, 'r', 'd', 120, 120)
    filo(P['S', '47'], v['SCL'], GREEN, 'r', 'd', 140, 130)
    filo(P['S', '21'], v['SDA'], BLUEW, 'r', 'd', 160, 125)
    c.setStrokeColor(ORANGE); c.setLineWidth(2); c.circle(*P['CAM'], 16, stroke=1, fill=0)
    etichetta(P['CAM'][0], P['CAM'][1] + 22, 'fotocamera', ORANGE, 'c', 7)


def disegna(pid, top, bottom, x0=40, width=515):
    """Disegna il progetto nel riquadro; True se esiste un disegno dedicato."""
    fn = D.get(pid)
    if not fn:
        return False
    fw, fh = getattr(fn, 'size', (FW, FH))
    s = min(1.0, (top - bottom) / fh, width / fw)
    c.saveState()
    c.translate(x0 + (width - fw * s) / 2, bottom + (top - bottom - fh * s) / 2)
    c.scale(s, s)
    fn()
    c.restoreState()
    return True


d_fughe.size = (515, 555)
d_cucina.size = (515, 750)
