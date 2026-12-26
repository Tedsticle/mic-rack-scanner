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
        # scanned too, to see the floor of the receiver: 608-614 MHz is kept for radio astronomy in the
        # USA and has no TV, while 512-562 MHz can be one wall of TV. # TODO-HW: that the dongle is as
        # sensitive there as in the tuning ranges was not measured
        floor_reference=(608., 614.),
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
FLOOR_POINTS = 10           # the floor is this many points from the quietest one: see threshold()
SPARES = 2                  # per channel
TRIED_PER_SLOT = 12         # best candidates tried for one frequency before the search steps back
SEARCH_NODES = 300          # steps of one search
ROOMY_PER_UNIT = 40         # candidates for one frequency (1 MHz of them): the channel is not narrow
PICK_NODES = 1500           # steps of all searches of one pick(): the window waits for them


def scan_span(rack):
    """(lo, hi) MHz around the tuning ranges of this rack."""
    return (min(g['lo'] for g in rack['groups']) - SCAN_MARGIN_MHZ,
            max(g['hi'] for g in rack['groups']) + SCAN_MARGIN_MHZ)


def scan_ranges(rack):
    """[(lo, hi)] MHz to scan for this rack: the tuning ranges and the quiet reference range."""
    ranges = [scan_span(rack)]
    if rack.get('floor_reference'):
        ranges.append(tuple(rack['floor_reference']))
    return ranges


def threshold(freqs, levels):
    """The threshold for pick(), None without measured points: MARGIN_DB of
    coordination.py above the floor, and the floor is the FLOOR_POINTS-th
    quietest point of the scan. Free ranges takes a tenth of the scan as quiet;
    the tuning ranges of a rack can be almost full of TV, and then that
    threshold lies above the TV signals and everything looks free. Here 250 kHz
    of floor anywhere in the scan are enough, and scan_ranges() adds a range
    that has no TV. A scan that shows the floor nowhere still gets a threshold
    above its signals: the line on the graph shows it."""
    f, y, have = coordination._arrays(freqs, levels)
    if not have.any():
        return None
    low = np.sort(y[have])
    floor = low[min(FLOOR_POINTS, low.size) - 1]
    return float(round(2. * (floor + coordination.MARGIN_DB)) / 2.)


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


def _fits(cand, chosen, width):
    """Mask over ``cand`` (Hz, an int64 array): True where the frequency can
    join ``chosen`` (Hz, itself without a conflict) and conflict() stays
    False. The same rules as conflict(), for many candidates at once."""
    ok = np.ones(cand.size, dtype=bool)
    for s in chosen:
        ok &= np.abs(cand - s) >= max(width['ch_ch'], 1)
    for kind, m in intermod.ORDERS:
        w = width[kind]
        if not w:
            continue
        for a in chosen:
            first, second = m * cand - (m - 1) * a, m * a - (m - 1) * cand     # the candidate as a source
            for v in chosen:
                if v != a:
                    ok &= np.abs(cand - (m * a - (m - 1) * v)) >= w            # as the victim of a and v
                    ok &= (np.abs(v - first) >= w) & (np.abs(v - second) >= w)
    w = width['imd_3t3o']
    if w:                               # a + b - v on the candidate; the candidate as a source is the same sum
        for i, a in enumerate(chosen):
            for b in chosen[i + 1:]:
                for v in chosen:
                    if v != a and v != b:
                        ok &= np.abs(cand - (a + b - v)) >= w
    return ok


