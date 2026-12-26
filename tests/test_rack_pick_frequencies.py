"""Scan my rack: frequencies for the receivers of one rack, chosen from a scan
(wwb_scanner/rack.py). The rack of these tests is the Phenyx Pro PTAU-2:
CH 1 tunes 512-536 MHz, CH 2 tunes 537-562 MHz, 25 kHz steps."""
import numpy as np

from wwb_scanner import coordination, intermod, rack

PTAU2 = rack.RACKS['ptau2']
QUIET, LOUD, THRESHOLD = -100., -60., -90.


def scan(lo=510., hi=564.):
    f = np.round(np.arange(int(round(lo * 40)), int(round(hi * 40)) + 1) / 40., 3)
    return f, np.full(f.size, QUIET)


def occupy(f, y, lo, hi, level=LOUD):
    y[(f >= lo - 1e-6) & (f <= hi + 1e-6)] = level


def only_free(f, y, centres, half=0.1):
    """Everything occupied except +-``half`` MHz around each centre: with the
    +-100 kHz channel of the program one frequency fits into each hole."""
    y[:] = LOUD
    for c in centres:
        y[np.abs(f - c) <= half + 1e-6] = QUIET


def mhz(got, key='picks'):
    return [p['mhz'] for p in got[key]]


def test_a_quiet_scan_gives_two_frequencies_for_each_channel_of_two_receivers():
    f, y = scan()
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    ch1 = [p['mhz'] for p in got['picks'] if p['group'] == 'CH 1']
    ch2 = [p['mhz'] for p in got['picks'] if p['group'] == 'CH 2']
    assert len(ch1) == 2 and len(ch2) == 2, got['picks']
    assert all(512. < m < 536. for m in ch1), ch1
    assert all(537. < m < 562. for m in ch2), ch2
    assert got['missing'] == []


def test_every_frequency_is_on_the_25_khz_grid_of_the_receiver():
    f, y = scan()
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    assert all(abs(m * 40. - round(m * 40.)) < 1e-6 for m in mhz(got)), mhz(got)


def test_one_receiver_gets_one_frequency_per_channel():
    f, y = scan()
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=1)
    assert sorted(p['group'] for p in got['picks']) == ['CH 1', 'CH 2']


def test_no_frequency_is_put_on_an_occupied_tv_channel():
    f, y = scan()
    occupy(f, y, 518., 524.)
    occupy(f, y, 542., 548.)
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    assert len(got['picks']) == 4
    for m in mhz(got):
        assert not 517.9 < m < 524.1 and not 541.9 < m < 548.1, mhz(got)


def test_what_was_not_measured_is_never_chosen():
    f, y = scan()
    y[(f >= 511.) & (f <= 530.)] = -140.        # the files' value for "no data"
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    ch1 = [p['mhz'] for p in got['picks'] if p['group'] == 'CH 1']
    assert len(ch1) == 2 and all(m > 530.1 for m in ch1), ch1


def test_a_scan_that_does_not_cover_a_channel_says_what_is_missing():
    f, y = scan(536.5, 564.)
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    assert [p['group'] for p in got['picks']] == ['CH 2', 'CH 2'], got['picks']
    assert got['missing'] == [('CH 1', 2)]


def test_one_free_hole_in_a_channel_gives_one_frequency_and_names_the_other_as_missing():
    f, y = scan()
    occupy(f, y, 510., 536.5)
    y[np.abs(f - 525.) <= 0.1 + 1e-6] = QUIET
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    assert [p['mhz'] for p in got['picks'] if p['group'] == 'CH 1'] == [525.]
    assert len([p for p in got['picks'] if p['group'] == 'CH 2']) == 2
    assert got['missing'] == [('CH 1', 1)]


def test_the_quietest_hole_is_left_out_when_the_other_frequencies_put_a_product_on_it():
    # 2 x 530 - 520 = 540: CH 1 has only 520 and 530, so 540 cannot be used,
    # although it is the quietest hole of CH 2. 546 and 553 are clear of every
    # product of the four (worked out by hand: the nearest is 3 MHz away).
    f, y = scan()
    only_free(f, y, [520., 530., 540., 546., 553.])
    y[np.abs(f - 540.) <= 0.1 + 1e-6] = -120.
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    assert sorted(mhz(got)) == [520., 530., 546., 553.]
    assert got['missing'] == []


def test_a_full_rack_has_no_conflict_in_the_intermodulation_check_of_my_frequencies():
    f, y = scan()
    occupy(f, y, 518., 524.)
    occupy(f, y, 530., 536.)
    occupy(f, y, 548., 554.)
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=4)
    assert len(got['picks']) == 8 and got['missing'] == []
    own = [(p['mhz'], '') for p in got['picks'] + got['spares']]
    assert all(got['spacing'][k] >= intermod.DEFAULT_SPACING[k] for k in intermod.KEYS), got['spacing']
    assert intermod.check(own, got['spacing'])['total'] == 0, intermod.report(own, got['spacing'])
    below = coordination.check_frequencies(f, y, THRESHOLD, own)
    assert all(c['state'] == 'below' for c in below), below


