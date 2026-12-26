"""Scan my rack: frequencies for the receivers of one rack, chosen from a scan.
No Qt (the window, the console and the tests use the same code).

What WWB or WSM do for networked receivers, in small: every channel of the
rack gets a frequency that its receiver can tune, that lies in a range the scan
shows as free (coordination.free_ranges: what was not measured is never free)
and that makes no intermodulation conflict with the other frequencies of the
rack (the rules of intermod.py). It only reads the scan: a transmitter that was
off during the scan is not in it, so the microphones are walked before a show."""
import numpy as np

from wwb_scanner import coordination, intermod

# Tuning ranges of the receivers, MHz. # TODO-HW: taken from the maker's
# published table and not read from a receiver. The table gives 1000 steps of
# 25 kHz for each channel (25 MHz) and ranges of 24 and 25 MHz, so the ends are
# not sure: EDGE_MHZ keeps every choice this far inside them.
RACKS = {
    'ptau2': dict(
        name='Phenyx Pro PTAU-2',
        groups=(dict(name='CH 1', lo=512., hi=536.),
                dict(name='CH 2', lo=537., hi=562.)),
        step_khz=25,
        max_units=4,
    ),
}
EDGE_MHZ = 0.3
DEFAULT = 'ptau2'


# Spacings, kHz (the keys of intermod.py). Starting values of the program, not
# a maker's rule: the first set leaves more room than the one of My frequencies,
# because the selectivity of these receivers was never measured (# TODO-HW);
# when the scan has no room for it, the set of My frequencies is used and the
# result says so ("tight").
WIDE_SPACING = dict(ch_ch=600, imd_2t3o=250, imd_2t5o=100, imd_2t7o=0, imd_2t9o=0, imd_3t3o=150)
SCAN_MARGIN_MHZ = 1.        # scanned on both sides of the tuning ranges
CLEAR_CAP_KHZ = 1000.       # room beyond this adds nothing
MARGIN_CAP_DB = 20.         # nor does a level further below the threshold
SPREAD_CAP_MHZ = 4.
CARRIER_MAX_KHZ = 300.      # a signal up to this wide may be a microphone
LISTED_CARRIERS = 8
FLOOR_PERCENTILE = 2.       # the quiet part of the scan: see threshold()
SPARES = 2                  # per channel
TRIED_PER_SLOT = 12
NODE_BUDGET = 4000


def scan_span(rack):
    """(lo, hi) MHz to scan for this rack."""
    return (min(g['lo'] for g in rack['groups']) - SCAN_MARGIN_MHZ,
            max(g['hi'] for g in rack['groups']) + SCAN_MARGIN_MHZ)


def threshold(freqs, levels):
    """The threshold for pick(), None without measured points: MARGIN_DB of
    coordination.py above the quietest fiftieth of the scan. Free ranges takes a
    tenth of the scan as quiet; the tuning ranges of a rack can be almost full
    of TV, and then that threshold lies above the TV signals and everything
    looks free. With less than a fiftieth quiet this one is too high as well:
    the line on the graph shows it."""
    f, y, have = coordination._arrays(freqs, levels)
    if not have.any():
        return None
    return float(round(2. * (np.percentile(y[have], FLOOR_PERCENTILE) + coordination.MARGIN_DB)) / 2.)


def _free_percent(free, groups):
    total = sum(g['hi'] - g['lo'] for g in groups)
    got = sum(max(0., min(r['hi'], g['hi']) - max(r['lo'], g['lo'])) for r in free for g in groups)
    return int(round(100. * got / total)) if total else 0


def conflict(hz, width):
    """True when one of the frequencies ``hz`` (Hz, integers) is closer to
    another one, or to a product of the others, than ``width`` (Hz per key of
    intermod.KEYS; 0 switches a check off). The rules of intermod.check."""
    n = len(hz)
    for i in range(n):
        for j in range(i + 1, n):
            if abs(hz[i] - hz[j]) < width['ch_ch']:
                return True
    for kind, m in intermod.ORDERS:
        w = width[kind]
        if not w:
            continue
        for a in hz:
            for b in hz:
                if a == b:
                    continue
                p = m * a - (m - 1) * b
                for v in hz:
                    if v != a and v != b and abs(v - p) < w:
                        return True
    w = width['imd_3t3o']
    if w:
        for i in range(n):
            for j in range(i + 1, n):
                for c in hz:
                    if c == hz[i] or c == hz[j]:
                        continue
                    p = hz[i] + hz[j] - c
                    for v in hz:
                        if v != hz[i] and v != hz[j] and v != c and abs(v - p) < w:
                            return True
    return False


