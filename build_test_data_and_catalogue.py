"""
Builds:
  1. Synthetic_Test_Data_FY27.xlsx   (6 monthly extracts + baseline + budget + register + decisions + expected results)
  2. synthetic_extracts/*.xlsx        (same extracts as separate files, for ingestion testing)
  3. Forecast_Rule_Catalogue.xlsx     (workshop rule catalogue with live parameter values)

The expected results are produced by a small reference implementation of the rules in
Monthly_Forecast_Automation_Process_and_Business_Rules.md (v0.7), run over the generated data.
"""
import os, sys
from collections import defaultdict
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else "."
EXTRACT_DIR = os.path.join(OUT_DIR, "synthetic_extracts")
os.makedirs(EXTRACT_DIR, exist_ok=True)

# ----------------------------------------------------------------------------------------------
# Calendar
# ----------------------------------------------------------------------------------------------
MN = ['Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec', 'Jan', 'Feb', 'Mar']
MH = [f"{m}-{'26' if i < 9 else '27'}" for i, m in enumerate(MN)]
IDX = {m: i for i, m in enumerate(MN)}
CYCLES = [('Jul', 3), ('Aug', 4), ('Sep', 5), ('Oct', 6), ('Nov', 7), ('Dec', 8)]
CN = [c for c, _ in CYCLES]
M0 = dict(CYCLES)
CID = {c: f"FY27-M{M0[c] + 1:02d}" for c in CN}
Q4 = (9, 10, 11)

PAR = dict(MAT_ABS=25000, MAT_PCT=0.10, MAT_ABS_PRJ=100000, PCT_FLOOR=5000, BUD_WARN=0.90,
           HALF=0.5, LARGE_DROP=2, TOO_BIG=4, SLIP_TOL=0.05, SLIP_STREAK=2, CREEP_WINDOW=4, CREEP_MIN=3,
           Q4_SHARE=0.40, Q4_RISE=0.20, CAP_TOL=0.05, DEC_TOL=0.05, DUP_TOL=0.02, CONV_TOL=0.20,
           UNST_SLIP=0.30, UNST_VOL=0.50, P01=0.05, P02=0.25, P03=0.10)


def v(**kw):
    x = [0] * 12
    for k, val in kw.items():
        x[IDX[k]] = val
    return x


def every(vec):
    return {c: list(vec) for c in CN}


def span(vec, cycles):
    return {c: list(vec) for c in cycles}


J5 = ['Jul', 'Aug', 'Sep', 'Oct', 'Nov']

# ----------------------------------------------------------------------------------------------
# Master data
# ----------------------------------------------------------------------------------------------
REGISTER = {  # project -> (name, manager, email, class)
    'PRJ-100': ('Data Platform Modernisation', 'Project Manager A', 'pm.a@example.com', 'D'),
    'PRJ-200': ('IT Operations Support', 'Project Manager B', 'pm.b@example.com', 'B'),
    'PRJ-300': ('Marketing Campaigns', 'Project Manager C', 'pm.c@example.com', 'C'),
    'PRJ-400': ('Regulatory Reporting', 'Project Manager B', 'pm.b@example.com', 'A'),
    'PRJ-500': ('Advisory Services', 'Project Manager D', 'pm.d@example.com', 'C'),
    # PRJ-600 deliberately missing (tests DQ-03 and DQ-11 / R-03)
}
PMO = 'pmo@example.com'

# ----------------------------------------------------------------------------------------------
# Demand scenarios.  vals[cycle] = 12-month vector as entered in the source, or None if absent
# ----------------------------------------------------------------------------------------------
DEM, PURPOSE = {}, {}


def add(did, proj, vals, purpose, keep_past=(), no_conv=(), projs=None):
    DEM[did] = dict(proj={c: (projs or {}).get(c, proj) for c in CN},
                    vals={c: vals.get(c) for c in CN}, keep_past=set(keep_past), no_conv=set(no_conv))
    PURPOSE[did] = purpose


add('D-1001', 'PRJ-100', every([80000] * 12), 'Control: steady 80k/month. Each month the lapsed month converts to spend. Expect OK')
add('D-1002', 'PRJ-100', {'Dec': v(Jan=40000, Feb=40000)}, 'New demand 80k → R-01')
add('D-1003', 'PRJ-100', {**span(v(Dec=30000, Jan=30000, Feb=30000), J5), 'Dec': v(Dec=30000, Jan=60000, Feb=60000)},
    'Material increase +60k → R-02 (back-loading rise only 13 pp, so R-21 must NOT fire)')
add('D-1004', 'PRJ-100', {**span(v(Nov=40000, Dec=20000, Jan=20000), J5), 'Dec': v(Dec=60000, Jan=20000)},
    'Lapsed Nov 40k slipped into Dec. Must be Re-phased (slipped), NOT an increase (§4.7). Expect OK')
add('D-1005', 'PRJ-100', {**span(v(Oct=50000), ['Jul', 'Aug', 'Sep', 'Oct']), 'Nov': v(Nov=50000), 'Dec': v(Dec=50000)},
    'Slipped one month in Nov and again in Dec → R-20 serial slippage')
add('D-1006', 'PRJ-100', {**span(v(Feb=30000, Mar=30000), J5), 'Dec': v(Dec=30000, Jan=30000)},
    'Pulled forward 60k from Feb/Mar to Dec/Jan → R-06')
add('D-1007', 'PRJ-100', {c: v(Mar=100000 + 10000 * i) for i, c in enumerate(CN)},
    '+10k every month (each below materiality) → R-07 creeping increase')
add('D-1008', 'PRJ-100', every(v(Jan=35000, Feb=35000)), 'Same months and values as D-1009 → R-12 possible duplicate')
add('D-1009', 'PRJ-100', every(v(Jan=35000, Feb=35000)), 'Same months and values as D-1008 → R-12 possible duplicate')
add('D-1010', 'PRJ-100', {**span(v(Dec=60000), J5), 'Dec': v()},
    'Zeroed 60k, matched by new PRJ-100 spend → converted; R-28 must NOT fire')
add('D-1012', 'PRJ-100', every(v(Feb=30000)), 'Moved from PRJ-100 to PRJ-200 → DQ-12 flag', projs={'Dec': 'PRJ-200'})
add('D-1013', 'PRJ-100', {'Dec': v(Mar=10000)}, 'New demand below materiality (10k) → OK')
add('D-2001', 'PRJ-200', every([30000] * 12), 'Control: steady 30k/month. Expect OK')
add('D-2002', 'PRJ-200', {**span(v(Dec=60000, Jan=20000), J5), 'Dec': v(Mar=80000)},
    'Everything moved into Mar: last-quarter share 25% → 100% → R-21 back-loading')
add('D-2003', 'PRJ-200', {**span(v(Nov=40000), ['Jul', 'Aug', 'Sep', 'Oct']), 'Nov': v(), 'Dec': v(Feb=40000)},
    'Zeroed (converted) in Nov, back with 40k in Dec → R-15 reactivated')
add('D-2004', 'PRJ-200', {'Nov': v(Dec=45000), 'Dec': v(Jan=45000)},
    'Deferred in Nov with review month Feb-27; source now shows Jan → R-13 and R-14')
add('D-2005', 'PRJ-200', {**span(v(Jan=50000), ['Jul', 'Aug', 'Sep', 'Oct']), 'Nov': v(Jan=80000), 'Dec': v(Jan=80000)},
    'Held at 50k in Nov (no reply); source still shows 80k → R-14 only (decided value used for other rules)')
for did, mon, base in [('D-2006', 'Jan', 100000), ('D-2007', 'Feb', 90000), ('D-2008', 'Mar', 80000),
                       ('D-2009', 'Jan', 70000), ('D-2010', 'Feb', 60000)]:
    add(did, 'PRJ-200', {**span(v(**{mon: base}), J5), 'Dec': v(**{mon: base + 22000})},
        '+22k (below materiality); 5 such increases in PRJ-200 total 110k → R-05 project aggregate drift')
add('D-2011', 'PRJ-200', {c: v(Nov=15000, Jan=20000) for c in CN},
    'Dec extract still shows 15k in closed month Nov → DQ-05 flag (value ignored)', keep_past={'Dec'})
add('D-2012', 'PRJ-200', {**span(v(Jan=18000), J5), 'Dec': v(Jan=18000, Feb=-5000)},
    'Negative value −5k in Feb → DQ-06 flag', no_conv={'Dec'})
add('D-2013', 'PRJ-200', {**span(v(Jan=30000, Feb=30000), J5), 'Dec': None},
    'Row missing from Dec extract (not zero) → DQ-08 flag')
add('D-2014', 'PRJ-200', {**span(v(Dec=40000, Jan=40000), J5), 'Dec': v()},
    'Zeroed 80k with no matching spend (cancelled) → R-28 unexplained reduction', no_conv={'Dec'})
add('D-7001', 'PRJ-200', every(v(Mar=10000)), 'Appears twice in Dec extract → DQ-02, both rows blocked')
add('D-3001', 'PRJ-300', {**span(v(Jan=50000, Feb=50000), J5), 'Dec': v(Jan=80000, Feb=80000)},
    '+60k in a Class C project that goes over budget → R-02, R-08, R-30, R-31')
add('D-3002', 'PRJ-300', every(v(Mar=50000)), 'Unchanged. Not blamed for the breach, but picked by the proposed deferral list')
add('D-4001', 'PRJ-400', {**span(v(Feb=20000), J5), 'Dec': v(Feb=35000)},
    '+15k (below materiality) in a project at 94% of budget → R-31')
add('D-4002', 'PRJ-400', {**span(v(Jan=20000, Feb=20000), ['Jul', 'Aug', 'Sep']), 'Oct': v(Jan=50000, Feb=50000),
                          'Nov': v(Jan=50000, Feb=50000), 'Dec': v(Jan=55000, Feb=55000)},
    'Approved with cap 100k in Oct; now 110k → R-24 approved cap exceeded')
add('D-5001', 'PRJ-500', {'Jul': v(Feb=60000), 'Aug': v(Oct=60000), 'Sep': v(Mar=60000), 'Oct': v(Dec=60000),
                          'Nov': v(Mar=60000), 'Dec': v(Jan=60000)},
    'Moves every month (manager volatility > 50%) and pulled forward in Dec → R-26, R-06')
add('D-5002', 'PRJ-500', every(v(Mar=30000)), 'Unchanged. Picked by the J-01 proposed deferral list')
add('D-6001', 'PRJ-600', every(v(Feb=30000)), 'Project not in register or budget file → DQ-03 (triage), DQ-11, R-03')

EXTRA_ROWS = {'Dec': [('Demand', '', 'PRJ-200', v(Jan=10000), 'Blank Demand No → DQ-01, row blocked'),
                      ('Demand', 'D-7001', 'PRJ-200', v(Mar=10000), 'Second copy → DQ-02'),
                      ('Forecast', 'D-7002', 'PRJ-200', v(Jan=5000), 'Unknown row type "Forecast" → DQ-09, row blocked')]}
EXTRA_SPEND = {('Dec', 'PRJ-500'): v(Dec=60000)}  # spend that never went through demand → J-02

DECISIONS = [
    dict(cycle='Oct', id='D-4002', decision='KEEP', reason='Regulatory; PO raised (ref PO-88123)',
         detail='Approved cap 100,000 for remaining FY demand', cap=100000, decided=None, review=None),
    dict(cycle='Nov', id='D-2004', decision='DEFER (in-year)', reason='Confidence Low; PO not started',
         detail='Review month Feb-27. Source to show 45,000 in Feb-27', cap=None, decided=v(Feb=45000), review='Feb'),
    dict(cycle='Nov', id='D-2005', decision='HOLD at baseline (no reply, T+5 default)', reason='No reply',
         detail='Keep 50,000 in Jan-27; increase of 30,000 to pipeline (Awaiting justification)',
         cap=None, decided=v(Jan=50000), review=None),
]