def _candidates(f, y, have, free, group, step_khz, threshold):
    """dict(hz, mhz, base, centre) of one channel, arrays in the order of the
    frequency: every frequency of its tuning grid whose channel lies in a free
    range, was measured in all its points and stays under the threshold.
    ``base``: up to 10 for the room to the nearest edge of that range and up
    to 10 for the level below the threshold."""
    half = coordination.OWN_HALF_WIDTH_MHZ
    hz, base, centre = [], [], []
    for r in free:
        lo = max(r['lo'] + half, group['lo'] + EDGE_MHZ)
        hi = min(r['hi'] - half, group['hi'] - EDGE_MHZ)
        first = int(np.ceil(lo * 1000. / step_khz - 1e-3))
        last = int(np.floor(hi * 1000. / step_khz + 1e-3))
        for k in range(first, last + 1):
            mhz = k * step_khz / 1000.
            a = int(np.searchsorted(f, mhz - half - 1e-6, side='left'))
            b = int(np.searchsorted(f, mhz + half + 1e-6, side='right'))
            if b <= a or not have[a:b].all():
                continue
            margin = threshold - float(y[a:b].max())
            if margin <= 0.:            # a second row of one frequency can lie over a free range
                continue
            clear = min(mhz - r['lo'], r['hi'] - mhz) * 1000.
            hz.append(k * step_khz * 1000)
            base.append(10. * min(clear, CLEAR_CAP_KHZ) / CLEAR_CAP_KHZ
                        + 10. * min(margin, MARGIN_CAP_DB) / MARGIN_CAP_DB)
            centre.append(abs(mhz - (r['lo'] + r['hi']) / 2.))
    order = np.argsort(np.asarray(hz, dtype=np.int64), kind='stable')
    hz = np.asarray(hz, dtype=np.int64)[order]
    return dict(hz=hz, mhz=np.round(hz / 1e6, 4), base=np.asarray(base)[order],
                centre=np.round(np.asarray(centre)[order], 4))


def _best_first(c, chosen, ok):
    """Indexes of the candidates ``ok``: room and level, then away from what
    is chosen already, then the middle of its free range."""
    ix = np.flatnonzero(ok)
    if not ix.size:
        return ix
    away = np.full(ix.size, SPREAD_CAP_MHZ)
    if chosen:
        away = np.abs(c['hz'][ix][:, None] - np.asarray(chosen, dtype=np.int64)[None, :]).min(axis=1) / 1e6
    score = np.round(c['base'][ix] + 5. * np.minimum(away, SPREAD_CAP_MHZ) / SPREAD_CAP_MHZ, 3)
    return ix[np.lexsort((c['mhz'][ix], c['centre'][ix], -score))]


def _search(cands, counts, width, mode, budget):
    """[(group, index of the candidate)] with counts[g] frequencies in every
    group, or None. ``mode`` 'best': the best candidates first (the usual
    case, a few steps). 'up' and 'down': a channel with few candidates is
    filled in the order of the frequency, packed to one end of its free ranges:
    what finds room where a channel has only a narrow hole. ``budget``: [steps left] of the whole pick()."""
    order = sorted(range(len(cands)), key=lambda g: (cands[g]['hz'].size, g))       # the scarce channel first
    slots = [g for g in order for _ in range(counts[g])]
    left = [min(SEARCH_NODES, budget[0])]

    def step(at, chosen, last):
        if at == len(slots):
            return []
        if left[0] <= 0:
            return None
        left[0] -= 1
        budget[0] -= 1
        g = slots[at]
        c = cands[g]
        ok = _fits(c['hz'], chosen, width)
        if mode == 'best' or c['hz'].size >= ROOMY_PER_UNIT * counts[g]:
            tries = _best_first(c, chosen, ok)[:TRIED_PER_SLOT]
        else:
            if at and slots[at - 1] == g:           # one order inside a channel: no set is tried twice
                ok &= (c['hz'] > last) if mode == 'up' else (c['hz'] < last)
            tries = np.flatnonzero(ok)
            if mode == 'down':
                tries = tries[::-1]
        for i in tries:
            rest = step(at + 1, chosen + [int(c['hz'][i])], int(c['hz'][i]))
            if rest is not None:
                return [(g, int(i))] + rest
        return None

    return step(0, [], 0)


