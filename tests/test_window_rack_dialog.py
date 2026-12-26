"""Bands > Scan my rack in the window: frequencies from the scan on the graph,
and the one button that scans the tuning ranges of the rack and then chooses."""
import os

from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]

COMMON = r'''
TV = ((518., 524.), (542., 548.))

def picks():
    return [r for r in js('rackDialog.rows') if not r['spare']]

def in_tv(mhz):
    return any(lo - 0.1 < mhz < hi + 0.1 for lo, hi in TV)
'''

SAVED = COMMON + r'''
with open('scan.csv', 'w') as f:
    for i in range(2161):
        mhz = round(510 + 0.025 * i, 3)
        f.write('%.3f,%.1f\n' % (mhz, -60 if any(lo <= mhz <= hi for lo, hi in TV) else -100))
js('chartWrapper.loadFromFile(%s)' % json.dumps(
    QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)

js('rackDialog.open()'); pump(0.5)
assert js('rackDialog.rows.length') == 0, 'nothing is chosen before it is asked for'
js('rackDialog.pickFromGraph()'); pump(0.5)
got = picks()
assert [(r['who'], r['group']) for r in got] == [
    ('Receiver 1', 'CH 1'), ('Receiver 1', 'CH 2'), ('Receiver 2', 'CH 1'), ('Receiver 2', 'CH 2')], got
for r in got:
    lo, hi = (512., 536.) if r['group'] == 'CH 1' else (537., 562.)
    assert lo < float(r['mhz']) < hi and not in_tv(float(r['mhz'])), r
assert [r['group'] for r in js('rackDialog.rows') if r['spare']] == ['CH 1', 'CH 1', 'CH 2', 'CH 2']
assert 'Receiver 1, CH 1: %s MHz' % got[0]['mhz'] in js('rackDialog.reportText')      # what Copy takes
# under the big list only what the list does not say
notes = js('rackDialog.notesText').split('\n')
assert notes[0] == 'Free in this scan: 75 % of the tuning ranges' and not any('Receiver' in n or 'Spare' in n for n in notes), notes
# the window is wide enough for its buttons
dialog = [i for i in items('rackScan')][0]
assert dialog.mapToItem(None, QtCore.QPointF(dialog.width(), 0)).x() <= js('rackDialog.x + rackDialog.width'), 'the scan button stays inside the window'

# the threshold the choice was made with is the line on the graph
assert js('freeDialog.threshold') == -90
assert items('thresholdLine')[0].isVisible()

# one receiver in the rack: two frequencies
js('rackDialog.setUnits(1)'); pump(0.3)
assert [(r['who'], r['group']) for r in picks()] == [('Receiver 1', 'CH 1'), ('Receiver 1', 'CH 2')], picks()

# a threshold under the floor (set on the graph): nothing is free, and it says so
js('freeDialog.setThreshold(-105)'); pump(0.3)
assert picks() == [] and 'No free frequency in this scan for: CH 1 (1), CH 2 (1)' in js('rackDialog.reportText'), \
    js('rackDialog.reportText')
js('freeDialog.setThreshold(-90)'); pump(0.3)
assert len(picks()) == 2

# the chosen frequencies become My frequencies (marks on the graph, Watch, the intermodulation check)
js('bandSettings.own = "600.000 Old"')
js('rackDialog.useAsOwn()'); pump(0.3)
own = js('bandSettings.own').split('\n')
assert own == ['%s Receiver 1 CH 1' % picks()[0]['mhz'], '%s Receiver 1 CH 2' % picks()[1]['mhz']], own
assert js('chartWrapper.ownFrequencies.length') == 2

js('language.select("rus")'); pump(0.5)
assert 'Приёмник 1, CH 1:' in js('rackDialog.reportText'), js('rackDialog.reportText')
js('language.select("eng")')
js('rackDialog.setUnits(2)'); js('bandSettings.own = ""'); js('rackDialog.close()'); js('freeDialog.hideThreshold()')
print('rack saved ok', flush=True)
'''


def test_scan_my_rack_chooses_from_the_scan_on_the_graph(tmpdir):
    r = _child(HEAD + SAVED, tmpdir)
    assert r.returncode == 0 and 'rack saved ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])


# the simulated dongle of tests/sim.py: noise, two TV channels
FAKE = r'''
import sys, types
sys.path.insert(0, %r)
import sim

class Fake(sim.FakeRtlSdr):
    gain_values = sim.R828D_GAINS
    def __init__(self, device_index=0, serial_number=None, device_serial=None, **kw):
        kw.setdefault('air', sim.Air(noise=0.02).band(518e6, 524e6, 0.3).band(542e6, 548e6, 0.3))
        sim.FakeRtlSdr.__init__(self, serial_number=serial_number, **kw)
    @staticmethod
    def get_device_serial_addresses():
        return ['00000001']
    @staticmethod
    def get_device_index_by_serial(serial):
        return 0
    def get_tuner_type(self):
        return 6

fake_mod = types.ModuleType('rtlsdr')
fake_mod.RtlSdr = Fake
sys.modules['rtlsdr'] = fake_mod
''' % os.path.dirname(os.path.abspath(__file__))

LIVE = COMMON + r'''
js('device_config.refreshDevices()'); pump(0.5)
js('scanConfig.scanRanges = "[[470, 480], [600, 610]]"')        # ranges left from Bands
js('rackDialog.open()'); pump(0.3)
js('rackDialog.startScan()'); pump(0.5)
# the tuning ranges and the quiet reference range, not what was left from Bands
assert json.loads(js('scanConfig.scanRanges')) == [[511, 563], [608, 614]], js('scanConfig.scanRanges')
assert js('scanConfig.startFreq') == 511 and js('scanConfig.endFreq') == 614, \
    (js('scanConfig.startFreq'), js('scanConfig.endFreq'))
assert js('scanControls.scanRunning'), 'the button starts the scan itself'
assert js('rackDialog.rows.length') == 0
end = time.time() + 240
while time.time() < end and (js('scanControls.scanRunning') or not js('rackDialog.rows.length')):
    pump(0.25)
got = picks()
assert len(got) == 4, (got, js('rackDialog.reportText'), js('rackDialog.note'))
for r in got:
    assert not in_tv(float(r['mhz'])), (r, js('rackDialog.reportText'))
assert items('thresholdLine')[0].isVisible()
pump(3.0)                                   # the scan is saved to the history after it ends
assert picks() == got, 'the list stays while its scan is on the graph'
assert not js('rackDialog.waiting') and js('rackDialog.note') == ''
js('rackDialog.close()'); js('freeDialog.hideThreshold()')
print('rack live ok', flush=True)
'''


def test_the_scan_button_scans_the_tuning_ranges_and_then_chooses(tmpdir):
    r = _child(FAKE + HEAD + LIVE, tmpdir, timeout=400)
    assert r.returncode == 0 and 'rack live ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])


NO_DONGLE = r'''
js('rackDialog.open()'); pump(0.3)
js('rackDialog.startScan()')
end = time.time() + 20
while time.time() < end and js('rackDialog.note') == '':
    pump(0.25)
assert not js('scanControls.scanRunning')
assert js('rackDialog.note') == 'The scan did not start: see the status line.', js('rackDialog.note')
assert not js('rackDialog.waiting')
js('rackDialog.close()')
print('rack no dongle ok', flush=True)
'''


def test_without_a_dongle_the_window_says_that_the_scan_did_not_start(tmpdir):
    r = _child(HEAD + NO_DONGLE, tmpdir)
    assert r.returncode == 0 and 'rack no dongle ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