def test_a_hole_at_the_very_end_of_the_tuning_range_is_not_used():
    # the ends of the ranges are not read from a receiver: 512.1 and 535.9 may not be tunable
    f, y = scan()
    only_free(f, y, [512.1, 515., 526., 535.9, 544., 557.])   # no product of the four within 2 MHz
    y[np.abs(f - 512.1) <= 0.1 + 1e-6] = -120.
    y[np.abs(f - 535.9) <= 0.1 + 1e-6] = -120.
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    assert sorted(mhz(got)) == [515., 526., 544., 557.]


def test_room_around_a_frequency_counts_more_than_a_slightly_quieter_gap():
    f, y = scan()
    occupy(f, y, 510., 536.5)
    y[np.abs(f - 515.) <= 0.1 + 1e-6] = -103.          # 200 kHz wide, 3 dB quieter
    y[(f >= 525.) & (f <= 535.)] = QUIET               # 10 MHz wide
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=1)
    ch1 = [p['mhz'] for p in got['picks'] if p['group'] == 'CH 1']
    assert len(ch1) == 1 and 526. <= ch1[0] <= 534., ch1


def test_each_channel_gets_two_spares_that_fit_the_chosen_set():
    f, y = scan()
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    assert [p['group'] for p in got['spares']] == ['CH 1', 'CH 1', 'CH 2', 'CH 2'], got['spares']
    assert len(set(mhz(got, 'spares')) | set(mhz(got))) == 8          # eight different frequencies
    own = [(p['mhz'], '') for p in got['picks'] + got['spares']]       # any of them can be on at once
    assert intermod.check(own, got['spacing'])['total'] == 0, intermod.report(own, got['spacing'])


def test_the_receivers_are_numbered_from_the_lowest_frequency_of_each_channel():
    f, y = scan()
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    for group in ('CH 1', 'CH 2'):
        mine = [(p['unit'], p['mhz']) for p in got['picks'] if p['group'] == group]
        assert [u for u, _ in mine] == [1, 2] and mine[0][1] < mine[1][1], mine


def test_a_narrow_signal_inside_the_rack_is_named_as_a_possible_own_microphone():
    f, y = scan()
    occupy(f, y, 518., 524.)                    # a TV channel: wide, not a microphone
    occupy(f, y, 529.95, 530.05)                # 100 kHz wide: a microphone left on?
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=2)
    assert got['carriers'] == [530.]


def test_the_threshold_is_not_put_on_the_signals_of_an_almost_full_band():
    # 96% of the scan is TV at -60, two holes show the floor at -100: the
    # threshold of Free ranges (a tenth of the scan is taken as quiet) lands
    # above the TV signals and would call the whole band free
    f, y = scan()
    occupy(f, y, 510., 564.)
    y[(f >= 526.) & (f <= 527.)] = QUIET
    y[(f >= 550.) & (f <= 551.)] = QUIET
    assert coordination.suggest_threshold(f, y) == -50.
    assert rack.threshold(f, y) == -90.


def test_the_threshold_of_an_ordinary_scan_is_the_one_of_free_ranges():
    f, y = scan()
    occupy(f, y, 518., 524.)
    assert rack.threshold(f, y) == coordination.suggest_threshold(f, y) == -90.


def test_a_scan_without_measured_points_has_no_threshold():
    f, y = scan()
    y[:] = -140.
    assert rack.threshold(f, y) is None


def test_the_result_says_how_much_of_the_tuning_ranges_is_free():
    # CH 1 (24 MHz) occupied, CH 2 (25 MHz) free: 25 of 49 MHz
    f, y = scan()
    occupy(f, y, 510., 536.5)
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=1)
    assert got['free_percent'] == 51
    assert 'Free in this scan: 51 % of the tuning ranges' in rack.report(got, PTAU2, units=1).split('\n')


# ----- found by an independent review (25.12.2026)
def one_hole_in_ch1(width):
    """CH 1 occupied but one hole from 520 MHz, CH 2 open."""
    f, y = scan()
    occupy(f, y, 511., 536.5)
    y[(f >= 520. - 1e-6) & (f <= 520. + width + 1e-6)] = QUIET
    return f, y


def assert_fits(f, y, got):
    own = [(p['mhz'], '') for p in got['picks'] + got['spares']]
    assert intermod.check(own, got['spacing'])['total'] == 0, intermod.report(own, got['spacing'])
    assert all(c['state'] == 'below' for c in coordination.check_frequencies(f, y, THRESHOLD, own))


