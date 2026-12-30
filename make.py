"""Makes or updates one city pack for My Map.   python make.py "Udaipur"

Needs only Python 3 and internet. Writes packs/<city>.json and packs/index.json.
Run again to refresh the map: places already in the file are kept, so your edits stay.
  --km 6              how far from the centre the offline map reaches
  --from backup.json  also add the places and missing roads you saved for this city on your phone (Profile > Save backup)
"""
import argparse, datetime, html, json, math, pathlib, re, time, urllib.error, urllib.parse, urllib.request

PACKS = pathlib.Path(__file__).parent / 'packs'
LIMIT = 300_000  # characters of map in one pack: old phones must open it quickly
HOUSES, NEAR = 5000, 900  # most buildings and everyday places kept, nearest to the famous places first
KINDS = {'Q44539': 'Temple', 'Q32815': 'Mosque', 'Q16970': 'Church', 'Q1010155': 'Ghat', 'Q1473950': 'Stepwell', 'Q853854': 'Clock tower', 'Q1785071': 'Fort', 'Q16560': 'Palace',
         'Q33506': 'Museum', 'Q1254933': 'Observatory', 'Q62832': 'Observatory', 'Q43501': 'Zoo', 'Q23397': 'Lake', 'Q22698': 'Park', 'Q1107656': 'Garden', 'Q330284': 'Market',
         'Q936941': 'Monument', 'Q321053': 'Monument', 'Q381885': 'Monument', 'Q4989906': 'Monument', 'Q839954': 'Ancient site', 'Q1370598': 'Place of worship', 'Q570116': 'Attraction', 'Q811979': 'Landmark'}
DULL = re.compile(r'(?i)station|college|school|university|institut|hospital|hotel|resort|airport|airstrip|office|court|stadium|power|bridge|dam$|headquarters|laborator|bus stand|terminal')


def get(url, data=None, tries=4, **query):
    if query: url += '?' + urllib.parse.urlencode(query)
    body = urllib.parse.urlencode(data).encode() if data else None
    for n in range(tries):
        try:
            r = urllib.request.Request(url, body, {'User-Agent': 'my-map-city-packs/1.0', 'Accept': 'application/json'})
            with urllib.request.urlopen(r, timeout=90) as f: return json.load(f)
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            if n == tries - 1: raise SystemExit(f'{urllib.parse.urlparse(url).hostname} is not answering ({e}). Try again in a few minutes.')
            time.sleep(4 * (n + 1))


def metres(a, b):
    return 111200 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0])))


def famous(lat, lon, km):
    """Known sights from Wikidata, with the photo and first lines from Wikipedia."""
    kinds = ' '.join('wd:' + k for k in KINDS)
    rows = get('https://query.wikidata.org/sparql', {'query': f'''SELECT ?i ?iLabel ?c ?k ?n ?a ?pic WHERE {{
      SERVICE wikibase:around {{ ?i wdt:P625 ?c. bd:serviceParam wikibase:center "Point({lon} {lat})"^^geo:wktLiteral; wikibase:radius "{km}". }}
      VALUES ?k {{ {kinds} }} ?i wdt:P31/wdt:P279* ?k. ?i wikibase:sitelinks ?n.
      OPTIONAL {{ ?i wdt:P18 ?pic. }}
      OPTIONAL {{ ?a schema:about ?i; schema:isPartOf <https://en.wikipedia.org/>. }}
      SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}'''})['results']['bindings']
    found = {}
    for r in rows:
        q, kind, name = r['i']['value'].split('/')[-1], r['k']['value'].split('/')[-1], r['iLabel']['value']
        if re.fullmatch(r'Q\d+', name) or not int(r['n']['value']): continue
        if kind == 'Q811979' and (DULL.search(name) or 'a' not in r): continue
        name = re.sub(r'\s+', ' ', name); name = name[0].upper() + name[1:]
        x, y = map(float, re.findall(r'-?[\d.]+', r['c']['value']))
        p = found.setdefault(q, {'name': name, 'rank': 99, 'lat': round(y, 5), 'lon': round(x, 5), 'links': int(r['n']['value']), 'title': urllib.parse.unquote(r['a']['value'].split('/wiki/')[1]).replace('_', ' ') if 'a' in r else '', 'photo': urllib.parse.unquote(r['pic']['value'].split('FilePath/')[1]) if 'pic' in r else ''})
        k = list(KINDS).index(kind)
        if k < p['rank']: p['rank'], p['type'] = k, KINDS[kind]
    best = []
    for p in sorted(found.values(), key=lambda p: (not p['title'], -p['links'])):  # of many small sights on one spot, keep the best known two
        if p['title'] or sum(metres((p['lat'], p['lon']), (x['lat'], x['lon'])) < 300 for x in best) < 2: best.append(p)
    best = best[:40]
    out = []
    for p in best:
        out.append({'id': slug(p['name']), 'name': p['name'], 'type': p['type'], 'lat': p['lat'], 'lon': p['lon'], 'text': '', 'wiki': p['title'], **({'photo': p['photo']} if p['photo'] and not p['title'] else {})})
    return out