def _room(c, units, width, budget):
    """How many frequencies (up to ``units``) one channel holds by itself."""
    for count in range(min(units, int(c['hz'].size)), 0, -1):
        if _search([c], [count], width, 'up', budget) is not None:
            return count
    return 0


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
    together), so that any can replace a frequency that turns out bad.
    ``missing``: what the scan has no room for. ``tight``: the wide spacing did
    not fit, the one of My frequencies was used. ``threshold`` None (a scan
    without measured points): nothing is free."""
    f, y, have = coordination._arrays(freqs, levels)
    groups = rack['groups']
    units = max(1, min(int(units), rack.get('max_units', 4)))
    free = []
    if f.size and threshold is not None:
        free = coordination.free_ranges(f, y, threshold, 2. * coordination.OWN_HALF_WIDTH_MHZ,
                                        unreliable)['free']
    cands = [_candidates(f, y, have, free, g, rack['step_khz'], threshold) for g in groups]
    widths = [(tight, spacing, dict((k, int(spacing.get(k, 0)) * 1000) for k in intermod.KEYS))
              for tight, spacing in ((False, WIDE_SPACING), (True, intermod.DEFAULT_SPACING))]
    budget = [PICK_NODES]
    room = [[_room(c, units, width, budget) for c in cands] for _, _, width in widths]
    counts = list(room[1])              # the closer spacing holds at least what the wide one does
    found, tight, spacing, width = None, False, WIDE_SPACING, widths[0][2]
    while found is None and sum(counts):
        for n, (tight, spacing, width) in enumerate(widths):
            if any(want > has for want, has in zip(counts, room[n])):
                continue
            for mode in ('best', 'up', 'down'):
                found = _search(cands, counts, width, mode, budget)
                if found is not None:
                    break
            if found is not None:
                break
        if found is None:               # the channels do not fit together: one frequency less
            most = max(counts)
            counts[max(g for g in range(len(counts)) if counts[g] == most)] -= 1
    chosen, kept = [], []
    for g, i in found or []:            # conflict() has the last word, frequency by frequency
        hz = int(cands[g]['hz'][i])
        if not conflict(chosen + [hz], width):
            chosen.append(hz)
            kept.append((g, i))
    picks, missing = [], []
    for g, group in enumerate(groups):
        mine = sorted(float(cands[g]['mhz'][i]) for at, i in kept if at == g)
        picks += [dict(mhz=m, group=group['name'], unit=n + 1) for n, m in enumerate(mine)]
        if len(mine) < units:
            missing.append((group['name'], units - len(mine)))
    extra = []
    for _ in range(max(0, int(spares)) if picks else 0):
        for g, group in enumerate(groups):
            c = cands[g]
            for i in _best_first(c, chosen, _fits(c['hz'], chosen, width))[:1]:
                if not conflict(chosen + [int(c['hz'][i])], width):
                    chosen.append(int(c['hz'][i]))
                    extra.append(dict(mhz=float(c['mhz'][i]), group=group['name']))
    names = [g['name'] for g in groups]
    extra.sort(key=lambda p: names.index(p['group']))      # by channel, the better spare first
    return dict(picks=picks, spares=extra, missing=missing, spacing=dict(spacing),
                tight=bool(tight and picks), free_percent=_free_percent(free, groups),
                carriers=carriers(f, y, threshold, rack) if threshold is not None else [])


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
    units = max(1, min(int(units), rack.get('max_units', 4)))
    lines = ['%s, receivers: %d' % (rack['name'], units)]
    for unit in range(1, units + 1):
        for p in got['picks']:
            if p['unit'] == unit:
                lines.append('Receiver %d, %s: %.3f MHz' % (unit, p['group'], p['mhz']))
    for p in got['spares']:
        lines.append('Spare, %s: %.3f MHz' % (p['group'], p['mhz']))
    return '\n'.join(lines + [notes(got)])