def _candidates(f, y, have, free, group, step_khz, threshold):
    """[dict(hz, mhz, base)] of one channel: every frequency of its tuning grid
    whose channel lies in a free range. ``base``: up to 10 for the room to the
    nearest edge of that range and up to 10 for the level below the threshold."""
    half = coordination.OWN_HALF_WIDTH_MHZ
    out = []
    for r in free:
        lo = max(r['lo'] + half, group['lo'] + EDGE_MHZ)
        hi = min(r['hi'] - half, group['hi'] - EDGE_MHZ)
        first = int(np.ceil(lo * 1000. / step_khz - 1e-3))
        last = int(np.floor(hi * 1000. / step_khz + 1e-3))
        for k in range(first, last + 1):
            mhz = k * step_khz / 1000.
            near = have & (f >= mhz - half - 1e-6) & (f <= mhz + half + 1e-6)
            if not near.any():
                continue
            clear = min(mhz - r['lo'], r['hi'] - mhz) * 1000.
            margin = threshold - float(y[near].max())
            base = (10. * min(clear, CLEAR_CAP_KHZ) / CLEAR_CAP_KHZ
                    + 10. * min(max(margin, 0.), MARGIN_CAP_DB) / MARGIN_CAP_DB)
            out.append(dict(hz=k * step_khz * 1000, mhz=round(mhz, 4), base=base,
                            centre=abs(mhz - (r['lo'] + r['hi']) / 2.)))
    return out


def _ordered(cands, chosen):
    """Best first: room and level, then away from what is chosen already, then
    the middle of its free range."""
    def key(c):
        away = min([abs(c['hz'] - h) for h in chosen] or [SPREAD_CAP_MHZ * 1e6]) / 1e6
        return (-round(c['base'] + 5. * min(away, SPREAD_CAP_MHZ) / SPREAD_CAP_MHZ, 3),
                round(c['centre'], 4), c['mhz'])
    return sorted(cands, key=key)


def _search(cands, slots, width, skips):
    """The frequencies of ``slots`` (group indexes) with at most ``skips`` of
    them left empty, or None. [(slot index, candidate)]."""
    budget = [NODE_BUDGET]

    def step(at, chosen, used, left):
        if at == len(slots):
            return []
        if budget[0] <= 0:
            return None
        budget[0] -= 1
        tried = 0
        for c in _ordered(cands[slots[at]], chosen):
            if c['hz'] in used or conflict(chosen + [c['hz']], width):
                continue
            rest = step(at + 1, chosen + [c['hz']], used | {c['hz']}, left)
            if rest is not None:
                return [(at, c)] + rest
            tried += 1
            if tried >= TRIED_PER_SLOT:
                break
        if left > 0:
            return step(at + 1, chosen, used, left - 1)
        return None

    return step(0, [], frozenset(), skips)


def carriers(freqs, levels, threshold, rack):
    """MHz of the narrow signals inside the tuning ranges: a microphone of the
    rack that was left on looks like this (and would be avoided as occupied)."""
    f, y, have = coordination._arrays(freqs, levels)
    if not f.size:
        return []
    step = coordination._step(f)
    with np.errstate(invalid='ignore'):
        loud = have & (y >= threshold)
    out = []
    for a, b in coordination._runs(f, loud, step):
        mid = (f[a] + f[b]) / 2.
        if (f[b] - f[a] + step) * 1000. <= CARRIER_MAX_KHZ and \
                any(g['lo'] <= mid <= g['hi'] for g in rack['groups']):
            out.append(round(round(mid * 1000. / rack['step_khz']) * rack['step_khz'] / 1000., 4))
    return out[:LISTED_CARRIERS]