def wikipedia(places):
    """Fills photo, and text where there is none, for places that name their Wikipedia page in "wiki"."""
    want = [p for p in places if p.get('wiki') and not (p.get('img') and p.get('text'))]
    for i in range(0, len(want), 20):
        part = want[i:i + 20]
        d = get('https://en.wikipedia.org/w/api.php', action='query', format='json', redirects=1, titles='|'.join(p['wiki'] for p in part),
                prop='pageimages|extracts', piprop='thumbnail', pithumbsize=500, pilimit='max', exintro=1, explaintext=1, exsentences=2, exlimit='max')['query']
        moved = {x['from']: x['to'] for x in d.get('normalized', []) + d.get('redirects', [])}
        pages = {x['title']: x for x in d['pages'].values()}
        for p in part:
            t = p['wiki']
            for _ in range(2): t = moved.get(t, t)
            page = pages.get(t, {})
            p['img'] = p.get('img') or page.get('thumbnail', {}).get('source', '').split('?')[0]
            p['text'] = p['text'] or re.sub(r'\s+', ' ', page.get('extract') or '').strip()


def commons(places):
    """Photo and credit for places that name a Wikimedia Commons file in "photo"."""
    want = [p for p in places if p.get('photo') and not p.get('by')]
    for i in range(0, len(want), 20):
        part = want[i:i + 20]
        d = get('https://commons.wikimedia.org/w/api.php', action='query', format='json', titles='|'.join('File:' + p['photo'] for p in part),
                prop='imageinfo', iiprop='url|extmetadata', iiurlwidth=500, iiextmetadatafilter='Artist|LicenseShortName')['query']
        moved = {x['from']: x['to'] for x in d.get('normalized', [])}
        pages = {x['title']: x.get('imageinfo', [{}])[0] for x in d['pages'].values()}
        for p in part:
            info = pages.get(moved.get('File:' + p['photo'], 'File:' + p['photo'])) or {}
            if not info.get('thumburl'): print(f'No photo called "{p["photo"]}" on Wikimedia Commons'); continue
            meta = lambda k: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', info.get('extmetadata', {}).get(k, {}).get('value', '')))).strip()
            p['img'], p['by'] = info['thumburl'].split('?')[0], ', '.join(x for x in (meta('Artist')[:60], meta('LicenseShortName')) if x) or 'Unknown'


def simplify(q, tol):
    """Douglas-Peucker: drops points that change the line by less than tol metres."""
    keep, todo = {0, len(q) - 1}, [(0, len(q) - 1)]
    while todo:
        a, b = todo.pop()
        kx = math.cos(math.radians(q[a][0]))
        ax, ay, bx, by = q[a][1] * kx, q[a][0], q[b][1] * kx, q[b][0]
        dx, dy = bx - ax, by - ay
        size, far, at = dx * dx + dy * dy, 0, None
        for i in range(a + 1, b):
            x, y = q[i][1] * kx - ax, q[i][0] - ay
            t = max(0, min(1, (x * dx + y * dy) / size)) if size else 0
            d = math.hypot(x - t * dx, y - t * dy) * 111200
            if d > far: far, at = d, i
        if far > tol: keep.add(at); todo += [(a, at), (at, b)]
    return [q[i] for i in sorted(keep)]


