"""CIEDE2000 for D65 sRGB theme colors; distances are unitless Delta E."""
import math


def lab(rgb):
    def linear(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = map(linear, rgb)
    x = (0.4124564*r + 0.3575761*g + 0.1804375*b) / 0.95047
    y = 0.2126729*r + 0.7151522*g + 0.0721750*b
    z = (0.0193339*r + 0.1191920*g + 0.9503041*b) / 1.08883
    def f(t): return t**(1/3) if t > (6/29)**3 else t/(3*(6/29)**2) + 4/29
    fx, fy, fz = map(f, (x, y, z))
    return (116*fy - 16, 500*(fx-fy), 200*(fy-fz))


def delta_e(x, y):
    l1, a1, b1 = x
    l2, a2, b2 = y
    c1, c2 = math.hypot(a1, b1), math.hypot(a2, b2)
    cm = (c1+c2)/2
    g = (1-math.sqrt(cm**7/(cm**7+25**7)))/2
    ap1, ap2 = (1+g)*a1, (1+g)*a2
    cp1, cp2 = math.hypot(ap1,b1), math.hypot(ap2,b2)
    def hue(a,b): return math.degrees(math.atan2(b,a)) % 360 if a or b else 0
    h1, h2 = hue(ap1,b1), hue(ap2,b2)
    dl, dc = l2-l1, cp2-cp1
    dh = h2-h1
    if cp1*cp2 == 0: dh = 0
    elif dh > 180: dh -= 360
    elif dh < -180: dh += 360
    dhp = 2*math.sqrt(cp1*cp2)*math.sin(math.radians(dh/2))
    lm, cpm = (l1+l2)/2, (cp1+cp2)/2
    if cp1*cp2 == 0: hm = h1+h2
    elif abs(h1-h2) <= 180: hm = (h1+h2)/2
    elif h1+h2 < 360: hm = (h1+h2+360)/2
    else: hm = (h1+h2-360)/2
    t = 1 - .17*math.cos(math.radians(hm-30)) + .24*math.cos(math.radians(2*hm)) + .32*math.cos(math.radians(3*hm+6)) - .20*math.cos(math.radians(4*hm-63))
    sl = 1 + .015*(lm-50)**2/math.sqrt(20+(lm-50)**2)
    sc = 1 + .045*cpm
    sh = 1 + .015*cpm*t
    rt = -2*math.sqrt(cpm**7/(cpm**7+25**7))*math.sin(math.radians(60*math.exp(-((hm-275)/25)**2)))
    v1,v2,v3 = dl/sl, dc/sc, dhp/sh
    return math.sqrt(v1*v1 + v2*v2 + v3*v3 + rt*v2*v3)
