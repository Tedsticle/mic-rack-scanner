"""Scan my rack from a saved scan: the frequencies for the receivers of a rack.

    python tools/rack_pick.py scan.sdb3                  two receivers (four channels)
    python tools/rack_pick.py scan.csv --units 1         one receiver
    python tools/rack_pick.py scan.csv --threshold -92   own threshold, dBFS/Hz of the scan

Reads what File > Import reads (WWB .sdb/.sdb2/.sdb3, CSV). Needs no dongle.
Exit code 1: a channel is left without a frequency."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wwb_scanner import coordination, rack                         # noqa: E402
from wwb_scanner.scan_objects.spectrum import Spectrum             # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description='Frequencies for a rack from a saved scan.')
    parser.add_argument('scan')
    parser.add_argument('--rack', default='ptau2', choices=sorted(rack.RACKS))
    parser.add_argument('--units', type=int, default=2, help='receivers in the rack')
    parser.add_argument('--threshold', type=float, help='dB of the scan; default: suggested from the scan')
    args = parser.parse_args(argv)
    spectrum = Spectrum.import_from_file(args.scan)
    data = spectrum.sample_data.data
    freqs, levels = data['frequency'], data['dbFS']
    threshold = args.threshold
    if threshold is None:
        threshold = rack.threshold(freqs, levels)
        if threshold is None:
            print('This scan has no measured points.')
            return 1
    model = rack.RACKS[args.rack]
    lo, hi = rack.scan_span(model)
    print('Scan %.3f-%.3f MHz, needed %.3f-%.3f MHz, threshold %.1f' % (
        float(min(freqs)), float(max(freqs)), lo, hi, threshold))
    unreliable, _weak = coordination.sensitivity_marks(spectrum)
    got = rack.pick(freqs, levels, threshold, model, units=args.units, unreliable=unreliable)
    print(rack.report(got, model, units=max(1, min(args.units, model['max_units']))))
    return 1 if got['missing'] else 0


if __name__ == '__main__':
    sys.exit(main())