def join(lines):
    """Joins pieces of road that meet end to end, so fewer points are stored."""
    ends = {}
    for n, l in enumerate(lines):
        for e in (l[0], l[-1]): ends.setdefault(e, set()).add(n)
    used, out = set(), []
    for n, l in enumerate(lines):
        if n in used: continue
        used.add(n); l = list(l)
        for _ in range(2):
            while True:
                nxt = [m for m in ends[l[-1]] if m not in used]
                if len(ends[l[-1]]) != 2 or not nxt: break
                m = lines[nxt[0]]; used.add(nxt[0])
                l += m[1:] if m[0] == l[-1] else m[::-1][1:]
            l.reverse()
        out.append(l)
    return out


def inside(p, ring):
    return sum((a[0] > p[0]) != (b[0] > p[0]) and p[1] < (b[1] - a[1]) * (p[0] - a[0]) / (b[0] - a[0]) + a[1] for a, b in zip(ring, ring[1:] + ring[:1])) % 2 == 1


def islands(outer, inner):
    """Water as single outlines: land inside it is cut out through a slit from the shore."""
    turn = lambda r: sum(a[1] * b[0] - b[1] * a[0] for a, b in zip(r, r[1:] + r[:1])) > 0
    outer = [simplify(r, 4) for r in outer]
    size = lambda r: metres((min(p[0] for p in r), min(p[1] for p in r)), (max(p[0] for p in r), max(p[1] for p in r)))
    for hole in sorted(inner, key=size, reverse=True):
        if size(hole) < 25: continue
        hole = simplify(hole, 4)
        for n, r in enumerate(outer):
            if len(hole) < 4 or not inside(hole[0], r): continue
            if turn(hole) == turn(r): hole = hole[::-1]
            i, j = min(((i, j) for i in range(len(r)) for j in range(len(hole))), key=lambda t: metres(r[t[0]], hole[t[1]]))
            ring = hole[:-1] if hole[0] == hole[-1] else hole; j %= len(ring)
            outer[n] = r[:i + 1] + ring[j:] + ring[:j + 1] + r[i:]; break
    return outer


def encode(q):
    """The usual "encoded polyline" text, five decimals."""
    s, last = '', (0, 0)
    for p in q:
        now = (round(p[0] * 1e5), round(p[1] * 1e5))
        for a, b in zip(now, last):
            v = (a - b) << 1
            if v < 0: v = ~v
            while v >= 32: s += chr((32 | v & 31) + 63); v >>= 5
            s += chr(v + 63)
        last = now
    return s


NEARBY = (  # everyday places OpenStreetMap already has: key, values, category in the app. Hotels and hostels are left for people to add
    ('amenity', 'restaurant|fast_food|cafe|ice_cream|food_court', 'food'), ('shop', 'sweets|confectionery|bakery', 'food'),
    ('railway', 'station|halt', 'rail'), ('amenity', 'bus_station|taxi', 'station'), ('aeroway', 'aerodrome', 'station'),
    ('amenity', 'bicycle_rental|motorcycle_rental|car_rental', 'rental'), ('shop', 'rental', 'rental'),
    ('amenity', 'fuel|charging_station', 'fuel'), ('amenity', 'atm|bank', 'atm'), ('amenity', 'hospital|clinic|doctors|pharmacy', 'medical'),
    ('amenity', 'marketplace', 'shop'), ('shop', '.+', 'shop'))
PLAIN = {'rental': 'Rental', 'fuel': 'Petrol pump', 'atm': 'ATM', 'medical': 'Medical'}  # these help even without a name