def test_a_hole_that_holds_the_channel_only_at_its_edges_is_used_to_its_edges():
    # 520.100 and 520.450 are 350 kHz apart (the closer spacing): both fit into 0.55 MHz, the middle one alone does not
    for units, width in ((2, 0.55), (3, 1.10), (3, 1.20), (4, 1.80)):
        f, y = one_hole_in_ch1(width)
        got = rack.pick(f, y, THRESHOLD, PTAU2, units=units)
        assert got['missing'] == [], (units, width, got['missing'], got['picks'])
        assert len(got['picks']) == 2 * units and got['tight']
        assert_fits(f, y, got)


def test_a_tight_scan_does_not_keep_the_window_waiting():
    import time
    f, y = one_hole_in_ch1(1.5)
    start = time.process_time()
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=4)
    assert time.process_time() - start < 1.5
    assert_fits(f, y, got)


def test_a_second_loud_row_of_the_same_frequency_keeps_its_channel_occupied():
    # a file with two rows for 520.100 MHz: the range of the quiet row is not free
    f, y = scan()
    only_free(f, y, [520., 545.])
    i = int(np.flatnonzero(np.abs(f - 520.1) < 1e-6)[0])
    f2, y2 = np.insert(f, i + 1, f[i]), np.insert(y, i + 1, -40.)
    got = rack.pick(f2, y2, THRESHOLD, PTAU2, units=1)
    assert mhz(got) == [545.] and got['missing'] == [('CH 1', 1)], got


def test_a_small_hole_is_enough_to_see_the_floor():
    f, y = scan()
    occupy(f, y, 510., 564.)
    y[(f >= 526.) & (f <= 526.5)] = QUIET           # 0.5 MHz: less than a fiftieth of the scan
    assert rack.threshold(f, y) == -90.


def test_a_band_full_of_tv_is_judged_by_the_quiet_reference_range_and_gives_nothing():
    # 511-563 is one wall of TV; 608-614 MHz (radio astronomy in the USA: no TV) shows the floor
    lo, hi = PTAU2['floor_reference']
    assert rack.scan_ranges(PTAU2) == [(511., 563.), (608., 614.)]
    fa, ya = scan(511., 563.)
    ya[:] = LOUD
    fb, yb = scan(lo, hi)
    f, y = np.r_[fa, fb], np.r_[ya, yb]
    assert rack.threshold(fa, ya) == -50.           # without the reference the wall is taken as the floor
    threshold = rack.threshold(f, y)
    assert threshold == -90.
    got = rack.pick(f, y, threshold, PTAU2, units=2)
    assert got['picks'] == [] and got['spares'] == [] and got['free_percent'] == 0
    assert got['missing'] == [('CH 1', 2), ('CH 2', 2)]


def test_a_scan_without_a_threshold_gives_nothing():
    f, y = scan()
    y[:] = -140.
    got = rack.pick(f, y, rack.threshold(f, y), PTAU2, units=2)
    assert got['picks'] == [] and got['missing'] == [('CH 1', 2), ('CH 2', 2)]


def test_the_fast_check_of_many_candidates_agrees_with_the_check_of_one_set():
    # rack._fits (numpy, used by the search) against rack.conflict (plain loops, the last word of pick())
    rng = np.random.RandomState(7)
    grid = np.arange(512000, 562001, 25, dtype=np.int64) * 1000
    every = dict((k, 1000 * v) for k, v in dict(ch_ch=350, imd_2t3o=200, imd_2t5o=150, imd_2t7o=100,
                                                imd_2t9o=75, imd_3t3o=100).items())
    widths = [dict((k, 1000 * int(s[k])) for k in intermod.KEYS)
              for s in (rack.WIDE_SPACING, intermod.DEFAULT_SPACING)] + [every]
    compared = 0
    for n in range(60):
        width = widths[n % 3]
        chosen = []
        for hz in rng.permutation(grid)[:400]:
            if len(chosen) < 2 + n % 7 and not rack.conflict(chosen + [int(hz)], width):
                chosen.append(int(hz))
        near = [int(c + d) for c in chosen for d in (-400000, -350000, -200000, -100000, -25000, 0, 25000, 250000)]
        cand = np.array(sorted(set(near) | set(int(h) for h in rng.permutation(grid)[:150])), dtype=np.int64)
        want = np.array([not rack.conflict(chosen + [int(c)], width) for c in cand])
        got = rack._fits(cand, chosen, width)
        assert (got == want).all(), (chosen, cand[got != want][:5], width)
        compared += cand.size
    assert compared > 9000


def test_packing_one_narrow_channel_leaves_the_open_channel_its_best_places():
    f, y = one_hole_in_ch1(1.8)
    got = rack.pick(f, y, THRESHOLD, PTAU2, units=4)
    assert got['missing'] == []
    ch2 = [p['mhz'] for p in got['picks'] if p['group'] == 'CH 2']
    assert min(ch2) >= 538.5, ch2          # 1 MHz and more from the occupied 536.5 and from the end of the range
    assert_fits(f, y, got)
