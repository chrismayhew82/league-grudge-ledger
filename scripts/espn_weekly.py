#!/usr/bin/env python3
"""Download every weekly matchup ESPN still holds for a league, all seasons.

usage: python scripts/espn_weekly.py <leagueId> <out.json>
Needs ESPN_S2 / ESPN_SWID. Output: {year: {"teams": {id: name, owner}, "reg": n, "games": [[wk, homeId, homePts, awayId, awayPts, winner, playoffTier]]}}
"""
import json, os, sys, urllib.request, urllib.error

API = 'https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl'


def get(url, cookies):
    req = urllib.request.Request(url, headers={'Cookie': cookies, 'Accept': 'application/json',
                                               'User-Agent': 'Mozilla/5.0 (league-grudge-ledger sync)'})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def season(lid, y, cookies):
    v = 'view=mSettings&view=mTeam&view=mMatchupScore&view=mScoreboard'
    if y >= 2018:
        try:
            return get(f'{API}/seasons/{y}/segments/0/leagues/{lid}?{v}', cookies)
        except urllib.error.HTTPError as e:
            print(f'  {y}: seasons endpoint {e.code}, trying leagueHistory')
    d = get(f'{API}/leagueHistory/{lid}?seasonId={y}&{v}', cookies)
    return d[0] if isinstance(d, list) and d else d


def main():
    lid, out = int(sys.argv[1]), sys.argv[2]
    cookies = f"espn_s2={os.environ['ESPN_S2'].strip()}; SWID={os.environ['ESPN_SWID'].strip()}"
    cur = 2026
    first = get(f'{API}/seasons/{cur}/segments/0/leagues/{lid}?view=mSettings&view=mStatus', cookies)
    prev = sorted(first.get('status', {}).get('previousSeasons', []) or [])
    print('League:', first['settings']['name'], '| previous seasons on ESPN:', prev)
    res = {}
    for y in prev:
        try:
            d = season(lid, y, cookies)
        except Exception as e:
            print(f'  {y}: skipped ({e})'); continue
        teams = {}
        for t in d.get('teams', []):
            o = t.get('primaryOwner') or (t.get('owners') or [''])[0]
            teams[t['id']] = {'name': t.get('name') or f"{t.get('location', '')} {t.get('nickname', '')}".strip(), 'owner': o if isinstance(o, str) else ''}
        games = []
        for m in d.get('schedule', []) or []:
            if not m.get('away'): continue
            h, a = m['home'], m['away']
            games.append([m['matchupPeriodId'], h['teamId'], h.get('totalPoints'), a['teamId'], a.get('totalPoints'), m.get('winner'), m.get('playoffTierType')])
        reg = d.get('settings', {}).get('scheduleSettings', {}).get('matchupPeriodCount')
        res[y] = {'teams': teams, 'reg': reg, 'games': games}
        weeks = sorted({g[0] for g in games})
        print(f'  {y}: {len(teams)} teams, {len(games)} games, weeks {weeks[:1]}..{weeks[-1:]}, reg {reg}, scored {sum(1 for g in games if g[2])}')
    with open(out, 'w') as f:
        json.dump(res, f)


if __name__ == '__main__':
    main()