def around(box, lat, lon, places):
    """Building outlines for the 3D map, and the stores, stations and so on that are already on OpenStreetMap."""
    dy, dx = 4 / 111.2, 4 / 111.2 / math.cos(math.radians(lat)); core = ','.join(str(round(v, 4)) for v in (lat - dy, lon - dx, lat + dy, lon + dx))
    keys = {k: '|'.join(v for a, v, _ in NEARBY if a == k) for k, _, _ in NEARBY}
    q = '[out:json][timeout:120];' + f'way[building]({core});out geom;(' + ''.join(f'nwr["{k}"~"^({v})$"]({",".join(map(str, box))});' for k, v in keys.items()) + ');out tags center;'
    try: got = get('https://overpass-api.de/api/interpreter', {'data': q}, tries=2)
    except SystemExit: got = get('https://overpass.private.coffee/api/interpreter', {'data': q})
    spots = [(p['lat'], p['lon']) for p in places] + [(lat, lon)]
    house, near, seen = [], [], set()
    for e in got['elements']:
        t = e.get('tags', {})
        if 'geometry' in e:
            g = [(p['lat'], p['lon']) for p in e['geometry'] if p]
            if len(g) > 3 and g[0] == g[-1]: house.append((min(metres(g[0], s) for s in spots), g))
            continue
        c = e.get('center') or e; cat = next((c for k, v, c in NEARBY if re.fullmatch(v, t.get(k, ''))), None)
        name = (t.get('name:en') or t.get('name') or t.get('brand') or PLAIN.get(cat, '')).strip()
        if t.get('railway') in ('station', 'halt') and not re.search('station|junction', name, re.I): name += ' railway station'
        if not (cat and name and 'lat' in c) or t.get('disused:shop') or t.get('shop') == 'vacant': continue
        at = (round(c['lat'], 5), round(c['lon'], 5))
        if (name, round(at[0], 3), round(at[1], 3)) in seen or any(metres(at, s) < 25 and cat == 'food' for s in spots[:-1]): continue
        seen.add((name, round(at[0], 3), round(at[1], 3))); near.append((min(metres(at, s) for s in spots), [cat, name[:60], *at]))
    small = lambda g: encode(simplify(g[:-1] + [g[0]], 1.5)[:-1]) if len(g) > 5 else encode(g[:-1])
    return [small(g) for _, g in sorted(house, key=lambda h: h[0])[:HOUSES]], sorted(n for _, n in sorted(near)[:NEAR])


