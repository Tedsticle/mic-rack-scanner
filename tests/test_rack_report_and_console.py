"""Scan my rack: the text of the result and the console tool that reads a saved scan."""
import os
import subprocess
import sys

import numpy as np

from wwb_scanner import rack

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PTAU2 = rack.RACKS['ptau2']


def holes(centres, lo=510., hi=564.):
    f = np.round(np.arange(int(round(lo * 40)), int(round(hi * 40)) + 1) / 40., 3)
    y = np.full(f.size, -60.)
    for c in centres:
        y[np.abs(f - c) <= 0.1 + 1e-6] = -100.
    return f, y


def test_the_report_names_receiver_channel_and_frequency_one_per_line():
    f, y = holes([520., 530., 546., 553.])
    text = rack.report(rack.pick(f, y, -90., PTAU2, units=2), PTAU2, units=2)
    lines = text.split('\n')
    assert lines[0] == 'Phenyx Pro PTAU-2, receivers: 2'
    assert lines[1:5] == ['Receiver 1, CH 1: 520.000 MHz', 'Receiver 1, CH 2: 546.000 MHz',
                          'Receiver 2, CH 1: 530.000 MHz', 'Receiver 2, CH 2: 553.000 MHz'], lines
    assert not any(line.startswith('Spare') for line in lines)        # no fifth hole
    assert lines[-1] == 'A transmitter that was switched off during the scan is not in it: ' \
                        'walk the microphones before the show.'


def test_the_report_says_what_the_scan_has_no_room_for():
    f, y = holes([520., 546., 553.])
    text = rack.report(rack.pick(f, y, -90., PTAU2, units=2), PTAU2, units=2)
    assert 'Receiver 1, CH 1: 520.000 MHz' in text
    assert 'No free frequency in this scan for: CH 1 (1)' in text.split('\n')


def test_the_report_asks_to_switch_off_a_microphone_that_may_be_in_the_scan():
    f, y = holes([520., 530., 546., 553.])
    y[:] = np.where(y == -60., -100., -100.)
    y[np.abs(f - 541.) <= 0.05 + 1e-6] = -60.
    text = rack.report(rack.pick(f, y, -90., PTAU2, units=2), PTAU2, units=2)
    assert 'Narrow signal at 541.000 MHz: if it is one of your microphones, ' \
           'switch it off and scan again.' in text.split('\n')


def test_the_console_tool_reads_a_saved_scan_and_prints_the_frequencies(tmpdir):
    f, y = holes([520., 530., 546., 553.])
    path = str(tmpdir.join('venue.csv'))
    with open(path, 'w') as out:
        out.write(''.join('%.3f,%.1f\n' % (a, b) for a, b in zip(f, y)))
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rack_pick.py'), path,
                        '--threshold', '-90'], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    assert 'Receiver 2, CH 2: 553.000 MHz' in r.stdout.split('\n'), r.stdout


def test_the_console_tool_ends_with_an_error_when_a_channel_has_no_frequency(tmpdir):
    f, y = holes([520., 530.])
    path = str(tmpdir.join('venue.csv'))
    with open(path, 'w') as out:
        out.write(''.join('%.3f,%.1f\n' % (a, b) for a, b in zip(f, y)))
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'rack_pick.py'), path,
                        '--threshold', '-90'], capture_output=True, text=True, timeout=120)
    assert r.returncode == 1 and 'No free frequency in this scan for: CH 2 (2)' in r.stdout, (r.stdout, r.stderr)


def test_the_notes_are_the_report_without_the_lines_of_the_frequencies():
    f, y = holes([520., 530., 546., 553.])
    got = rack.pick(f, y, -90., PTAU2, units=2)
    report, notes = rack.report(got, PTAU2, units=2).split('\n'), rack.notes(got).split('\n')
    assert report[:5] == ['Phenyx Pro PTAU-2, receivers: 2', 'Receiver 1, CH 1: 520.000 MHz',
                          'Receiver 1, CH 2: 546.000 MHz', 'Receiver 2, CH 1: 530.000 MHz',
                          'Receiver 2, CH 2: 553.000 MHz']
    assert report[5:] == notes and notes[0] == 'Free in this scan: 2 % of the tuning ranges'
