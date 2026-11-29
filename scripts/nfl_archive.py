#!/usr/bin/env python3
"""Recover old NFL.com fantasy matchups from the Automated Insights recap archive.

usage:
  python scripts/nfl_archive.py probe <leagueId>             # which seasons exist
  python scripts/nfl_archive.py fetch <leagueId> <out.json> [years]   # download every matchup found
URL: https://nfl-fantasy.automatedinsights.com/content-prod/YEAR/weekWEEK/recap/HASH/LEAGUE/LO-HI.json.gzip
HASH = first 4 chars of md5(leagueId).
"""
import gzip, hashlib, json, sys, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

BASE = 'https://nfl-fantasy.automatedinsights.com/content-prod'


def url(lid, y, w, a, b):
    h = hashlib.md5(str(lid).encode()).hexdigest()[:4]
    lo, hi = sorted((a, b))
    return f'{BASE}/{y}/week{w}/recap/{h}/{lid}/{lo}-{hi}.json.gzip'


def get(u):
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (league-history recovery)'})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            raw = r.read()
        while raw[:2] == b'\x1f\x8b':
            raw = gzip.decompress(raw)
        txt = raw.decode('utf-8', 'replace').strip()
        if not txt.startswith('{') and '(' in txt:  # JSONP: YUI.Env.onRecapLoaded( {...} );
            txt = txt[txt.index('(') + 1:txt.rindex(')')]
        try:
            return 200, json.loads(txt)
        except ValueError:
            return 'nonjson:' + repr(raw[:120]), None
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:  # network / parse
        return str(e)[:60], None


def probe(lid):
    # week 1, team 1 against everyone: a season exists if any of these answer
    jobs = [(y, b) for y in range(2005, 2022) for b in range(2, 15)]
    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(lambda j: (j, get(url(lid, j[0], 1, 1, j[1]))), jobs))
    by = {}
    for (y, b), (code, data) in res:
        by.setdefault(y, []).append((b, code))
        if code == 200 and not by.get(('sample', y)):
            by[('sample', y)] = True
            print(f'--- sample {y} 1-{b}:', json.dumps(data)[:1500])
    for (y, b), (code, data) in res:
        if str(code).startswith('nonjson') and not by.get(('nj', y)):
            by[('nj', y)] = True; print('nonjson', y, b, code)
    c, d = get(url(1936810, 2023, 1, 3, 7)); print('control 1936810 2023 w1 3-7:', c, json.dumps(d)[:300] if d else '')
    for y in range(2005, 2022):
        hits = [b for b, c in by[y] if c == 200]
        codes = sorted({str(c)[:12] for b, c in by[y]})
        print(y, 'hits(1 vs):', hits, 'codes:', codes)


def fetch(lid, out, years):
    jobs = [(y, w, a, b) for y in years for w in range(1, 18) for a in range(1, 15) for b in range(a + 1, 15)]
    with ThreadPoolExecutor(24) as ex:
        res = list(ex.map(lambda j: (j, get(url(lid, *j))), jobs))
    found = [{'year': y, 'week': w, 'lo': a, 'hi': b, 'data': d} for (y, w, a, b), (c, d) in res if c == 200]
    print('matchups found:', len(found))
    with open(out, 'w') as f:
        json.dump(found, f)


if __name__ == '__main__':
    cmd, lid = sys.argv[1], int(sys.argv[2])
    if cmd == 'probe':
        probe(lid)
    else:
        yrs = [int(x) for x in sys.argv[4].split(',')] if len(sys.argv) > 4 and sys.argv[4] else list(range(2005, 2022))
        fetch(lid, sys.argv[3], yrs)