def street_map(lat, lon, km, places=()):
    dy, dx = km / 111.2, km / 111.2 / math.cos(math.radians(lat))
    box = [round(v, 4) for v in (lat - dy, lon - dx, lat + dy, lon + dx)]
    for p in places:  # a famous place just outside still gets its roads
        if metres((p['lat'], p['lon']), (lat, lon)) < (km + 4) * 1000: box = [round(min(box[0], p['lat'] - .006), 4), round(min(box[1], p['lon'] - .006), 4), round(max(box[2], p['lat'] + .006), 4), round(max(box[3], p['lon'] + .006), 4)]
    q = f'''[out:json][timeout:80][bbox:{','.join(map(str, box))}];(
      way[highway~"^(motorway|trunk|primary|secondary|tertiary|motorway_link|trunk_link|primary_link|secondary_link|tertiary_link|residential|unclassified|living_street|pedestrian|footway|path|steps|track|service)$"][access!~"^(no|private)$"][service!~"^(driveway|parking_aisle|drive-through)$"][footway!~"^(sidewalk|crossing)$"];
      way[railway=rail][!service]; way[waterway~"^(river|canal)$"]; way[natural=water]; relation[natural=water]; way[leisure~"^(park|garden)$"];);out geom;'''
    try: got = get('https://overpass-api.de/api/interpreter', {'data': q}, tries=2)
    except SystemExit: got = get('https://overpass.private.coffee/api/interpreter', {'data': q})
    lines = {k: [] for k in ('main', 'small', 'foot', 'rail', 'river', 'water', 'park')}
    def add(k, g):
        g = [(p['lat'], p['lon']) for p in g or [] if p]
        if len(g) > 1: lines[k].append(g)
    for e in got['elements']:
        t = e.get('tags', {})
        if e['type'] == 'relation':
            part = {}
            for role in ('outer', 'inner'):
                ring = [[(p['lat'], p['lon']) for p in m['geometry'] if p] for m in e['members'] if m.get('role') == role and m.get('geometry')]
                part[role] = [r for r in join([r for r in ring if len(r) > 1]) if metres(r[0], r[-1]) < 5]
            lines['water'] += islands(part['outer'], part['inner'])
        elif t.get('natural') == 'water': add('water', e.get('geometry'))
        elif 'leisure' in t: add('park', e.get('geometry'))
        elif 'waterway' in t: add('river', e.get('geometry'))
        elif 'railway' in t: add('rail', e.get('geometry'))
        else: add('main' if re.match('motorway|trunk|primary|secondary|tertiary', t['highway']) else 'foot' if re.match('footway|path|steps|track|service', t['highway']) else 'small', e.get('geometry'))
    if not lines['main']: raise SystemExit('OpenStreetMap sent no roads for this city. Try again in a few minutes.')
    seen = {}
    for k in ('main', 'small', 'foot'):
        lines[k] = join(lines[k])
        for l in lines[k]:
            for p in l: seen[p] = seen.get(p, 0) + 1
    def trim(l, tol):  # points where roads meet always stay: the app finds its way along them
        cut = [0] + [i for i in range(1, len(l) - 1) if seen.get(l[i], 0) > 1] + [len(l) - 1]
        return [l[0]] + [p for a, b in zip(cut, cut[1:]) for p in simplify(l[a:b + 1], tol)[1:]]
    long = lambda l: sum(metres(a, b) for a, b in zip(l, l[1:]))
    for k in ('rail', 'river'): lines[k] = join(lines[k])
    lines['water'] = [simplify(l, 4) if len(l) == len(set(l)) + 1 else l for l in lines['water']]
    for tol, lane, walk in ((4, 0, 0), (6, 0, 60), (6, 0, 120), (8, 0, 250), (8, 60, 500), (10, 120, 1e9), (12, 500, 1e9), (15, 1e9, 1e9)):  # big city: leave out the shortest footpaths first, then the shortest lanes
        least = {'small': lane, 'foot': walk}
        out = {k: [encode(l if k == 'water' else trim(l, tol)) for l in v if long(l) >= least.get(k, 0)] for k, v in lines.items()}
        if sum(len(s) for v in out.values() for s in v) < LIMIT: break
    return box, out


slug = lambda s: re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-') or 'place'


def write(pack):
    """One place per line, so the file is easy to edit and to review on GitHub."""
    j = lambda v: json.dumps(v, ensure_ascii=False, separators=(',', ':'))
    head = [f'"{k}":{j(pack[k])}' for k in ('id', 'v', 'name', 'state', 'about', 'lat', 'lon', 'box')]
    text = '{' + ',\n'.join(head) + ',\n"places":[\n' + ',\n'.join(map(j, pack['places'])) + '\n],\n"near":[\n' + ',\n'.join(map(j, pack.get('near', []))) + '\n],\n"map":{\n' + ',\n'.join(f'"{k}":{j(v)}' for k, v in pack['map'].items()) + '\n}}\n'
    json.loads(text)
    (PACKS / f'{pack["id"]}.json').write_text(text, encoding='utf-8', newline='\n')


