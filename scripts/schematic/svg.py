"""Minimal SVG canvas + lab-style symbols (stdlib only)."""
FONT = "DejaVu Sans"
BLUE, GREY, BLACK = "#14307a", "#6b6b6b", "#000000"


def tw(t, fs):
    w = 0.0
    for ch in t:
        w += 0.32 if ch in " .,:;il|!'1()[]/" else (0.68 if ch.isupper() or ch in "mwMW" else 0.6)
    return w * fs


class Canvas:
    def __init__(s, w=1000, h=650):
        s.w, s.h = w, h
        s.out, s.texts, s.segs = [], [], []

    def line(s, pts, w=1.5, color=BLACK, dash=None, reg=True):
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        s.out.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="%s" stroke-linejoin="round"%s/>'
                     % (" ".join("%g,%g" % p for p in pts), color, w, d))
        if reg:
            for a, b in zip(pts, pts[1:]):
                s.segs.append((a, b))

    def dot(s, x, y, r=3):
        s.out.append('<circle cx="%g" cy="%g" r="%g" fill="#000"/>' % (x, y, r))

    def circle(s, x, y, r, fill="#fff", reg=False):
        s.out.append('<circle cx="%g" cy="%g" r="%g" fill="%s" stroke="#000" stroke-width="1.5"/>' % (x, y, r, fill))

    def poly(s, pts, fill="#000"):
        s.out.append('<polygon points="%s" fill="%s" stroke="#000" stroke-width="1"/>' % (" ".join("%g,%g" % p for p in pts), fill))

    def rect(s, x, y, w, h, dash=None, color=BLACK, sw=1.5):
        d = ' stroke-dasharray="%s"' % dash if dash else ""
        s.out.append('<rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="%s" stroke-width="%g"%s/>' % (x, y, w, h, color, sw, d))

    def text(s, x, y, t, fs=11, color=BLACK, anchor="start", bold=False, check=True):
        if not t:
            return
        w = tw(t, fs) * (1.05 if bold else 1)
        x0 = x if anchor == "start" else (x - w if anchor == "end" else x - w / 2)
        s.out.append('<text x="%g" y="%g" font-family="%s" font-size="%g" fill="%s" text-anchor="%s"%s>%s</text>'
                     % (x, y, FONT, fs, color, anchor, ' font-weight="bold"' if bold else "",
                        t.replace("&", "&amp;").replace("<", "&lt;")))
        if check:
            s.texts.append((x0, y - 0.78 * fs, x0 + w, y + 0.22 * fs, t))

    def warnings(s):
        wr = []
        T = s.texts
        for i in range(len(T)):
            for j in range(i + 1, len(T)):
                a, b = T[i], T[j]
                if a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1:
                    wr.append("text/text: %r x %r" % (a[4], b[4]))
        for a in T:
            for p, q in s.segs:
                x0, x1 = sorted((p[0], q[0])); y0, y1 = sorted((p[1], q[1]))
                if x1 >= a[0] + 1 and x0 <= a[2] - 1 and y1 >= a[1] + 1 and y0 <= a[3] - 1:
                    wr.append("text/wire: %r at %s" % (a[4], (p, q)))
                    break
        return wr

    def save(s, path, bg="#ffffff"):
        body = "\n".join(s.out)
        open(path, "w").write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d">\n'
                              '<rect width="100%%" height="100%%" fill="%s"/>\n%s\n</svg>\n' % (s.w, s.h, s.w, s.h, bg, body))


