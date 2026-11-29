#!/usr/bin/env python3
"""One-off: build a league data file from every season ESPN has for a league.

usage: python scripts/bootstrap_espn.py <leagueId> <out.json>
Needs ESPN_S2 / ESPN_SWID in the environment (same as the sync).
Managers are keyed by the team's primary owner (stable across seasons), named by first name.
"""
import json, os, sys, urllib.request, urllib.error
from collections import Counter

API = 'https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl'


def get(url, cookies):
    req = urllib.request.Request(url, headers={'Cookie': cookies, 'Accept': 'application/json',
                                               'User-Agent': 'Mozilla/5.0 (league-grudge-ledger sync)'})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def season(lid, y, cur, cookies, views):
    v = '&'.join('view=' + x for x in views)
    if y == cur or y >= 2018:
        try:
            return get(f'{API}/seasons/{y}/segments/0/leagues/{lid}?{v}', cookies)
        except urllib.error.HTTPError as e:
            if y == cur: raise
            print(f'  {y}: seasons endpoint {e.code}, trying leagueHistory')
    d = get(f'{API}/leagueHistory/{lid}?seasonId={y}&{v}', cookies)
    return d[0] if isinstance(d, list) and d else d


def main():
    lid, out = int(sys.argv[1]), sys.argv[2]
    cookies = f"espn_s2={os.environ['ESPN_S2'].strip()}; SWID={os.environ['ESPN_SWID'].strip()}"
    cur_year = 2026
    first = season(lid, cur_year, cur_year, cookies, ['mSettings', 'mTeam', 'mStatus'])
    prev = sorted(first.get('status', {}).get('previousSeasons', []) or [], reverse=True)
    print('League:', first['settings']['name'], '| previous seasons:', prev)

    raw = {cur_year: first}
    for y in prev:
        try:
            raw[y] = season(lid, y, cur_year, cookies, ['mSettings', 'mTeam'])
            print(f'  {y}: {len(raw[y].get("teams", []))} teams')
        except Exception as e:  # keep going; old seasons are often patchy
            print(f'  {y}: skipped ({e})')

    # owner id -> display name, from every season's member list
    members = {}
    for d in raw.values():
        for m in d.get('members', []) or []:
            fn, ln = (m.get('firstName') or '').strip(), (m.get('lastName') or '').strip()
            members.setdefault(m['id'], (fn.title(), ln.title(), m.get('displayName') or ''))

    def owner(t):
        o = t.get('primaryOwner') or (t.get('owners') or [None])[0]
        return o if isinstance(o, str) else (o or {}).get('id') if isinstance(o, dict) else None

    firsts = Counter(v[0] for v in members.values() if v[0])
    def mname(oid, t):
        fn, ln, dn = members.get(oid, ('', '', ''))
        if fn:
            return fn + (' ' + ln[:1] if firsts[fn] > 1 and ln else '')
        return dn or latest.get(oid) or (t.get('name') or f"{t.get('location', '')} {t.get('nickname', '')}").strip() or f"Team {t['id']}"

    # owners without a member record: label them by their most recent team name
    latest = {}
    for y in sorted(raw):
        for t in raw[y].get('teams', []):
            o = owner(t)
            if o: latest[o] = (t.get('name') or f"{t.get('location', '')} {t.get('nickname', '')}").strip()

    def key(t):
        o = owner(t)
        if o and o not in members and o in latest: return latest[o]
        return mname(o, t)

    history = []
    for y in sorted(raw, reverse=True):
        if y == cur_year: continue
        d = raw[y]; teams = []
        for t in d.get('teams', []):
            r = (t.get('record') or {}).get('overall') or {}
            if (t.get('name') or '').strip().lower() == 'bye week': continue  # dummy team in odd-sized years
            teams.append({'team': key(t), 'o': owner(t) or '', 'tn': t.get('name') or '', 'w': r.get('wins', 0), 'l': r.get('losses', 0),
                          't': r.get('ties', 0), 'pf': round(r.get('pointsFor', 0), 2), 'pa': round(r.get('pointsAgainst', 0), 2),
                          'finish': t.get('rankCalculatedFinal') or t.get('finalStandingsPosition') or t.get('playoffSeed') or 0})
        if teams and any(x['w'] + x['l'] for x in teams):
            for x in teams:
                if not x['t']: x.pop('t')
            teams.sort(key=lambda x: (-(x['w'] + x.get('t', 0) / 2), -x['pf']))  # regular-season ladder order
            history.append({'year': y, 'teams': teams})

    # current season: completed regular-season games
    reg = first['settings']['scheduleSettings']['matchupPeriodCount']
    tm = {t['id']: key(t) for t in first['teams']}
    sb = get(f'{API}/seasons/{cur_year}/segments/0/leagues/{lid}?view=mMatchupScore&view=mScoreboard', cookies)
    games = []
    for m in sb.get('schedule', []):
        if not m.get('away') or m.get('winner') in ('UNDECIDED', None) or m['matchupPeriodId'] > reg: continue
        h, a = m['home']['teamId'], m['away']['teamId']
        g = {'id': f"espn{m['matchupPeriodId']}_{h}_{a}", 'wk': m['matchupPeriodId'], 'a': tm[h],
             'as': round(m['home'].get('totalPoints', 0), 2), 'b': tm[a], 'bs': round(m['away'].get('totalPoints', 0), 2)}
        if g['as'] == g['bs']:
            w = {'HOME': g['a'], 'AWAY': g['b']}.get(m.get('winner'))
            if w: g['w'] = w
        games.append(g)
    games.sort(key=lambda g: (g['wk'], g['id']))

    S = {'league': first['settings']['name'],
         'espn': {'leagueId': lid, 'teams': {str(k): v for k, v in tm.items()}},
         'current': {'year': cur_year, 'baseline': {v: {'w': 0, 'l': 0, 'pf': 0, 'pa': 0} for v in tm.values()},
                     'baselineWeek': 0, 'games': games},
         'history': history, 'updated': ''}
    os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
    with open(out, 'w') as f: json.dump(S, f, indent=1); f.write('\n')
    print('Managers now:', sorted(tm.values()))
    print('Seasons saved:', [h['year'] for h in history], '| current games:', len(games), '| reg weeks:', reg)
    for h in history:
        print(h['year'], [(x['team'], x['o'][1:9], x['tn'], f"{x['w']}-{x['l']}", x['finish']) for x in sorted(h['teams'], key=lambda x: x['finish'])])


if __name__ == '__main__':
    main()