def index():
    rows = []
    for f in sorted(PACKS.glob('*.json')):
        if f.name == 'index.json' or f.stem.endswith('-3d'): continue
        p = json.loads(f.read_text(encoding='utf-8'))
        ids = [x['id'] for x in p['places']]
        if len(ids) != len(set(ids)): raise SystemExit(f'{f.name}: two places have the same id.')
        for x in p['places']:
            if not (x['name'] and metres((x['lat'], x['lon']), (p['lat'], p['lon'])) < 80_000): raise SystemExit(f'{f.name}: check the name and location of "{x["name"]}".')
        rows.append({**{k: p[k] for k in ('id', 'v', 'name', 'state', 'about', 'lat', 'lon')}, 'n': len(ids), 'kb': math.ceil(f.stat().st_size / 1024), 'kb3': math.ceil(three.stat().st_size / 1024) if (three := PACKS / f'{p["id"]}-3d.json').exists() else 0})
    (PACKS / 'index.json').write_text('[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n]\n', encoding='utf-8', newline='\n')
    return rows


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('city', nargs='?', help='leave out to only rebuild index.json'); a.add_argument('--km', type=float, default=6); a.add_argument('--from', dest='backup')
    o = a.parse_args(); PACKS.mkdir(exist_ok=True)
    if o.city:
        hit = get('https://nominatim.openstreetmap.org/search', q=o.city, format='jsonv2', addressdetails=1, limit=1, featureType='city', **{'accept-language': 'en'})
        if not hit: raise SystemExit(f'No city called "{o.city}" was found.')
        c = hit[0]; name = c['name']; lat, lon = round(float(c['lat']), 5), round(float(c['lon']), 5); f = PACKS / f'{slug(name)}.json'
        old = json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}
        pack = {'id': slug(name), 'name': name, 'state': c['address'].get('state') or c['address'].get('country', ''), 'about': '', 'lat': lat, 'lon': lon, **old}
        pack['v'] = max(int(datetime.date.today().strftime('%Y%m%d00')), old.get('v', 0) + 1)
        places = old.get('places') or famous(pack['lat'], pack['lon'], o.km + 4)
        if o.backup:
            for p in json.loads(pathlib.Path(o.backup).read_text(encoding='utf-8'))['places']:
                if p['city'].lower() == name.lower() and not p['id'].startswith(pack['id'] + '/') and all(metres((p['lat'], p['lon']), (x['lat'], x['lon'])) > 30 for x in places):
                    places.append({'id': slug(p['name']), 'name': p['name'], 'type': 'Place', 'lat': round(p['lat'], 5), 'lon': round(p['lon'], 5), 'text': p.get('note', ''), 'wiki': '', 'cat': p.get('cat') or 'tourist', 'sub': p.get('sub', ''), 'dish': p.get('dish', ''), **{k: p[k] for k in ('gates', 'nophone', 'hours', 'off') if p.get(k) not in (None, [])}})
            mine = {p['id'][len(pack['id']) + 1:]: p for p in json.loads(pathlib.Path(o.backup).read_text(encoding='utf-8'))['places'] if p['id'].startswith(pack['id'] + '/')}
            for p in places:  # locations corrected on the phone, entries, exits and hours
                if p.get('id') in mine:
                    m = mine[p['id']]; p['lat'], p['lon'] = round(m['lat'], 5), round(m['lon'], 5)
                    p.update({k: m[k] for k in ('gates', 'nophone', 'hours', 'off') if m.get(k) not in (None, [])})
        taken = set()
        for p in places:
            p.setdefault('text', ''); p.setdefault('cat', 'temple' if p['type'] == 'Temple' else 'tourist'); base = p.get('id') or slug(p['name']); p['id'] = base; n = 2
            while p['id'] in taken: p['id'] = f'{base}-{n}'; n += 1
            taken.add(p['id'])
        wikipedia(places); commons(places); pack['places'] = places
        pack['box'], pack['map'] = street_map(pack['lat'], pack['lon'], o.km, places)
        extra = old.get('map', {}).get('extra', [])  # roads people added by hand stay when the map is refreshed
        if o.backup:
            for p in json.loads(pathlib.Path(o.backup).read_text(encoding='utf-8')).get('paths', []):
                y, x = p['pts'][0]; b = pack['box']
                if p.get('road') and b[0] < y < b[2] and b[1] < x < b[3] and (e := encode(simplify(p['pts'], 3))) not in extra: extra.append(e)
        pack['map']['extra'] = extra
        houses, pack['near'] = around(pack['box'], pack['lat'], pack['lon'], places)
        write(pack)
        (PACKS / f'{pack["id"]}-3d.json').write_text(json.dumps({'id': pack['id'], 'v': pack['v'], 'house': houses}, separators=(',', ':')), encoding='utf-8', newline='\n')  # own file: only people who open the 3D map load it
    for r in index(): print(f"{r['name']}: {r['n']} places, {r['kb']} KB")


if __name__ == '__main__': main()