# ----------------------------------------------------------------------------------------------
# Raw extracts (demand rows)
# ----------------------------------------------------------------------------------------------
raw_dem = {c: [] for c in CN}   # (type, id, proj, vec, note)
for did, d in DEM.items():
    for c in CN:
        val = d['vals'][c]
        if val is None:
            continue
        vec = [val[i] if (i >= M0[c] or c in d['keep_past']) else 0 for i in range(12)]
        raw_dem[c].append(('Demand', did, d['proj'][c], vec, ''))
for c, rows in EXTRA_ROWS.items():
    for r in rows:
        raw_dem[c].append(r)


def mask(vec, m0):
    return [vec[i] if i >= m0 else 0 for i in range(12)]


def ingest(rows, m0):
    """Returns valid demand map id -> (proj, vec masked) and DQ list."""
    dq, valid = defaultdict(list), {}
    ids = defaultdict(int)
    for t, did, proj, vec, _ in rows:
        if t == 'Demand' and did:
            ids[did] += 1
    blocked = []
    for t, did, proj, vec, _ in rows:
        if t not in ('Demand', 'Spend'):
            blocked.append((did, proj, 'DQ-09'))
            continue
        if t != 'Demand':
            continue
        if not did:
            blocked.append(('(blank)', proj, 'DQ-01'))
            continue
        if ids[did] > 1:
            blocked.append((did, proj, 'DQ-02'))
            continue
        if any(vec[i] != 0 for i in range(m0)):
            dq[did].append('DQ-05')
        if any(x < 0 for x in vec):
            dq[did].append('DQ-06')
        valid[did] = (proj, mask(vec, m0))
    return valid, dq, blocked


INPUT, PUB, DQ, BLOCKED = {}, {}, {}, {}
for c in CN:
    valid, dq, blocked = ingest(raw_dem[c], M0[c])
    # apply overlays from decisions made in earlier cycles (still active)
    for dec in DECISIONS:
        if dec['decided'] and CN.index(dec['cycle']) < CN.index(c) and dec['id'] in valid:
            valid[dec['id']] = (valid[dec['id']][0], mask(dec['decided'], M0[c]))
    INPUT[c], DQ[c], BLOCKED[c] = valid, dq, blocked
    pub = dict(valid)
    for dec in DECISIONS:
        if dec['decided'] and dec['cycle'] == c and dec['id'] in pub:
            pub[dec['id']] = (pub[dec['id']][0], mask(dec['decided'], M0[c]))
    PUB[c] = pub


# ----------------------------------------------------------------------------------------------
# Variance metrics (§4.7, §6.2)
# ----------------------------------------------------------------------------------------------
def material(d, base):
    return abs(d) >= PAR['MAT_ABS'] and abs(d) / max(abs(base), PAR['PCT_FLOOR']) >= PAR['MAT_PCT']


def metrics(pv, cv, m0):
    rc = sum(cv[m0:])
    q4c = sum(cv[i] for i in Q4)
    if pv is None:
        return dict(type='New', REM_p=None, LAP=None, REM_c=rc, raw=None, dFY=rc, lap_sl=0, sumabs=rc,
                    dir='', slipped=False, slip_value=0, moved=0, released=0, q4c=q4c, q4p=None)
    rp, lap = sum(pv[m0:]), pv[m0 - 1]
    raw = rc - rp
    if raw <= 0:
        dfy, lap_sl = raw, 0
    elif raw <= lap * (1 + PAR['SLIP_TOL']):
        dfy, lap_sl = 0, raw
    else:
        dfy, lap_sl = raw - lap, lap
    sumabs = sum(abs(cv[m] - pv[m]) for m in range(m0, 12))

    def wam(x):
        s = sum(x[m] for m in range(m0, 12))
        return sum(m * x[m] for m in range(m0, 12)) / s if s > 0 else None

    if rc == 0 and rp > 0:
        t = 'Zeroed'
    elif rc == 0 and rp == 0 and lap > 0:
        t = 'Completed'
    elif rp == 0 and lap == 0 and rc > 0:
        t = 'Reactivated'
    elif material(dfy, rp) and dfy > 0:
        t = 'Increased'
    elif material(raw, rp) and raw < 0:
        t = 'Decreased'
    elif material(sumabs, rp) or lap_sl > 0:
        t = 'Re-phased'
    elif sumabs > 0:
        t = 'Minor change'
    else:
        t = 'Unchanged'
    direction = ''
    if t == 'Re-phased':
        if lap_sl > 0:
            direction = 'Slipped'
        else:
            wp, wc = wam(pv), wam(cv)
            direction = 'Slipped' if (wp is not None and wc is not None and wc > wp) else 'Pulled forward'
    slipped = lap_sl > 0 or (t == 'Re-phased' and direction == 'Slipped')
    slip_value = lap_sl if lap_sl > 0 else (sumabs / 2 if slipped else 0)
    if t == 'Reactivated':
        dfy = rc
    return dict(type=t, REM_p=rp, LAP=lap, REM_c=rc, raw=raw, dFY=dfy, lap_sl=lap_sl, sumabs=sumabs, dir=direction,
                slipped=slipped, slip_value=slip_value, moved=sumabs / 2, released=max(0, rp + lap - rc),
                q4c=q4c, q4p=sum(pv[i] for i in Q4))


HIST = defaultdict(dict)  # did -> cycle -> metrics (transitions Aug..Dec)
for k in range(1, len(CN)):
    c, p = CN[k], CN[k - 1]
    for did, (proj, cv) in INPUT[c].items():
        pv = PUB[p].get(did, (None, None))[1]
        m = metrics(pv, cv, M0[c])
        m['proj'] = proj
        HIST[did][c] = m

# ----------------------------------------------------------------------------------------------
# Spend rows: base + conversions (released demand that turned into spend) + extra
# ----------------------------------------------------------------------------------------------
conv = defaultdict(lambda: [0] * 12)   # (cycle, proj) -> vec
for k in range(1, len(CN)):
    c, p = CN[k], CN[k - 1]
    for did, (proj, cv) in INPUT[c].items():
        m = HIST[did][c]
        if m['type'] == 'New' or c in DEM.get(did, {}).get('no_conv', set()) or m['released'] <= 0:
            continue
        pv = PUB[p][did][1]
        rel = m['released']
        lap_part = min(rel, m['LAP'])
        conv[(c, proj)][M0[c] - 1] += lap_part
        rest = rel - lap_part
        if rest > 0:
            dec = {i: pv[i] - cv[i] for i in range(M0[c], 12) if pv[i] > cv[i]}
            tot = sum(dec.values())
            for i, amt in dec.items():
                conv[(c, proj)][i] += round(rest * amt / tot)

PROJECTS = ['PRJ-100', 'PRJ-200', 'PRJ-300', 'PRJ-400', 'PRJ-500', 'PRJ-600']


def dec_demand(proj):
    return sum(sum(vec[M0['Dec']:]) for pid, (pr, vec) in INPUT['Dec'].items() if pr == proj)


def conv_total(proj, upto='Dec'):
    return sum(sum(conv[(c, proj)]) for c in CN[:CN.index(upto) + 1])


BASE_TARGET = {'PRJ-300': 540000, 'PRJ-400': 395000, 'PRJ-500': 340000}   # target Dec consumption
BASE_FIXED = {'PRJ-100': 1500000, 'PRJ-200': 900000, 'PRJ-600': 0}
BASE = {}
for pr in PROJECTS:
    if pr in BASE_FIXED:
        BASE[pr] = BASE_FIXED[pr]
    else:
        extra = sum(sum(vec) for (c, p2), vec in EXTRA_SPEND.items() if p2 == pr and c == 'Dec')
        BASE[pr] = BASE_TARGET[pr] - dec_demand(pr) - conv_total(pr) - extra