def pick(freqs, levels, threshold, rack, units=2, unreliable=(), spares=SPARES):
    """dict(picks=[dict(mhz, group, unit)], spares=[dict(mhz, group)],
    missing=[(group, how many)], spacing, tight, carriers, free_percent).

    ``units`` receivers: every channel (group) of the rack gets that many
    frequencies; ``spares`` more per channel fit the whole set (all of them
    together), so that any can replace a frequency that turns out bad. ``missing``: what the scan has no
    room for. ``tight``: the wide spacing did not fit, the one of My frequencies
    was used."""
    f, y, have = coordination._arrays(freqs, levels)
    groups = rack['groups']
    units = max(1, min(int(units), rack.get('max_units', 4)))
    free = coordination.free_ranges(f, y, threshold, 2. * coordination.OWN_HALF_WIDTH_MHZ,
                                    unreliable)['free'] if f.size else []
    cands = [_candidates(f, y, have, free, g, rack['step_khz'], threshold) for g in groups]
    slots = [g for _ in range(units) for g in range(len(groups))]
    found, spacing, tight = None, WIDE_SPACING, False
    for skips in range(len(slots) + 1):
        for tight, spacing in ((False, WIDE_SPACING), (True, intermod.DEFAULT_SPACING)):
            width = dict((k, int(spacing.get(k, 0)) * 1000) for k in intermod.KEYS)
            found = _search(cands, slots, width, skips)
            if found is not None:
                break
        if found is not None:
            break
    found = found or []
    chosen = [c['hz'] for _, c in found]
    picks, missing = [], []
    for g, group in enumerate(groups):
        mine = sorted(c['mhz'] for at, c in found if slots[at] == g)
        picks += [dict(mhz=m, group=group['name'], unit=n + 1) for n, m in enumerate(mine)]
        if len(mine) < units:
            missing.append((group['name'], units - len(mine)))
    extra = []
    for _ in range(max(0, int(spares))):
        for g, group in enumerate(groups):
            for c in _ordered(cands[g], chosen):
                if c['hz'] not in chosen and not conflict(chosen + [c['hz']], width):
                    chosen.append(c['hz'])
                    extra.append(dict(mhz=c['mhz'], group=group['name']))
                    break
    names = [g['name'] for g in groups]
    extra.sort(key=lambda p: names.index(p['group']))      # by channel, the better spare first
    return dict(picks=picks, spares=extra, missing=missing, spacing=dict(spacing),
                tight=bool(tight and picks), carriers=carriers(f, y, threshold, rack),
                free_percent=_free_percent(free, groups))


def own_text(got):
    """The frequencies of a result as lines of My frequencies."""
    return '\n'.join('%.3f Receiver %d %s' % (p['mhz'], p['unit'], p['group'])
                     for unit in sorted(set(p['unit'] for p in got['picks']))
                     for p in got['picks'] if p['unit'] == unit)


def notes(got):
    """What a result says beside its frequencies, one fact a line."""
    lines = ['Free in this scan: %d %% of the tuning ranges' % got['free_percent']]
    if got['missing']:
        lines.append('No free frequency in this scan for: %s'
                     % ', '.join('%s (%d)' % m for m in got['missing']))
    if got['tight']:
        lines.append('Little room: the closer spacing of My frequencies was used.')
    for mhz in got['carriers']:
        lines.append('Narrow signal at %.3f MHz: if it is one of your microphones, '
                     'switch it off and scan again.' % mhz)
    if got['picks']:
        s = got['spacing']
        products = ['%s %d' % (intermod.NAMES[k], s[k]) for k in intermod.KEYS[1:] if s.get(k)]
        lines.append('Checked, kHz: carriers %d, products %s' % (s.get('ch_ch') or 0, ', '.join(products) or '-'))
    lines.append('A transmitter that was switched off during the scan is not in it: '
                 'walk the microphones before the show.')
    return '\n'.join(lines)


def report(got, rack, units=2):
    """The text of a result of pick(), one fact a line (translated line by line)."""
    lines = ['%s, receivers: %d' % (rack['name'], units)]
    for unit in range(1, units + 1):
        for p in got['picks']:
            if p['unit'] == unit:
                lines.append('Receiver %d, %s: %.3f MHz' % (unit, p['group'], p['mhz']))
    for p in got['spares']:
        lines.append('Spare, %s: %.3f MHz' % (p['group'], p['mhz']))
    return '\n'.join(lines + [notes(got)])