def mos(c, cx, cy, typ, sx=1, body=None):
    """Lab MOSFET. Gate left (sx=1) or right (sx=-1). NMOS: D top, S bottom. PMOS: S top, D bottom.
    body: None (omitted) or 'tie' (drawn, wired to source) or 'pin' (drawn, B pin returned).
    returns dict of pins G,D,S,B."""
    X = lambda dx: cx + sx * dx
    top, bot = cy - 30, cy + 30
    p = typ == "p"
    gx = -22 if p else -14
    c.line([(X(-36), cy), (X(gx), cy)])
    if p:
        c.circle(X(-18), cy, 4)
    c.line([(X(-14), cy - 14), (X(-14), cy + 14)])
    c.line([(X(-8), cy - 20), (X(-8), cy + 20)])
    c.line([(X(-8), cy - 20), (X(12), cy - 20), (X(12), top)])
    c.line([(X(-8), cy + 20), (X(12), cy + 20), (X(12), bot)])
    sy = cy - 20 if p else cy + 20
    if p:   # arrow into the channel
        c.poly([(X(-2), sy), (X(5), sy - 3.5), (X(5), sy + 3.5)])
    else:   # arrow out of the channel
        c.poly([(X(5), sy), (X(-2), sy - 3.5), (X(-2), sy + 3.5)])
    pins = {"G": (X(-36), cy), "D": (X(12), bot if p else top), "S": (X(12), top if p else bot), "B": (X(12), cy)}
    if body:
        c.line([(X(-8), cy), (X(12), cy)])
        if body == "tie":
            s = pins["S"]
            c.line([(X(12), cy), (X(12), sy)])
            c.dot(X(12), sy, 2.5)
    return pins


def gnd(c, x, y):
    c.line([(x, y), (x, y + 8)])
    c.line([(x - 9, y + 8), (x + 9, y + 8)]); c.line([(x - 5.5, y + 12), (x + 5.5, y + 12)]); c.line([(x - 2, y + 16), (x + 2, y + 16)])


def vdd_sym(c, x, y):
    c.line([(x, y), (x, y - 8)]); c.line([(x - 9, y - 8), (x + 9, y - 8)])


def cap(c, x, y1, y2):
    m = (y1 + y2) / 2
    c.line([(x, y1), (x, m - 3)]); c.line([(x - 9, m - 3), (x + 9, m - 3)])
    c.line([(x - 9, m + 3), (x + 9, m + 3)]); c.line([(x, m + 3), (x, y2)])


def res(c, x1, x2, y):
    m = (x1 + x2) / 2
    c.line([(x1, y), (m - 12, y)]); c.rect(m - 12, y - 4.5, 24, 9); c.line([(m + 12, y), (x2, y)])


def cap_h(c, y, x1, x2):
    m = (x1 + x2) / 2
    c.line([(x1, y), (m - 3, y)]); c.line([(m - 3, y - 9), (m - 3, y + 9)])
    c.line([(m + 3, y - 9), (m + 3, y + 9)]); c.line([(m + 3, y), (x2, y)])


def vsrc_h(c, xc, y, r=11, plus="right", kind="v"):
    c.line([(xc - r - 12, y), (xc - r, y)]); c.line([(xc + r, y), (xc + r + 12, y)])
    c.circle(xc, y, r)
    if kind == "i":
        c.line([(xc - 6, y), (xc + 6, y)]); c.poly([(xc + 7, y), (xc + 1, y - 3.5), (xc + 1, y + 3.5)])
    else:
        px = xc + 5 if plus == "right" else xc - 5
        mx = xc - 5 if plus == "right" else xc + 5
        c.line([(px - 2.5, y), (px + 2.5, y)]); c.line([(px, y - 2.5), (px, y + 2.5)]); c.line([(mx - 2.5, y), (mx + 2.5, y)])


def vsrc_v(c, x, yc, r=11, kind="v"):
    c.line([(x, yc - r - 10), (x, yc - r)]); c.line([(x, yc + r), (x, yc + r + 10)])
    c.circle(x, yc, r)
    if kind == "i":
        c.line([(x, yc + 6), (x, yc - 6)]); c.poly([(x, yc - 7), (x - 3.5, yc - 1), (x + 3.5, yc - 1)])
    else:
        c.line([(x - 2.5, yc - 5), (x + 2.5, yc - 5)]); c.line([(x, yc - 7.5), (x, yc - 2.5)]); c.line([(x - 2.5, yc + 5), (x + 2.5, yc + 5)])


def pin(c, x, y, name, side="r", fs=11, sub=None):
    c.circle(x, y, 3.5)
    if side == "r":
        c.text(x + 8, y + 4, name, fs, BLACK, "start", True)
    else:
        c.text(x - 8, y + 4, name, fs, BLACK, "end", True)