def base_vec(total):
    third = (total // 3000) * 1000
    return v(Apr=total - 2 * third, May=third, Jun=third)


spend_rows = {c: [] for c in CN}
for c in CN:
    for pr in PROJECTS:
        if BASE[pr] > 0:
            spend_rows[c].append(('Spend', '', pr, base_vec(BASE[pr]), 'Spend before Jul'))
        for c2 in CN[:CN.index(c) + 1]:
            if sum(conv[(c2, pr)]) > 0:
                spend_rows[c].append(('Spend', '', pr, list(conv[(c2, pr)]), f'Converted demand ({CID[c2]})'))
        for (c2, p2), vec in EXTRA_SPEND.items():
            if p2 == pr and CN.index(c2) <= CN.index(c):
                spend_rows[c].append(('Spend', '', pr, list(vec), 'Spend with no demand'))


def spend_total(c, proj):
    return sum(sum(r[3]) for r in spend_rows[c] if r[2] == proj)


def cons(proj):
    return spend_total('Dec', proj) + dec_demand(proj)


BUDGET = {'PRJ-300': 500000, 'PRJ-400': 420000, 'PRJ-500': 300000}
for pr in ('PRJ-100', 'PRJ-200'):
    BUDGET[pr] = int(((cons(pr) / 0.75) // 100000 + 1) * 100000)

# ----------------------------------------------------------------------------------------------
# December rule run (the test oracle)
# ----------------------------------------------------------------------------------------------
C = 'Dec'
m0 = M0[C]
mgr_of = {p: REGISTER[p][1] for p in REGISTER}
cls_of = {p: REGISTER[p][3] for p in REGISTER}
caps = {d['id']: d['cap'] for d in DECISIONS if d['cap']}

# stability per manager over the transitions available (Aug..Dec)
stab = defaultdict(lambda: dict(slip=0.0, absd=0.0, remp=0.0, n=0))
trans = CN[1:]
for t in trans:
    seen = set()
    for did, h in HIST.items():
        if t not in h or h[t]['type'] == 'New':
            continue
        mg = mgr_of.get(h[t]['proj'])
        if not mg:
            continue
        s = stab[mg]
        s['slip'] += h[t]['slip_value']
        s['absd'] += h[t]['sumabs']
        s['remp'] += h[t]['REM_p']
        seen.add(mg)
    for mg in seen:
        stab[mg]['n'] += 1
STAB = {}
for mg, s in stab.items():
    avg = s['remp'] / s['n'] if s['n'] else 0
    STAB[mg] = dict(slip_rate=s['slip'] / avg if avg else 0, volatility=s['absd'] / s['remp'] if s['remp'] else 0)

cur = {did: HIST[did][C] for did in INPUT[C]}
proj_of = {did: INPUT[C][did][0] for did in INPUT[C]}

# project position
POS = {}
for pr in PROJECTS:
    S = spend_total(C, pr)
    D = dec_demand(pr)
    bud = BUDGET.get(pr)
    rel = sum(cur[d]['released'] for d in cur if proj_of[d] == pr and cur[d]['type'] != 'New'
              and cur[d]['released'] > 0)
    added = S - spend_total('Nov', pr)
    POS[pr] = dict(S=S, D=D, CONS=S + D, BUD=bud, HR=(bud - S - D) if bud else None,
                   UTIL=(S + D) / bud if bud else None, released=rel, added=added)

RULES = defaultdict(list)
FLAGS = defaultdict(list)
for did, m in cur.items():
    pr = proj_of[did]
    FLAGS[did] += DQ[C].get(did, [])
    if pr not in REGISTER:
        FLAGS[did].append('DQ-03')
    if pr not in BUDGET:
        FLAGS[did].append('DQ-11')
    prev_proj = PUB['Nov'].get(did, (None,))[0]
    if prev_proj and prev_proj != pr:
        FLAGS[did].append('DQ-12')

for did in PUB['Nov']:
    if did not in INPUT[C] and sum(PUB['Nov'][did][1][m0:]) >= PAR['MAT_ABS'] \
            and did not in {b[0] for b in BLOCKED[C]}:
        FLAGS[did].append('DQ-08')

# R-05 small increases per project
small = defaultdict(float)
for did, m in cur.items():
    if 0 < m['dFY'] < PAR['MAT_ABS'] and m['type'] not in ('New', 'Reactivated'):
        small[proj_of[did]] += m['dFY']

for did, m in cur.items():
    pr = proj_of[did]
    pos = POS[pr]
    add_ = m['dFY'] > 0 or m['type'] in ('New', 'Reactivated')
    if m['type'] == 'New' and m['REM_c'] >= PAR['MAT_ABS']:
        RULES[did].append('R-01')
    if m['type'] == 'Increased':
        RULES[did].append('R-02')
    if small[pr] >= PAR['MAT_ABS_PRJ'] and 0 < m['dFY'] < PAR['MAT_ABS'] and m['type'] not in ('New', 'Reactivated'):
        RULES[did].append('R-05')
    if m['type'] == 'Re-phased' and m['dir'] == 'Pulled forward' and m['moved'] >= PAR['MAT_ABS']:
        RULES[did].append('R-06')
    window = [HIST[did][t] for t in CN[-PAR['CREEP_WINDOW']:] if t in HIST[did]]
    if sum(1 for h in window if h['dFY'] > 0 and h['type'] != 'New') >= PAR['CREEP_MIN'] and \
            sum(h['dFY'] for h in window if h['type'] != 'New') >= PAR['MAT_ABS']:
        RULES[did].append('R-07')
    if cls_of.get(pr) == 'C' and m['dFY'] >= PAR['MAT_ABS'] * PAR['HALF'] and m['type'] != 'New':
        RULES[did].append('R-08')
    if m['type'] == 'New' and m0 >= 9:
        RULES[did].append('R-10')
    cvec = INPUT[C][did][1]
    nz = [i for i in range(12) if cvec[i] != 0]
    if nz:
        for o, (opr, ovec) in INPUT[C].items():
            if o == did or opr != pr:
                continue
            onz = [i for i in range(12) if ovec[i] != 0]
            if onz == nz and all(abs(cvec[i] - ovec[i]) <= PAR['DUP_TOL'] * abs(ovec[i]) for i in nz):
                RULES[did].append('R-12')
                break
    rawvec = next(r[3] for r in raw_dem[C] if r[1] == did and r[0] == 'Demand')
    for dec in DECISIONS:
        if dec['id'] != did:
            continue
        if dec['review'] and any(rawvec[i] != 0 for i in range(m0, IDX[dec['review']])):
            RULES[did].append('R-13')
        if dec['decided']:
            dv = mask(dec['decided'], m0)
            rv = mask(rawvec, m0)
            if sum(abs(rv[i] - dv[i]) for i in range(12)) > PAR['DEC_TOL'] * sum(dv):
                RULES[did].append('R-14')
    if m['type'] == 'Reactivated' and m['REM_c'] >= PAR['MAT_ABS']:
        RULES[did].append('R-15')
    drop = (m['REM_p'] or 0) - m['REM_c']
    unexplained = pos['added'] < pos['released'] and \
        (pos['released'] - pos['added']) > max(PAR['CONV_TOL'] * pos['released'], PAR['MAT_ABS'])
    if m['type'] != 'New' and drop >= PAR['LARGE_DROP'] * PAR['MAT_ABS'] and unexplained:
        RULES[did].append('R-28')
    if pos['UTIL'] is not None and pos['UTIL'] >= PAR['BUD_WARN'] and \
            (m['dFY'] >= PAR['MAT_ABS'] * PAR['HALF'] or m['type'] in ('New', 'Reactivated')):
        RULES[did].append('R-31')
    if not pos['BUD'] and m['REM_c'] > 0:
        RULES[did].append('R-03')
    if pos['BUD'] and pos['CONS'] > pos['BUD'] and add_:
        RULES[did].append('R-30')
    streak = 0
    for t in reversed(CN[1:]):
        if t in HIST[did] and HIST[did][t]['slipped']:
            streak += 1
        else:
            break
    if streak >= PAR['SLIP_STREAK']:
        RULES[did].append('R-20')
    if m['type'] != 'New' and m0 < 9 and m['REM_c'] > 0 and m['REM_p']:
        sc, sp = m['q4c'] / m['REM_c'], m['q4p'] / m['REM_p']
        if sc >= PAR['Q4_SHARE'] and sc - sp >= PAR['Q4_RISE'] and m['q4c'] - m['q4p'] >= PAR['MAT_ABS']:
            RULES[did].append('R-21')
    if did in caps and m['REM_c'] > caps[did] * (1 + PAR['CAP_TOL']):
        RULES[did].append('R-24')
    mg = mgr_of.get(pr)
    if mg and m['sumabs'] > 0 and m['REM_c'] >= PAR['MAT_ABS'] and \
            (STAB[mg]['slip_rate'] > PAR['UNST_SLIP'] or STAB[mg]['volatility'] > PAR['UNST_VOL']):
        RULES[did].append('R-26')

AT_RISK = {'R-03', 'R-30', 'R-20', 'R-21', 'R-24', 'R-26'}


def status(did):
    r = RULES[did]
    if any(x in AT_RISK for x in r):
        return 'AT RISK'
    if r:
        return 'NEEDS JUSTIFICATION'
    return 'OK'


# project alerts + proposed deferral lists
ALERTS = defaultdict(list)
PROPOSAL = {}
for pr, pos in POS.items():
    if pos['BUD'] and pos['CONS'] > pos['BUD']:
        adders = [d for d in cur if proj_of[d] == pr and (cur[d]['dFY'] > 0 or cur[d]['type'] in ('New', 'Reactivated'))]
        if not adders:
            ALERTS[pr].append('J-01')
        excess = pos['CONS'] - pos['BUD']
        cands = [d for d in cur if proj_of[d] == pr and cls_of.get(pr) != 'A' and d not in caps and cur[d]['REM_c'] > 0]

        def key(d):
            first = 0 if 'R-20' in RULES[d] else 1
            last_month = max(i for i in range(12) if INPUT[C][d][1][i] != 0)
            return (first, -last_month)
        cands.sort(key=key)
        plan, need = [], excess
        for d in cands:
            if need <= 0:
                break
            take = min(need, cur[d]['REM_c'])
            plan.append((d, take, cur[d]['REM_c']))
            need -= take
        PROPOSAL[pr] = (excess, plan)
    if pos['added'] - pos['released'] >= PAR['MAT_ABS']:
        ALERTS[pr].append('J-02')

tot_dfy = sum(m['dFY'] for m in cur.values())
tot_remp = sum(m['REM_p'] or 0 for m in cur.values())
n_rows = len(cur) + len(BLOCKED[C])
n_flag = sum(1 for d in cur if status(d) != 'OK') + len(BLOCKED[C])
q4c = sum(m['q4c'] for m in cur.values())
remc = sum(m['REM_c'] for m in cur.values())
q4p = sum(m['q4p'] or 0 for m in cur.values())
P_ALERTS = [
    ('P-01', 'Portfolio growth', f"Σ ΔFY {tot_dfy:,.0f} = {tot_dfy / tot_remp:.1%} of Σ REM_p {tot_remp:,.0f}",
     'Fires' if tot_dfy / tot_remp >= PAR['P01'] else 'Does not fire'),
    ('P-02', 'Flag overload', f"{n_flag} of {n_rows} demand rows flagged = {n_flag / n_rows:.0%}",
     'Fires (expected: the test set is deliberately dense)' if n_flag / n_rows > PAR['P02'] else 'Does not fire'),
    ('P-03', 'Year-end bunching', f"Last-quarter share {q4c / remc:.1%} now vs {q4p / tot_remp:.1%} at baseline "
                                  f"(+{(q4c / remc - q4p / tot_remp) * 100:.1f} pp)",
     'Fires' if q4c / remc - q4p / tot_remp >= PAR['P03'] else 'Does not fire'),
    ('P-04', 'Budget summary',
     f"{sum(1 for p in POS.values() if p['UTIL'] and p['UTIL'] >= PAR['BUD_WARN'])} projects ≥ 90%; "
     f"{sum(1 for p in POS.values() if p['UTIL'] and p['UTIL'] > 1)} projects > 100% "
     f"(total over: {sum(p['CONS'] - p['BUD'] for p in POS.values() if p['UTIL'] and p['UTIL'] > 1):,.0f})",
     'Always reported'),
]

# ----------------------------------------------------------------------------------------------
# Console summary (used to sanity-check the oracle)
# ----------------------------------------------------------------------------------------------
print("Manager stability:", {k: {a: round(b, 3) for a, b in s.items()} for k, s in STAB.items()})
for pr, pos in POS.items():
    print(pr, {k: (round(x, 3) if isinstance(x, float) else x) for k, x in pos.items()}, ALERTS.get(pr), PROPOSAL.get(pr))
for did in sorted(cur):
    m = cur[did]
    print(f"{did} {proj_of[did]} {m['type']:<13}{m['dir']:<15} REMp={m['REM_p']} LAP={m['LAP']} REMc={m['REM_c']} "
          f"dFY={m['dFY']} rules={RULES[did]} flags={FLAGS[did]} -> {status(did)}")
print("Blocked:", BLOCKED[C])
print("Missing rows:", [d for d in FLAGS if 'DQ-08' in FLAGS[d]])
for p in P_ALERTS:
    print(p)

# ----------------------------------------------------------------------------------------------
# Styling helpers
# ----------------------------------------------------------------------------------------------
FONT = 'Arial'
HDR_FILL = PatternFill('solid', fgColor='1F3864')
SUB_FILL = PatternFill('solid', fgColor='D9E1F2')
INPUT_FILL = PatternFill('solid', fgColor='FFFF00')
NOTE_FILL = PatternFill('solid', fgColor='F2F2F2')
STATUS_FILL = {'OK': 'E2EFDA', 'NEEDS JUSTIFICATION': 'FFF2CC', 'AT RISK': 'F8CBAD', 'DATA EXCEPTION': 'D9D9D9'}
thin = Side(style='thin', color='BFBFBF')
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
NUM = '#,##0;(#,##0);-'
PCT = '0.0%;(0.0%);-'


def f(bold=False, color='000000', size=10, italic=False):
    return Font(name=FONT, bold=bold, color=color, size=size, italic=italic)


def title(ws, text, sub=None):
    ws['A1'] = text
    ws['A1'].font = f(True, size=14)
    if sub:
        ws['A2'] = sub
        ws['A2'].font = f(italic=True, color='595959')


def header(ws, row, cols, widths=None):
    for j, h in enumerate(cols, 1):
        c = ws.cell(row=row, column=j, value=h)
        c.font = f(True, 'FFFFFF')
        c.fill = HDR_FILL
        c.alignment = Alignment(wrap_text=True, vertical='center')
        c.border = BORDER
    if widths:
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w


def cell(ws, r, c, val, fmt=None, bold=False, color='000000', fill=None, wrap=False):
    x = ws.cell(row=r, column=c, value=val)
    x.font = f(bold, color)
    x.border = BORDER
    x.alignment = Alignment(wrap_text=wrap, vertical='top')
    if fmt:
        x.number_format = fmt
    if fill:
        x.fill = fill if isinstance(fill, PatternFill) else PatternFill('solid', fgColor=fill)
    return x


def write_extract_sheet(ws, c):
    cols = ['Type', 'Demand No', 'Project'] + MH
    header(ws, 1, cols, [10, 12, 10] + [11] * 12)
    r = 2
    for row in sorted(raw_dem[c], key=lambda x: (x[2], x[1] or 'ZZ')) + spend_rows[c]:
        t, did, proj, vec, _ = row
        cell(ws, r, 1, t)
        cell(ws, r, 2, did if did else None)
        cell(ws, r, 3, proj)
        for i in range(12):
            cell(ws, r, 4 + i, vec[i], NUM, color='0000FF')
        r += 1
    ws.freeze_panes = 'D2'
    return r - 1


# ----------------------------------------------------------------------------------------------
# Workbook 1: synthetic test data
# ----------------------------------------------------------------------------------------------
wb = Workbook()
ws = wb.active
ws.title = 'README'
title(ws, 'Synthetic test data: monthly demand forecast automation (FY27)',
      'Fictional data built to exercise every rule in the design document v0.7. Not real projects, people or amounts.')
ws.column_dimensions['A'].width = 30
ws.column_dimensions['B'].width = 110
ws.column_dimensions['C'].width = 14
r = 4
ws.cell(row=r, column=1, value='Sheets').font = f(True, size=12)
r += 1
sheets_desc = [
    ('Extract_Jul … Extract_Dec', 'Six monthly extracts in the third-party layout: Type | Demand No | Project | Apr-26 … Mar-27. '
                                  'Demand rows show demand for the extract month onwards; Spend rows show actuals + committed for all FY months.'),
    ('Baseline_Nov_Published', 'The November forecast as published after decisions (= the baseline for the December run). '
                               'Differs from Extract_Nov for D-2004 and D-2005 because of the November decisions.'),
    ('Budget_FY27', 'Finance budget file: one yearly budget per project. PRJ-600 is deliberately missing.'),
    ('Project_Register', 'Project → manager and default demand class. PRJ-600 is deliberately missing.'),
    ('Prior_Decisions', 'Decisions taken in earlier cycles that the December run must respect (cap, deferral, hold).'),
    ('Expected_Demands_Dec', 'Test oracle: for each December demand row, the change type, key numbers, rules fired and expected status.'),
    ('Expected_Projects_Dec', 'Test oracle: project budget position, conversion check, project alerts and proposed deferral lists; '
                              'portfolio alerts below.'),
    ('Test_Coverage', 'Every rule and which test case exercises it.'),
]
for a, b in sheets_desc:
    cell(ws, r, 1, a, bold=True)
    cell(ws, r, 2, b, wrap=True)
    r += 1
r += 1
ws.cell(row=r, column=1, value='Cycles').font = f(True, size=12)
r += 1
header_row = r
for j, h in enumerate(['Sheet', 'Cycle / current month (M0) / closed months'], 1):
    c_ = ws.cell(row=r, column=j, value=h)
    c_.font = f(True, 'FFFFFF')
    c_.fill = HDR_FILL
r += 1
for c in CN:
    cell(ws, r, 1, f'Extract_{c}')
    cell(ws, r, 2, f'{CID[c]}: M0 = {MH[M0[c]]}; closed months Apr-26 … {MH[M0[c] - 1]}'
         + ('  ← current cycle under test' if c == 'Dec' else '  (history)'))
    r += 1
r += 1
ws.cell(row=r, column=1, value='How to use').font = f(True, size=12)
r += 1
steps = [
    '1. Load Extract_Jul … Extract_Nov as history (they seed the streak rules R-07, R-20, R-26).',
    '2. Use Baseline_Nov_Published as the baseline, plus Budget_FY27, Project_Register and Prior_Decisions.',
    '3. Run the December cycle on Extract_Dec.',
    '4. Compare the output with Expected_Demands_Dec and Expected_Projects_Dec. Every row should match.',
    'The same extracts are also saved as separate files in the synthetic_extracts folder, to test file ingestion.',
    'Test parameters below are the starting defaults from the design document. If you change them, the expected results no longer apply.',
    'Not testable with this data set: R-10 (needs a Jan–Mar cycle), DQ-07 (no control total), DQ-10 (budget file present).',
    'Blue numbers are generated inputs. Black cells in the expected sheets are formulas or oracle values (see the notes on those sheets).',
]
for s in steps:
    cell(ws, r, 1, None)
    cell(ws, r, 2, s, wrap=True)
    r += 1
r += 1
ws.cell(row=r, column=1, value='Test parameters').font = f(True, size=12)
r += 1
PARAM_CELL = {}
param_rows = [('MAT_ABS', 'Materiality per demand', PAR['MAT_ABS'], NUM),
              ('MAT_PCT', 'Materiality %', PAR['MAT_PCT'], '0%'),
              ('MAT_ABS_PRJ', 'Materiality per project (R-05)', PAR['MAT_ABS_PRJ'], NUM),
              ('PCT_FLOOR', 'Denominator floor for %', PAR['PCT_FLOOR'], NUM),
              ('BUD_WARN', 'Near-budget utilisation (R-31)', PAR['BUD_WARN'], '0%'),
              ('SLIP_TOL', 'Lapsed-slip tolerance (§4.7)', PAR['SLIP_TOL'], '0%'),
              ('CONV_TOL', 'Conversion check tolerance', PAR['CONV_TOL'], '0%')]
for key, name, val, fmt in param_rows:
    cell(ws, r, 1, key, bold=True)
    cell(ws, r, 2, name)
    cell(ws, r, 3, val, fmt, color='0000FF')
    PARAM_CELL[key] = f'README!$C${r}'
    r += 1

for c in CN:
    write_extract_sheet(wb.create_sheet(f'Extract_{c}'), c)

ws = wb.create_sheet('Baseline_Nov_Published')
header(ws, 1, ['Type', 'Demand No', 'Project'] + MH + ['Note'], [10, 12, 10] + [11] * 12 + [55])
r = 2
for did in sorted(PUB['Nov'], key=lambda d: (PUB['Nov'][d][0], d)):
    proj, vec = PUB['Nov'][did]
    note = ''
    for dec in DECISIONS:
        if dec['id'] == did and dec['cycle'] == 'Nov':
            note = f"Published value after Nov decision: {dec['decision']}"
    cell(ws, r, 1, 'Demand')
    cell(ws, r, 2, did)
    cell(ws, r, 3, proj)
    for i in range(12):
        cell(ws, r, 4 + i, vec[i], NUM, color='0000FF', fill=('FFF2CC' if note else None))
    cell(ws, r, 16, note or None, wrap=True)
    r += 1
ws.freeze_panes = 'D2'

ws = wb.create_sheet('Budget_FY27')
header(ws, 1, ['Project', 'FY', 'Yearly budget', 'Note'], [12, 8, 16, 60])
r = 2
for pr in PROJECTS:
    if pr in BUDGET:
        cell(ws, r, 1, pr)
        cell(ws, r, 2, 'FY27')
        cell(ws, r, 3, BUDGET[pr], NUM, color='0000FF')
        cell(ws, r, 4, None)
        r += 1
cell(ws, r + 1, 1, 'PRJ-600 is deliberately missing (tests DQ-11 and R-03).', wrap=False).border = Border()

ws = wb.create_sheet('Project_Register')
header(ws, 1, ['Project', 'Project name', 'Project manager', 'Manager email', 'Default class'], [12, 32, 22, 24, 14])
r = 2
for pr, (name, mg, em, cl) in REGISTER.items():
    for j, val in enumerate([pr, name, mg, em, cl], 1):
        cell(ws, r, j, val)
    r += 1
cell(ws, r + 1, 1, f'Escalation for all projects: PMO ({PMO}). PRJ-600 is deliberately missing (tests DQ-03).').border = Border()

ws = wb.create_sheet('Prior_Decisions')
header(ws, 1, ['Cycle', 'Demand No', 'Decision', 'Reason', 'Detail', 'Approved cap', 'Review month', 'Decided values (source should show)'],
       [12, 12, 34, 34, 55, 14, 13, 40])
r = 2
for dec in DECISIONS:
    dv = ', '.join(f"{MH[i]} {dec['decided'][i]:,}" for i in range(12) if dec['decided'] and dec['decided'][i]) or None
    vals = [CID[dec['cycle']], dec['id'], dec['decision'], dec['reason'], dec['detail'], dec['cap'],
            (MH[IDX[dec['review']]] if dec['review'] else None), dv]
    for j, val in enumerate(vals, 1):
        cell(ws, r, j, val, NUM if j == 6 else None, wrap=True)
    r += 1

# Expected demands
ws = wb.create_sheet('Expected_Demands_Dec')
title(ws, 'Expected results: December cycle (FY27-M09), per demand row',
      'REM_p, LAP and REM_c are rule inputs (after decision overlays; closed months ignored). raw Δ and ΔFY are formulas showing the §4.7 logic.')
cols = ['Demand No', 'Project', 'Manager', 'Class', 'Change type', 'Direction', 'REM_p (baseline)', 'LAP (Nov)',
        'REM_c (rule input)', 'raw Δ', 'ΔFY (net of slip)', 'Rules fired', 'DQ flags', 'Expected status', 'What it tests']
header(ws, 4, cols, [11, 10, 19, 7, 14, 14, 14, 11, 14, 11, 14, 22, 16, 22, 70])
r = 5
order = sorted(cur, key=lambda d: d)
for did in order:
    m = cur[did]
    pr = proj_of[did]
    st = status(did)
    cell(ws, r, 1, did)
    cell(ws, r, 2, pr)
    cell(ws, r, 3, mgr_of.get(pr, '(none: triage)'))
    cell(ws, r, 4, cls_of.get(pr, '—'))
    cell(ws, r, 5, m['type'])
    cell(ws, r, 6, m['dir'] or None)
    if m['type'] == 'New':
        cell(ws, r, 7, None)
        cell(ws, r, 8, None)
        cell(ws, r, 9, m['REM_c'], NUM)
        cell(ws, r, 10, None)
        cell(ws, r, 11, f'=I{r}', NUM)
    else:
        cell(ws, r, 7, m['REM_p'], NUM)
        cell(ws, r, 8, m['LAP'], NUM)
        cell(ws, r, 9, m['REM_c'], NUM)
        cell(ws, r, 10, f'=I{r}-G{r}', NUM)
        if m['type'] == 'Reactivated':
            cell(ws, r, 11, f'=I{r}', NUM)
        else:
            cell(ws, r, 11, f'=IF(J{r}<=0,J{r},IF(J{r}<=H{r}*(1+{PARAM_CELL["SLIP_TOL"]}),0,J{r}-H{r}))', NUM)
    cell(ws, r, 12, ', '.join(RULES[did]) or None, wrap=True)
    cell(ws, r, 13, ', '.join(sorted(set(FLAGS[did]))) or None, wrap=True)
    cell(ws, r, 14, st, bold=True, fill=STATUS_FILL[st])
    cell(ws, r, 15, PURPOSE.get(did), wrap=True)
    r += 1
for did, pr, code in BLOCKED[C]:
    cell(ws, r, 1, did)
    cell(ws, r, 2, pr)
    for j in range(3, 12):
        cell(ws, r, j, None)
    cell(ws, r, 12, None)
    cell(ws, r, 13, code)
    cell(ws, r, 14, 'DATA EXCEPTION', bold=True, fill=STATUS_FILL['DATA EXCEPTION'])
    note = {'DQ-01': 'Blank Demand No → row blocked', 'DQ-02': 'Duplicate Demand No → both rows blocked',
            'DQ-09': 'Unknown row type "Forecast" → row blocked'}[code]
    cell(ws, r, 15, note, wrap=True)
    r += 1
for did in sorted(d for d in FLAGS if 'DQ-08' in FLAGS[d]):
    pr = PUB['Nov'][did][0]
    cell(ws, r, 1, did)
    cell(ws, r, 2, pr)
    for j in range(3, 12):
        cell(ws, r, j, None)
    cell(ws, r, 7, sum(PUB['Nov'][did][1][m0:]), NUM)
    cell(ws, r, 12, None)
    cell(ws, r, 13, 'DQ-08')
    cell(ws, r, 14, '(row missing: flag only)', bold=True)
    cell(ws, r, 15, PURPOSE.get(did), wrap=True)
    r += 1
ws.freeze_panes = 'B5'
ws.auto_filter.ref = f'A4:O{r - 1}'
r += 1
ws.cell(row=r, column=1, value='Status precedence: DATA EXCEPTION > AT RISK > NEEDS JUSTIFICATION > OK. '
                               'DQ flags (Flag / Route) do not change the status; Block rows are DATA EXCEPTION.').font = f(italic=True)

# Expected projects
ws = wb.create_sheet('Expected_Projects_Dec')
title(ws, 'Expected results: December cycle, per project and portfolio',
      'Budget, Spend and Spend added are formulas over Budget_FY27 / Extract_Dec / Extract_Nov. '
      'Remaining demand and demand released are rule inputs (after overlays, valid rows only).')
cols = ['Project', 'Manager', 'Class', 'Yearly budget', 'Spend S(p)', 'Remaining demand D(p)', 'Consumption',
        'Headroom', 'Utilisation', 'Demand released', 'Spend added', 'Conversion check', 'Project alerts / budget rules',
        'Proposed deferral list (before replies)']
header(ws, 4, cols, [10, 19, 7, 14, 14, 16, 14, 13, 11, 14, 13, 30, 30, 60])
r = 5
for pr in PROJECTS:
    pos = POS[pr]
    cell(ws, r, 1, pr)
    cell(ws, r, 2, mgr_of.get(pr, '(not in register)'))
    cell(ws, r, 3, cls_of.get(pr, '—'))
    cell(ws, r, 4, f'=IFERROR(INDEX(Budget_FY27!$C$2:$C$20,MATCH(A{r},Budget_FY27!$A$2:$A$20,0)),"none")', NUM)
    cell(ws, r, 5, f'=SUMPRODUCT((Extract_Dec!$A$2:$A$200="Spend")*(Extract_Dec!$C$2:$C$200=A{r})*Extract_Dec!$D$2:$O$200)', NUM)
    cell(ws, r, 6, pos['D'], NUM)
    cell(ws, r, 7, f'=E{r}+F{r}', NUM)
    cell(ws, r, 8, f'=IF(ISNUMBER(D{r}),D{r}-G{r},"n/a")', NUM)
    cell(ws, r, 9, f'=IF(ISNUMBER(D{r}),G{r}/D{r},"n/a")', PCT)
    cell(ws, r, 10, pos['released'], NUM)
    cell(ws, r, 11, f'=E{r}-SUMPRODUCT((Extract_Nov!$A$2:$A$200="Spend")*(Extract_Nov!$C$2:$C$200=A{r})*Extract_Nov!$D$2:$O$200)', NUM)
    gap = pos['added'] - pos['released']
    if pos['released'] == 0 and pos['added'] == 0:
        chk = 'Nothing released, no new spend'
    elif abs(gap) <= max(PAR['CONV_TOL'] * pos['released'], PAR['MAT_ABS']):
        chk = 'Explained: released demand turned into spend'
    elif gap < 0:
        chk = f'Unexplained reduction {-gap:,.0f} → R-28 on drops ≥ {PAR["LARGE_DROP"] * PAR["MAT_ABS"]:,}'
    else:
        chk = f'Spend without demand {gap:,.0f} → J-02'
    cell(ws, r, 12, chk, wrap=True)
    rules_here = sorted({x for d in cur if proj_of[d] == pr for x in RULES[d] if x in ('R-03', 'R-30', 'R-31')})
    cell(ws, r, 13, ', '.join(ALERTS.get(pr, []) + [f'{x} on {", ".join(d for d in cur if proj_of[d] == pr and x in RULES[d])}'
                                                    for x in rules_here]) or None, wrap=True)
    if pr in PROPOSAL:
        excess, plan = PROPOSAL[pr]
        txt = f'Excess {excess:,.0f}. ' + '; '.join(
            f'{d}: defer {take:,.0f}' + (f' of {tot:,.0f}' if take < tot else ' (all)') + ' to next FY' for d, take, tot in plan)
        txt += '. Manager may swap; finance controller approves.'
    elif pr == 'PRJ-600':
        txt = 'No budget: R-03 on its demand. Finance must add the project to the budget file.'
    else:
        txt = None
    cell(ws, r, 14, txt, wrap=True)
    r += 1
first_proj, last_proj = 5, r - 1
cell(ws, r, 1, 'Total', bold=True)
for j in (5, 6, 7, 10, 11):
    col = get_column_letter(j)
    cell(ws, r, j, f'=SUM({col}{first_proj}:{col}{last_proj})', NUM, bold=True)
r += 2
ws.cell(row=r, column=1, value='Portfolio alerts').font = f(True, size=12)
r += 1
for j, h in enumerate(['Alert', 'Name', 'Calculation', 'Expected'], 1):
    x = ws.cell(row=r, column=j, value=h)
    x.font = f(True, 'FFFFFF')
    x.fill = HDR_FILL
r += 1
for a, n, calc, exp in P_ALERTS:
    cell(ws, r, 1, a, bold=True)
    cell(ws, r, 2, n)
    ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=9)
    cell(ws, r, 3, calc, wrap=True)
    ws.merge_cells(start_row=r, start_column=10, end_row=r, end_column=13)
    cell(ws, r, 10, exp, wrap=True)
    r += 1
r += 1
ws.cell(row=r, column=1, value=f"Manager stability over {len(trans)} cycles (feeds R-26; thresholds slip rate > "
                               f"{PAR['UNST_SLIP']:.0%}, volatility > {PAR['UNST_VOL']:.0%})").font = f(True, size=12)
r += 1
for j, h in enumerate(['Manager', 'Slip rate', 'Volatility', 'Unstable?'], 1):
    x = ws.cell(row=r, column=j, value=h)
    x.font = f(True, 'FFFFFF')
    x.fill = HDR_FILL
r += 1
for mg in sorted(STAB):
    s = STAB[mg]
    cell(ws, r, 1, mg)
    cell(ws, r, 2, s['slip_rate'], PCT)
    cell(ws, r, 3, s['volatility'], PCT)
    cell(ws, r, 4, 'Yes' if (s['slip_rate'] > PAR['UNST_SLIP'] or s['volatility'] > PAR['UNST_VOL']) else 'No')
    r += 1
ws.freeze_panes = 'B5'

# Coverage
COVER = [
    ('DQ-01', 'Missing key', 'Blank Demand No row (PRJ-200)'), ('DQ-02', 'Duplicate key', 'D-7001 ×2'),
    ('DQ-03', 'Unknown project → triage', 'D-6001 (PRJ-600)'), ('DQ-05', 'Demand in a closed month', 'D-2011'),
    ('DQ-06', 'Negative values', 'D-2012'), ('DQ-07', 'Control total mismatch', 'Not testable (no control total)'),
    ('DQ-08', 'Disappeared row', 'D-2013'), ('DQ-09', 'Unknown row type', 'D-7002 ("Forecast")'),
    ('DQ-10', 'Budget file missing', 'Not testable (budget file present)'), ('DQ-11', 'Project not in budget file', 'D-6001'),
    ('DQ-12', 'Demand changed project', 'D-1012'),
    ('§4.7', 'Lapsed month slipped ≠ increase', 'D-1004 (and D-1005)'), ('§4.7', 'Zeroed = converted (no R-28)', 'D-1010, PRJ-100'),
    ('R-01', 'New material demand', 'D-1002 (D-1013 below threshold → OK)'), ('R-02', 'Material increase', 'D-1003, D-3001'),
    ('R-05', 'Project aggregate drift', 'D-2006 … D-2010'), ('R-06', 'Pulled forward', 'D-1006, D-5001'),
    ('R-07', 'Creeping increase', 'D-1007'), ('R-08', 'Discretionary increase', 'D-3001'),
    ('R-10', 'Late-year new demand', 'Not testable (needs a Jan–Mar cycle)'), ('R-12', 'Possible duplicate', 'D-1008, D-1009'),
    ('R-13', 'Deferred demand re-entry', 'D-2004'), ('R-14', 'Decision not applied in source', 'D-2004, D-2005'),
    ('R-15', 'Reactivated demand', 'D-2003'), ('R-28', 'Large unexplained reduction', 'D-2014 (PRJ-200)'),
    ('R-31', 'Increase in near-budget project', 'D-4001, D-3001'), ('R-03', 'Unbudgeted project', 'D-6001'),
    ('R-30', 'Project budget breach', 'D-3001 (PRJ-300)'), ('R-20', 'Serial slippage', 'D-1005'),
    ('R-21', 'Back-loading', 'D-2002 (D-1003 must not fire)'), ('R-24', 'Approved cap exceeded', 'D-4002'),
    ('R-26', 'Unstable manager', 'D-5001 (Project Manager D)'),
    ('J-01', 'Over budget, no new demand', 'PRJ-500 (+ proposed deferral list)'), ('J-02', 'Spend without demand', 'PRJ-500'),
    ('P-01', 'Portfolio growth', 'Portfolio'), ('P-02', 'Flag overload', 'Portfolio (fires: dense test set)'),
    ('P-03', 'Year-end bunching', 'Portfolio'), ('P-04', 'Budget summary', 'Portfolio'),
    ('Guard', 'Budget guard + proposed deferral list', 'PRJ-300, PRJ-500'),
]
ws = wb.create_sheet('Test_Coverage')
title(ws, 'Test coverage', 'Which test case exercises each rule.')
header(ws, 4, ['Rule', 'Name', 'Test case(s)'], [10, 36, 60])
r = 5
for a, b, c_ in COVER:
    cell(ws, r, 1, a, bold=True)
    cell(ws, r, 2, b)
    cell(ws, r, 3, c_, fill=('FCE4D6' if c_.startswith('Not testable') else None))
    r += 1

for w in wb.worksheets:
    w.sheet_view.showGridLines = False if w.title in ('README',) else True
wb.calculation.fullCalcOnLoad = True
path1 = os.path.join(OUT_DIR, 'Synthetic_Test_Data_FY27.xlsx')
wb.save(path1)

# separate files
for c in CN:
    w2 = Workbook()
    write_extract_sheet(w2.active, c)
    w2.active.title = 'Forecast'
    w2.save(os.path.join(EXTRACT_DIR, f'Extract_{CID[c]}_{MH[M0[c]]}.xlsx'))
w2 = Workbook()
s2 = w2.active
s2.title = 'Budget'
header(s2, 1, ['Project', 'FY', 'FY Budget'], [12, 8, 16])
for i, pr in enumerate([p for p in PROJECTS if p in BUDGET], 2):
    cell(s2, i, 1, pr)
    cell(s2, i, 2, 'FY27')
    cell(s2, i, 3, BUDGET[pr], NUM, color='0000FF')
w2.save(os.path.join(EXTRACT_DIR, 'Budget_FY27.xlsx'))
w2 = Workbook()
s2 = w2.active
s2.title = 'Projects'
header(s2, 1, ['Project', 'Project name', 'Project manager', 'Manager email', 'Default class'], [12, 32, 22, 24, 14])
for i, (pr, vals) in enumerate(REGISTER.items(), 2):
    for j, val in enumerate((pr,) + vals, 1):
        cell(s2, i, j, val)
w2.save(os.path.join(EXTRACT_DIR, 'Project_Register.xlsx'))

# ----------------------------------------------------------------------------------------------
# Workbook 2: rule catalogue
# ----------------------------------------------------------------------------------------------
PARAMS = [  # key, name, value, fmt, unit, used by, description
    ('MAT_ABS', 'Materiality per demand', 25000, NUM, 'currency', 'Most variance rules', 'Smallest change on one demand that counts as material'),
    ('MAT_PCT', 'Materiality %', 0.10, '0%', '% of REM_p', 'Change types, R-02', 'A change must also be at least this % of the baseline to be material'),
    ('MAT_ABS_PRJ', 'Materiality per project', 100000, NUM, 'currency', 'R-05', 'Total of small increases in one project that triggers R-05'),
    ('PCT_FLOOR', 'Denominator floor', 5000, NUM, 'currency', 'Materiality gate', 'Stops tiny baselines from inflating %'),
    ('BUD_WARN', 'Near-budget utilisation', 0.90, '0%', '% of budget', 'R-31, P-04', 'Utilisation at which every increase needs a reason'),
    ('HALF', 'Lower-threshold factor', 0.5, '0.0', '× MAT_ABS', 'R-08, R-31', 'Discretionary and near-budget increases use this share of MAT_ABS'),
    ('LARGE_DROP', 'Large reduction factor', 2, '0.0', '× MAT_ABS', 'R-28', 'Reduction size that needs confirmation if not explained by spend'),
    ('TOO_BIG', 'Too-big-to-default factor', 4, '0.0', '× MAT_ABS', 'Approvals, no-reply, PO reference', 'Above this, no automatic default and controller approval'),
    ('CLASS_A_LARGE', 'Class A large increase factor', 2, '0.0', '× MAT_ABS', 'Class overrides', 'Class A increases above this still need a reason'),
    ('SLIP_TOL', 'Lapsed-slip tolerance', 0.05, '0%', '% of LAP', '§4.7', 'Increase up to LAP × (1 + this) is treated as slipped demand'),
    ('SLIP_STREAK', 'Serial slippage cycles', 2, '0', 'cycles', 'R-20', 'Consecutive slips before AT RISK'),
    ('CREEP_WINDOW', 'Creeping increase window', 4, '0', 'cycles', 'R-07', 'Look-back window'),
    ('CREEP_MIN', 'Creeping increase count', 3, '0', 'cycles', 'R-07', 'Increases needed within the window'),
    ('Q4_SHARE', 'Back-loading share', 0.40, '0%', '% of REM_c', 'R-21', 'Minimum last-quarter share'),
    ('Q4_RISE', 'Back-loading rise', 0.20, '0%', 'percentage points', 'R-21', 'Minimum rise in last-quarter share vs baseline'),
    ('CAP_TOL', 'Approved cap tolerance', 0.05, '0%', '% of cap', 'R-24', 'Allowed overrun on an approved cap'),
    ('DEC_TOL', 'Decision match tolerance', 0.05, '0%', '% of decided', 'R-14', 'Allowed difference between source and decision'),
    ('DUP_TOL', 'Duplicate tolerance', 0.02, '0%', '% per month', 'R-12', 'Monthly values within this are "the same"'),
    ('CONV_TOL', 'Conversion check tolerance', 0.20, '0%', '% of released', 'R-28, J-02', 'Spend added vs demand released (or MAT_ABS, whichever is larger)'),
    ('UNST_SLIP', 'Unstable manager: slip rate', 0.30, '0%', '% of avg REM_p', 'R-26', 'Slip rate above this = unstable'),
    ('UNST_VOL', 'Unstable manager: volatility', 0.50, '0%', '% of REM_p', 'R-26', 'Volatility above this = unstable'),
    ('STAB_WINDOW', 'Stability window', 6, '0', 'cycles', 'R-26, §6.6', 'Cycles used for stability metrics'),
    ('LATE_YEAR', 'Late-year window', 3, '0', 'months', 'R-10', 'Last months of FY in which new demand is flagged'),
    ('YEAR_END', 'Year-end strict window', 2, '0', 'months', 'Class overrides', 'Last months of FY: no new Class C without a reply'),
    ('P01', 'Portfolio growth alert', 0.05, '0%', '% of Σ REM_p', 'P-01', 'Net portfolio increase that alerts the controller'),
    ('P02', 'Flag overload', 0.25, '0%', '% of demands', 'P-02', 'Circuit breaker: pause emails above this'),
    ('P03', 'Year-end bunching rise', 0.10, '0%', 'percentage points', 'P-03', 'Rise in portfolio last-quarter share'),
    ('SLA_REMIND', 'Reminder', 2, '0', 'business days', '§6.9', 'Days after first email'),
    ('SLA_ESCALATE', 'PMO copied', 4, '0', 'business days', '§6.9', 'Days after first email'),
    ('SLA_DEFAULT', 'Default applied', 5, '0', 'business days', '§6.9', 'Days after first email'),
    ('CLASS_B_TOL', 'Class B no-reply allowance', 0.10, '0%', '% of REM_p', '§6.10', 'Class B increases accepted without reply (max MAT_ABS)'),
    ('REDEFER', 'Re-deferral limit', 2, '0', 'times', '§6.8', 'Then cancellation is proposed'),
    ('DEFER_OFFSET', 'Deferral review offset', 2, '0', 'months', 'D-07', 'Review month = stated month + this'),
    ('UNCONF_LIMIT', 'Unconfirmed limit', 2, '0', 'cycles', '§6.9', 'Unconfirmed AT RISK cycles before deferral'),
]
PREF = {}
cw = Workbook()
ws = cw.active
ws.title = 'How_to_use'
title(ws, 'Rule catalogue: monthly demand forecast automation', 'Companion to the design document v0.7. For the client workshop.')
ws.column_dimensions['A'].width = 24
ws.column_dimensions['B'].width = 110
howto = [
    ('Purpose', 'One place to review every rule, its condition, its threshold and what happens when it fires. '
                'Agree, change or drop each rule in the workshop.'),
    ('Cells to edit', 'Yellow cells only: Parameters!C (value), Parameters!G (client agreed value), and on Rules the columns '
                      'Enabled, Workshop decision, Proposed change and Comments.'),
    ('Live conditions', 'The "Condition (current values)" column on Rules is a formula. Change a parameter value and every condition '
                        'that uses it updates.'),
    ('Example entry', 'Row R-01 on Rules has an example workshop entry (marked EXAMPLE). Overwrite it.'),
    ('Statuses', 'DATA EXCEPTION > AT RISK > NEEDS JUSTIFICATION > OK. A demand gets the most severe status of all rules that fire.'),
    ('Notation', 'REM_c / REM_p = remaining demand (current month to FY end) now / at baseline. LAP = baseline demand for the month '
                 'that just closed. ΔFY = change net of slipped lapsed demand. Consumption = Spend + remaining Demand per project.'),
    ('Sheets', 'Parameters · Rules · Change_Types · Decision_Table · Approvals · No_Reply_Defaults · Demand_Classes · '
               'Deferral_List · Retired_Rules'),
    ('Test data', 'Rules!"Tested by" points to the matching case in Synthetic_Test_Data_FY27.xlsx.'),
]
r = 4
for a, b in howto:
    cell(ws, r, 1, a, bold=True)
    cell(ws, r, 2, b, wrap=True)
    r += 1
cell(ws, r + 1, 1, 'Legend', bold=True)
cell(ws, r + 2, 1, 'Edit here', fill=INPUT_FILL, color='0000FF')
cell(ws, r + 2, 2, 'Input cell (yellow fill, blue text)')
cell(ws, r + 3, 1, 'Formula')
cell(ws, r + 3, 2, 'Calculated from Parameters (black text)')

ws = cw.create_sheet('Parameters')
title(ws, 'Parameters', 'Starting defaults from the design document. Calibrate in Discovery (§10).')
header(ws, 3, ['Key', 'Parameter', 'Value', 'Unit', 'Used by', 'Description', 'Client agreed value', 'Comments'],
       [15, 30, 12, 18, 26, 60, 16, 40])
r = 4
for key, name, val, fmt, unit, used, desc in PARAMS:
    cell(ws, r, 1, key, bold=True)
    cell(ws, r, 2, name)
    cell(ws, r, 3, val, fmt, color='0000FF', fill=INPUT_FILL)
    cell(ws, r, 4, unit)
    cell(ws, r, 5, used, wrap=True)
    cell(ws, r, 6, desc, wrap=True)
    cell(ws, r, 7, None, fmt, color='0000FF', fill=INPUT_FILL)
    cell(ws, r, 8, None, fill=INPUT_FILL, wrap=True)
    PREF[key] = (f'Parameters!$C${r}', fmt)
    r += 1
ws.freeze_panes = 'C4'


def tfmt(fmt):
    return {'0%': '0%', NUM: '#,##0', '0.0': '0.0', '0': '0'}[fmt]


def cond_formula(pieces):
    parts = []
    for p in pieces:
        if isinstance(p, str):
            parts.append('"' + p.replace('"', '""') + '"')
        elif p[0] == 'P':
            ref, fmt = PREF[p[1]]
            parts.append(f'TEXT({ref},"{tfmt(fmt)}")')
        elif p[0] == 'X':  # product of params, money format
            refs = '*'.join(PREF[k][0] for k in p[1])
            parts.append(f'TEXT({refs},"#,##0")')
    if all(isinstance(p, str) for p in pieces):
        return ''.join(pieces)
    return '=' + '&'.join(parts)


def P_(k):
    return ('P', k)


def X_(*k):
    return ('X', k)


TESTED = {a: c_ for a, b, c_ in COVER}
RULE_ROWS = [
    # id, group, name, lens, condition pieces, status/action, rationale, no-reply default
    ('DQ-01', 'Data quality', 'Missing key', 'Data', ['Row type or Project ID blank, or Demand No blank on a Demand row'], 'Block row → DATA EXCEPTION', 'Row cannot be matched', '—'),
    ('DQ-02', 'Data quality', 'Duplicate key', 'Data', ['Same Demand No appears more than once among Demand rows'], 'Block all copies → DATA EXCEPTION', 'Cannot tell which is right', '—'),
    ('DQ-03', 'Data quality', 'Unknown project', 'Data', ['Project ID not in the project register'], 'Route to finance triage (rules still run)', 'No manager to email', '—'),
    ('DQ-05', 'Data quality', 'Demand in a closed month', 'Data', ['Demand row has a non-zero value before the current month'], 'Flag; value ignored', 'Stale demand', '—'),
    ('DQ-06', 'Data quality', 'Negative values', 'Data', ['Any Demand value < 0, or Spend < 0 without a credit marker'], 'Flag', 'Likely data error', '—'),
    ('DQ-07', 'Data quality', 'Control total mismatch', 'Data', ['File total ≠ control total'], 'Block file', 'Incomplete extract', '—'),
    ('DQ-08', 'Data quality', 'Disappeared row', 'Data', ['Demand No in baseline with REM_p ≥ ', P_('MAT_ABS'), ' and its row is missing (not zero)'], 'Flag', 'Converted demands show 0, so a missing row is unexpected', '—'),
    ('DQ-09', 'Data quality', 'Unknown row type', 'Data', ['Row type is neither Demand nor Spend'], 'Block row → DATA EXCEPTION', 'Unknown meaning', '—'),
    ('DQ-10', 'Data quality', 'Budget file missing', 'Data', ['No budget file loaded for the current FY'], 'Budget rules suspended; finance alerted', 'Cannot check budget', '—'),
    ('DQ-11', 'Data quality', 'Project not in budget file', 'Data', ['Project has Demand or Spend but no budget line'], 'Treated as budget 0 → R-03', 'Unbudgeted spend', '—'),
    ('DQ-12', 'Data quality', 'Demand changed project', 'Data', ['Demand No has a different Project ID than in the baseline'], 'Flag; both projects shown', 'Possible re-allocation', '—'),
    ('R-01', 'Needs justification', 'New material demand', 'L1', ['Change type = New AND REM_c ≥ ', P_('MAT_ABS')], 'NEEDS JUSTIFICATION', 'Unplanned demand needs a business case', 'Not added; pipeline "Awaiting justification"'),
    ('R-02', 'Needs justification', 'Material increase', 'L1', ['Change type = Increased: ΔFY > 0, ΔFY ≥ ', P_('MAT_ABS'), ' and ≥ ', P_('MAT_PCT'), ' of REM_p (after allowing for slipped lapsed demand)'], 'NEEDS JUSTIFICATION', 'Scope or price change needs explaining', 'Hold at baseline; increase to pipeline'),
    ('R-05', 'Needs justification', 'Project aggregate drift', 'L1', ['Sum of below-threshold increases (0 < ΔFY < ', P_('MAT_ABS'), ') in one project ≥ ', P_('MAT_ABS_PRJ'), '. Fires on each contributing demand'], 'NEEDS JUSTIFICATION', 'Many small increases that add up', 'Hold at baseline'),
    ('R-06', 'Needs justification', 'Pulled-forward demand', 'L1', ['Re-phased AND pulled forward (weighted-average month earlier) AND amount moved ≥ ', P_('MAT_ABS')], 'NEEDS JUSTIFICATION', 'Earlier timing needs a reason', 'Keep baseline phasing'),
    ('R-07', 'Needs justification', 'Creeping increase', 'History', ['ΔFY > 0 in ≥ ', P_('CREEP_MIN'), ' of the last ', P_('CREEP_WINDOW'), ' cycles AND total ΔFY over those cycles ≥ ', P_('MAT_ABS')], 'NEEDS JUSTIFICATION', 'Small monthly steps the rolling baseline cannot see', 'Hold at baseline'),
    ('R-08', 'Needs justification', 'Discretionary demand increase', 'L1', ['Demand class = C AND ΔFY ≥ ', X_('MAT_ABS', 'HALF')], 'NEEDS JUSTIFICATION', 'Lower threshold for discretionary demand', 'Hold at baseline'),
    ('R-10', 'Needs justification', 'Late-year new demand', 'L1', ['Change type = New AND current month is in the last ', P_('LATE_YEAR'), ' months of the FY'], 'NEEDS JUSTIFICATION', 'Low chance of delivery; use-it-or-lose-it', 'Not added'),
    ('R-12', 'Needs justification', 'Possible duplicate', 'L1', ['Same project AND another active demand has the same non-zero months with values within ±', P_('DUP_TOL')], 'NEEDS JUSTIFICATION', 'Double counting', 'Keep; finance reviews'),
    ('R-13', 'Needs justification', 'Deferred demand re-entry', 'Decision', ['A deferred demand shows demand in a month before its approved review month'], 'NEEDS JUSTIFICATION', 'Deferral bypassed in the source', 'Decided value published'),
    ('R-14', 'Needs justification', 'Decision not applied in source', 'Decision', ['Σ|extract − decided| > ', P_('DEC_TOL'), ' of the decided total. Decided value is used for all other rules'], 'NEEDS JUSTIFICATION + reminder', 'Owner has not updated the source', 'Decided value published; escalate after 2 cycles'),
    ('R-15', 'Needs justification', 'Reactivated demand', 'L1', ['Change type = Reactivated (was 0, now > 0) AND REM_c ≥ ', P_('MAT_ABS')], 'NEEDS JUSTIFICATION', 'A converted or cancelled demand should not come back without a reason', 'Keep at 0; pipeline'),
    ('R-28', 'Needs justification', 'Large unexplained reduction', 'L2', ['Demand fell by ≥ ', X_('MAT_ABS', 'LARGE_DROP'), ' AND project spend added is lower than demand released by more than ', P_('CONV_TOL'), ' of released (or ', P_('MAT_ABS'), ')'], 'NEEDS JUSTIFICATION (confirm: cancelled or error)', 'Only cancellations free budget', 'Accept the reduction'),
    ('R-31', 'Needs justification', 'Increase in a near-budget project', 'L2', ['Project utilisation ≥ ', P_('BUD_WARN'), ' AND (ΔFY ≥ ', X_('MAT_ABS', 'HALF'), ' or change type = New / Reactivated)'], 'NEEDS JUSTIFICATION', 'Little room left', 'Hold at baseline'),
    ('R-03', 'At risk', 'Unbudgeted project', 'L2', ['Project budget missing or 0 AND REM_c > 0'], 'AT RISK', 'Any demand crosses a budget of zero', 'Hold at baseline; controller'),
    ('R-30', 'At risk', 'Project budget breach', 'L2', ['Project consumption (Spend + remaining Demand) > yearly budget AND this demand added to it this cycle (ΔFY > 0, New or Reactivated)'], 'AT RISK; must be resolved before publish', 'The yearly budget must not be crossed', 'Hold at baseline; deferral list to controller'),
    ('R-20', 'At risk', 'Serial slippage', 'History', ['Demand slipped later in ≥ ', P_('SLIP_STREAK'), ' consecutive cycles'], 'AT RISK', 'Chronic slippage predicts non-delivery', 'Unconfirmed; deferred after 2 cycles'),
    ('R-21', 'At risk', 'Back-loading', 'L1', ['Current month before last quarter AND last-quarter share of REM_c ≥ ', P_('Q4_SHARE'), ' AND that share rose ≥ ', P_('Q4_RISE'), ' (pp) vs baseline AND amount added to last quarter ≥ ', P_('MAT_ABS')], 'AT RISK', 'Unlikely to land, or year-end flush', 'Unconfirmed; deferred after 2 cycles'),
    ('R-24', 'At risk', 'Approved cap exceeded', 'Decision', ['REM_c > approved cap × (1 + ', P_('CAP_TOL'), ')'], 'AT RISK', 'Beyond what was justified and agreed', 'Hold at cap'),
    ('R-26', 'At risk', 'Unstable project manager', 'History', ['Demand changed this cycle AND REM_c ≥ ', P_('MAT_ABS'), ' AND manager slip rate > ', P_('UNST_SLIP'), ' or volatility > ', P_('UNST_VOL'), ' over the last ', P_('STAB_WINDOW'), ' cycles'], 'AT RISK', "History says this manager's forecasts don't hold", 'Unconfirmed; deferred after 2 cycles'),
    ('J-01', 'Project alert', 'Over budget, no new demand', 'L2', ['Consumption > budget AND no demand in the project added to it this cycle'], 'Alert to manager, PMO, finance controller + proposed deferral list', 'Spend came in higher', '—'),
    ('J-02', 'Project alert', 'Spend without demand', 'L2', ['Spend added − demand released ≥ ', P_('MAT_ABS'), ' in one project'], 'Alert to finance business partner', 'Spend that bypassed the demand process', '—'),
    ('P-01', 'Portfolio alert', 'Portfolio growth', 'L1', ['Σ ΔFY across all demands ≥ ', P_('P01'), ' of Σ REM_p'], 'Alert to finance controller', 'Overall drift', '—'),
    ('P-02', 'Portfolio alert', 'Flag overload', 'Control', ['More than ', P_('P02'), ' of demands flagged'], 'Circuit breaker: pause emails, check thresholds', 'Protects owners from a bad rule run', '—'),
    ('P-03', 'Portfolio alert', 'Year-end bunching', 'L1', ['Portfolio last-quarter share of remaining demand rose ≥ ', P_('P03'), ' (pp) vs baseline'], 'Alert to finance controller', 'Year-end flush risk', '—'),
    ('P-04', 'Portfolio alert', 'Budget summary', 'L2', ['Every cycle: projects with utilisation ≥ ', P_('BUD_WARN'), ' and > 100%'], 'Report to finance controller', 'Visibility', '—'),
    ('GUARD', 'Guard', 'Budget guard', 'L2', ['After every recommendation, override and at publish: consumption ≤ yearly budget per project. Budget cannot change during the year'], 'Block → proposed deferral list; publish blocked for that project until approved. Spend-only overrun: publish with flag', 'Hard rule from the business', 'No default may breach it'),
]
ws = cw.create_sheet('Rules')
title(ws, 'Rules', 'One row per rule. Edit the yellow columns in the workshop.')
cols = ['ID', 'Group', 'Name', 'Lens', 'Condition (current values)', 'Status / action', 'Rationale', 'No-reply default',
        'Tested by (test data)', 'Enabled', 'Workshop decision', 'Proposed change', 'Comments']
header(ws, 3, cols, [8, 18, 28, 9, 70, 32, 36, 30, 28, 9, 14, 30, 40])
dv_yn = DataValidation(type='list', formula1='"Y,N"', allow_blank=True)
dv_ws = DataValidation(type='list', formula1='"Keep,Change,Drop,Discuss"', allow_blank=True)
ws.add_data_validation(dv_yn)
ws.add_data_validation(dv_ws)
GROUP_FILL = {'Data quality': 'D9D9D9', 'Needs justification': 'FFF2CC', 'At risk': 'F8CBAD',
              'Project alert': 'DDEBF7', 'Portfolio alert': 'DDEBF7', 'Guard': 'E2EFDA'}
r = 4
for rid, grp, name, lens, pieces, st, why, noreply in RULE_ROWS:
    cell(ws, r, 1, rid, bold=True)
    cell(ws, r, 2, grp, fill=GROUP_FILL[grp])
    cell(ws, r, 3, name, wrap=True)
    cell(ws, r, 4, lens)
    cell(ws, r, 5, cond_formula(pieces), wrap=True)
    cell(ws, r, 6, st, wrap=True)
    cell(ws, r, 7, why, wrap=True)
    cell(ws, r, 8, noreply, wrap=True)
    key = {'GUARD': 'Guard'}.get(rid, rid)
    cell(ws, r, 9, TESTED.get(key), wrap=True)
    cell(ws, r, 10, 'Y', color='0000FF', fill=INPUT_FILL)
    dv_yn.add(ws.cell(row=r, column=10))
    cell(ws, r, 11, 'Keep' if rid == 'R-01' else None, color='0000FF', fill=INPUT_FILL)
    dv_ws.add(ws.cell(row=r, column=11))
    cell(ws, r, 12, None, color='0000FF', fill=INPUT_FILL, wrap=True)
    cell(ws, r, 13, 'EXAMPLE: team confirms new demands of this size are always questioned today.' if rid == 'R-01' else None,
         color='0000FF', fill=INPUT_FILL, wrap=True)
    r += 1
ws.freeze_panes = 'D4'
ws.auto_filter.ref = f'A3:M{r - 1}'

ws = cw.create_sheet('Change_Types')
title(ws, 'Change types (§6.2)', 'Evaluated in this order; the first match wins.')
header(ws, 3, ['Order', 'Type', 'Condition'], [7, 16, 110])
ct = [('New', 'Demand No not in the baseline'),
      ('Zeroed', 'REM_c = 0 and REM_p > 0 (usually converted to spend)'),
      ('Completed', 'REM_c = 0, REM_p = 0 and LAP > 0 (last demand month just passed: normal)'),
      ('Reactivated', 'REM_p = 0, LAP = 0 and REM_c > 0 (was zero, now back)'),
      ('Increased', ['ΔFY > 0 and material: ΔFY ≥ ', P_('MAT_ABS'), ' and ≥ ', P_('MAT_PCT'), ' of REM_p']),
      ('Decreased', ['raw Δ < 0 and material: |raw Δ| ≥ ', P_('MAT_ABS'), ' and ≥ ', P_('MAT_PCT'), ' of REM_p']),
      ('Re-phased', 'Not increased or decreased, but Σ|ΔF(m)| is material, or lapsed demand slipped. Direction: Slipped (later) or Pulled forward (earlier)'),
      ('Minor change', 'Something changed, but below materiality'),
      ('Unchanged', 'Nothing changed')]
r = 4
for i, (t, cnd) in enumerate(ct, 1):
    cell(ws, r, 1, i)
    cell(ws, r, 2, t, bold=True)
    cell(ws, r, 3, cond_formula(cnd if isinstance(cnd, list) else [cnd]), wrap=True)
    r += 1
r += 1
cell(ws, r, 1, None).border = Border()
ws.cell(row=r, column=2, value='Lapsed month (§4.7)').font = f(True)
r += 1
lap_rows = [('raw Δ ≤ 0', 'No increase; lapsed demand assumed converted. ΔFY = raw Δ'),
            ('0 < raw Δ ≤ LAP × (1 + SLIP_TOL)', 'Lapsed demand slipped into later months → Re-phased (slipped). ΔFY = 0'),
            ('raw Δ > LAP × (1 + SLIP_TOL)', 'Part slip, part increase. ΔFY = raw Δ − LAP')]
for a, b in lap_rows:
    cell(ws, r, 2, a, bold=True, wrap=True)
    cell(ws, r, 3, b, wrap=True)
    r += 1

ws = cw.create_sheet('Decision_Table')
title(ws, 'Decision table (§6.5)', '"Fits" = accepting the change keeps project consumption ≤ yearly budget. First match wins; the budget guard runs after.')
header(ws, 3, ['#', 'Condition', 'Recommendation', 'Workshop decision', 'Comments'], [7, 70, 70, 14, 40])
dv_ws2 = DataValidation(type='list', formula1='"Keep,Change,Drop,Discuss"', allow_blank=True)
ws.add_data_validation(dv_ws2)
dt = [('D-01', 'Reason = Error correction, confirmed', 'KEEP (corrected value) if it fits; otherwise go to D-06'),
      ('D-02', 'Funding offset = Yes AND offset demand in the same project confirmed reduced', 'KEEP (net effect on budget ≤ 0)'),
      ('D-03', 'Reason = Timing change within FY AND Confidence ≠ Low', 'KEEP, re-phase (budget effect zero)'),
      ('D-04', 'Fits AND Reason ∈ {Regulatory, Contractual commitment} AND PO/contract = Raised', 'KEEP; record approved value as cap (R-24)'),
      ('D-05', 'Fits AND Confidence ≠ Low', 'KEEP'),
      ('D-06', "Doesn't fit AND Reason ∈ {Regulatory, Contractual, Business-critical, Revenue-enabling}", 'KEEP-REDUCED to headroom; manager may name other demands in the same project to cut; otherwise remainder DEFERRED to next FY'),
      ('D-07', 'Confidence = Low OR PO status = Not started with demand ≤ 2 months away', 'DEFER to pipeline; review in stated month + DEFER_OFFSET'),
      ('D-08', "Doesn't fit AND Reason ∈ {Efficiency, Nice-to-have}", 'DEFER to next-FY planning list'),
      ('D-09', 'No reply after reminders + escalation (T+5)', 'Apply No_Reply_Defaults and Demand_Classes'),
      ('D-10', 'Anything else', 'Route to approver')]
r = 4
for a, b, c_ in dt:
    cell(ws, r, 1, a, bold=True)
    cell(ws, r, 2, b, wrap=True)
    cell(ws, r, 3, c_, wrap=True)
    cell(ws, r, 4, None, fill=INPUT_FILL, color='0000FF')
    dv_ws2.add(ws.cell(row=r, column=4))
    cell(ws, r, 5, None, fill=INPUT_FILL, color='0000FF', wrap=True)
    r += 1
r += 1
ws.cell(row=r, column=2, value='Priority when demands in one project compete for headroom').font = f(True)
r += 1
cell(ws, r, 2, 'Regulatory > Contractual > Revenue-enabling > Business-critical > Efficiency > Nice-to-have; then confidence; then earliest month.', wrap=True)

ws = cw.create_sheet('Approvals')
title(ws, 'Approval thresholds (§6.5)', 'Amounts follow the Parameters sheet.')
header(ws, 3, ['Value of change', 'From', 'To', 'Approver'], [60, 14, 14, 30])
ma, tb = PREF['MAT_ABS'][0], PREF['TOO_BIG'][0]
rows = [(f'="Below "&TEXT({ma},"#,##0")&" and fits the budget"', '=0', f'={ma}', 'Auto-apply'),
        (f'=TEXT({ma},"#,##0")&" to "&TEXT({ma}*{tb},"#,##0")', f'={ma}', f'={ma}*{tb}', 'Finance business partner'),
        (f'="Above "&TEXT({ma}*{tb},"#,##0")&", any REJECT, any deferral list for an over-budget project"', f'={ma}*{tb}', None, 'Finance controller')]
r = 4
for a, b, c_, d in rows:
    cell(ws, r, 1, a, wrap=True)
    cell(ws, r, 2, b, NUM)
    cell(ws, r, 3, c_, NUM)
    cell(ws, r, 4, d)
    r += 1
r += 1
cell(ws, r, 1, 'The budget guard cannot be overridden by any approver. The budget is fixed for the year.', bold=True).border = Border()

ws = cw.create_sheet('No_Reply_Defaults')
title(ws, 'No-response policy (§6.9)', 'Principle: no explanation, no change. No default may take a project over budget.')
header(ws, 3, ['Day', 'Action'], [26, 90])
sla = [(['T+0'], 'Clarification email + reply form to project manager'),
       ([('P', 'SLA_REMIND')], 'Reminder'),
       ([('P', 'SLA_ESCALATE')], 'Second reminder; PMO copied'),
       ([('P', 'SLA_DEFAULT')], 'Default applied; manager and PMO told what was applied and how to reverse it')]
r = 4
for pieces, act in sla:
    if isinstance(pieces[0], str):
        cell(ws, r, 1, pieces[0])
    else:
        cell(ws, r, 1, f'="T+"&{PREF[pieces[0][1]][0]}&" business days"')
    cell(ws, r, 2, act, wrap=True)
    r += 1
r += 1
header_r = r
for j, h in enumerate(['Change type / rule', 'Default when no reply (Classes C, D and unclassified)', 'Why'], 1):
    x = ws.cell(row=r, column=j, value=h)
    x.font = f(True, 'FFFFFF')
    x.fill = HDR_FILL
ws.column_dimensions['C'].width = 45
r += 1
nr = [('New (R-01, R-10)', 'Not added to committed forecast; pipeline "Awaiting justification"', 'Unjustified new demand stays out'),
      ('Increased (R-02, R-05, R-07, R-08, R-31)', 'Hold at baseline; increase to pipeline', 'Keeps what was agreed'),
      ('Reactivated (R-15)', 'Keep at 0; pipeline', 'Same as new'),
      ('Budget breach (R-30, R-03)', 'Hold at baseline; if still over budget, proposed deferral list to finance controller', 'Budget must not be crossed'),
      ('Pulled forward (R-06)', 'Keep baseline phasing', 'Earlier timing needs a reason'),
      ('Slipped', 'Accept the slip', 'Conservative'),
      ('Unexplained reduction (R-28)', 'Accept the reduction', 'Conservative: frees budget'),
      ('AT RISK, otherwise unchanged (R-20, R-21, R-26)', 'Keep value, tag Unconfirmed; after UNCONF_LIMIT cycles → deferred pipeline', 'One cycle of grace'),
      ('Data exception', 'Exclude row, use baseline value, notify data steward', "Don't publish untrusted numbers")]
for a, b, c_ in nr:
    cell(ws, r, 1, a, bold=True, wrap=True)
    cell(ws, r, 2, b, wrap=True)
    cell(ws, r, 3, c_, wrap=True)
    r += 1

ws = cw.create_sheet('Demand_Classes')
title(ws, 'Demand classes (§6.10)', 'Set per project in the register; optional override per demand. Unconfirmed class = C.')
header(ws, 3, ['Class', 'Typical demands', 'No-reply default', 'Escalate to', 'Workshop decision', 'Comments'], [26, 50, 60, 22, 14, 36])
dv_ws3 = DataValidation(type='list', formula1='"Keep,Change,Drop,Discuss"', allow_blank=True)
ws.add_data_validation(dv_ws3)
cls_rows = [('A: Committed / non-discretionary', 'Statutory, regulatory, tax, contracted renewals, leases, insurance', 'Keep as submitted if it fits the budget; tagged "Accepted, unverified"', 'Finance business partner (info)'),
            ('B: Run-the-business', 'Support, maintenance, hosting, consumables',
             f'="Accept increases up to "&TEXT({PREF["CLASS_B_TOL"][0]},"0%")&" of REM_p (max "&TEXT({ma},"#,##0")&") if it fits the budget; hold the excess"', 'PMO'),
            ('C: Discretionary', 'Consulting, contractors, travel, events, marketing, training', 'Standard policy (No_Reply_Defaults)', 'PMO'),
            ('D: Change / capex', 'Change initiatives, implementations, capex', 'Standard policy; serial slippage with no reply → defer', 'PMO')]
r = 4
for a, b, c_, d in cls_rows:
    cell(ws, r, 1, a, bold=True, wrap=True)
    cell(ws, r, 2, b, wrap=True)
    cell(ws, r, 3, c_, wrap=True)
    cell(ws, r, 4, d, wrap=True)
    cell(ws, r, 5, None, fill=INPUT_FILL, color='0000FF')
    dv_ws3.add(ws.cell(row=r, column=5))
    cell(ws, r, 6, None, fill=INPUT_FILL, color='0000FF', wrap=True)
    r += 1
r += 1
ws.cell(row=r, column=1, value='Overrides (any class)').font = f(True)
r += 1
ov = [('Budget guard', 'No default may take a project over budget, Class A included'),
      ('Too big to default', f'="Change above "&TEXT({ma}*{tb},"#,##0")&": no automatic default; straight to finance controller"'),
      ('Protected demand', 'Finance can mark single demands Protected: kept as submitted (within budget)'),
      ('Class A large increase', f'="Class A increase above "&TEXT({ma}*{PREF["CLASS_A_LARGE"][0]},"#,##0")&" still needs a reason; excess held"'),
      ('Year-end window', f'="Last "&{PREF["YEAR_END"][0]}&" months of FY: new Class C demand never accepted without a reply"'),
      ('Unconfirmed class', 'Treated as Class C')]
for a, b in ov:
    cell(ws, r, 1, a, bold=True)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
    cell(ws, r, 2, b, wrap=True)
    r += 1

ws = cw.create_sheet('Deferral_List')
title(ws, 'Proposed deferral list for an over-budget project (§6.5)', 'Built deterministically; manager may swap, finance controller approves, PMO informed.')
header(ws, 3, ['Step', 'What happens'], [8, 110])
steps = ['Excess = consumption − yearly budget',
         'Candidates = demands in the project that are not Class A, not Protected and have no approved cap',
         'Sort: (1) Unconfirmed or serial slippage (R-20) first; (2) Nice-to-have, then Efficiency; (3) Confidence Low; (4) latest expected month first',
         'Take demands from the top until Excess is covered; the last one is reduced only by the amount still needed',
         'Proposed demands are deferred to next FY (only a move out of the FY frees this year\'s budget)',
         'Manager can accept or swap demands, as long as the same amount is covered; finance controller approves; PMO informed',
         'If candidates cannot cover the Excess (only Class A / Protected left), finance controller and PMO decide',
         'If Spend alone exceeds the budget (no demand left), publish with an overrun flag and report']
r = 4
for i, s in enumerate(steps, 1):
    cell(ws, r, 1, i)
    cell(ws, r, 2, s, wrap=True)
    r += 1

ws = cw.create_sheet('Retired_Rules')
title(ws, 'Retired rules', 'Kept for traceability.')
header(ws, 3, ['ID', 'Was', 'Why retired'], [10, 36, 80])
ret = [('DQ-04', 'Restated actuals', 'Actuals per demand are not used'),
       ('R-04', 'Drift vs fixed baseline', 'Baseline is rolling (last month); covered by R-07 and the project budget'),
       ('R-09', 'Run-rate jump', 'Needed actuals per demand'),
       ('R-11', 'Capex/Opex mismatch', 'No category field'),
       ('R-22', 'Realisation gap', 'Needed actuals per demand; project conversion check covers part of it'),
       ('R-23', 'Never started', 'Needed actuals per demand; partly covered by R-20'),
       ('R-25', 'Cost-centre drift', 'No cost centre; replaced by R-05 (project) and R-30 (budget)'),
       ('R-27', 'Contract ending', 'No contract data'),
       ('—', 'Release pool', 'Replaced by project budget headroom'),
       ('—', 'Budget transfers', 'Budget cannot change during the year; replaced by the proposed deferral list')]
r = 4
for a, b, c_ in ret:
    cell(ws, r, 1, a, bold=True)
    cell(ws, r, 2, b)
    cell(ws, r, 3, c_, wrap=True)
    r += 1

cw.calculation.fullCalcOnLoad = True
path2 = os.path.join(OUT_DIR, 'Forecast_Rule_Catalogue.xlsx')
cw.save(path2)
print('Saved', path1, path2, EXTRACT_DIR)
