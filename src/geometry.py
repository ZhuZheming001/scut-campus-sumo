import math
import xml.etree.ElementTree as ET

def utm(lon, lat, zone):
    a, ecc, k = 6378137.0, 0.0066943799901413165, 0.9996
    ep = ecc / (1 - ecc)
    p = math.radians(lat)
    dl = math.radians(lon - ((zone - 1) * 6 - 177))
    n = a / math.sqrt(1 - ecc * math.sin(p) ** 2)
    t, c, aa = math.tan(p) ** 2, ep * math.cos(p) ** 2, math.cos(p) * dl
    m = a * ((1-ecc/4-3*ecc**2/64-5*ecc**3/256)*p
             -(3*ecc/8+3*ecc**2/32+45*ecc**3/1024)*math.sin(2*p)
             +(15*ecc**2/256+45*ecc**3/1024)*math.sin(4*p)
             -(35*ecc**3/3072)*math.sin(6*p))
    x = k*n*(aa+(1-t+c)*aa**3/6+(5-18*t+t*t+72*c-58*ep)*aa**5/120)+500000
    y = k*(m+n*math.tan(p)*(aa*aa/2+(5-t+9*c+4*c*c)*aa**4/24
                           +(61-58*t+t*t+600*c-330*ep)*aa**6/720))
    return x, y

def write_xml(path, root):
    ET.indent(root, space='    ')
    ET.ElementTree(root).write(path, encoding='utf-8', xml_declaration=True)

def project_on_shape(point, shape):
    best = None
    offset = 0.0
    for a, b in zip(shape, shape[1:]):
        dx, dy = b[0]-a[0], b[1]-a[1]
        length = math.hypot(dx, dy)
        if not length:
            continue
        t = min(1.0, max(0.0, ((point[0]-a[0])*dx+(point[1]-a[1])*dy)/length**2))
        q = (a[0]+t*dx, a[1]+t*dy)
        candidate = (math.dist(point, q), offset+t*length, q)
        if best is None or candidate[0] < best[0]:
            best = candidate
        offset += length
    if best is None:
        raise ValueError('Empty edge geometry')
    return best

def contains(p, polygon):
    result = False
    for a, b in zip(polygon, polygon[1:]+polygon[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]):
            at_x = a[0]+(p[1]-a[1])*(b[0]-a[0])/(b[1]-a[1])
            if p[0] < at_x:
                result = not result
    return result
