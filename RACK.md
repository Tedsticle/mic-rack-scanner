# Scan my rack

This copy of [WWB Scanner](https://github.com/IharBild/rtlsdr-wwb-scanner) (GPL-2.0) adds one thing:
**Bands > Scan my rack...** (Ctrl+M). One button scans the tuning ranges of a Phenyx Pro PTAU-2 rack with
an RTL-SDR dongle and gives every channel a frequency to dial in. No internet, no Wireless Workbench.

Everything else in the program is unchanged, including export to Wireless Workbench.

## At the venue

1. Put the rack where it will live for the show. Plug the dongle into the laptop.
2. **Switch the microphones of the rack off.** A microphone that is on looks like an occupied frequency.
3. Open the program, press **Ctrl+M**, set how many receivers are in the rack (1 to 4).
4. Press **Scan 511-563 MHz and choose**. The scan takes well under a minute. It also scans 608-614 MHz,
   a range with no TV in the USA, to see how quiet "quiet" is in this room.
5. Dial the big numbers into the receivers with the Tune function, then sync the microphones.
6. Walk the stage with the microphones on before the show. The scan only knows what was on the air while it ran.

What the window shows:

- **Receiver 1, CH 1** and so on: the frequencies to use. CH 1 tunes 512-536 MHz, CH 2 tunes 537-562 MHz.
- **Spare**: two more per channel that fit the whole set. Use one if a frequency turns out bad.
- **Free in this scan**: how much of the tuning ranges is free. A low number means a crowded room.
- **Narrow signal at ...**: something that looks like a microphone. If it is yours, switch it off and scan again.
- **No free frequency in this scan for ...**: the scan has no room for that many channels.
- The green line on the graph is the threshold: everything under it counts as free. **Edit** above the graph
  changes it, and the frequencies follow.
- **To My frequencies** draws the result on the graph and puts it into View > Watch frequencies.
- **From the scan on the graph** chooses from a saved or imported scan, without a dongle.

Set the country once in **Bands > Systems and country...** (the program starts with Poland), so the TV channel
numbers on the graph are the local ones.

## How it chooses

- A frequency must lie in a range the scan shows as free, with 100 kHz of free spectrum on both sides.
  What was not measured is never free.
- It stays 300 kHz inside the ends of each tuning range.
- The set has no intermodulation conflict: carriers 600 kHz apart, 2T3O products 250 kHz away, 2T5O 100 kHz,
  3T3O 150 kHz. When the room has no space for that, it uses the program's closer spacing (350 / 200 / 100)
  and says "Little room".
- Among what fits, it prefers room around the frequency, then a low level, then distance from the other choices.
  A channel with only a narrow hole is packed to the edge of the hole instead, so that everything fits.
- "Free" means under the threshold, and the threshold is 10 dB above the quietest
  part of the scan. 250 kHz of empty spectrum anywhere in the scan are enough to find it; the 608-614 MHz range
  is scanned for that. A scan that is one wall of signals from end to end has no floor to find: then the line
  on the graph sits above the signals, and it has to be set by hand (**Edit**).

## Install on Windows (until there is a packaged build)

Python 3.13 or newer from python.org, then in a console opened in this folder:

```bat
py -m venv C:\wwb-scanner
C:\wwb-scanner\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -c constraints.txt .
python drivers\rtlsdr-scanner-v8\install_dll.py
C:\wwb-scanner\Scripts\wwb_scanner-ui
```

The dongle needs the WinUSB driver once per PC (Zadig): see [README.md](README.md), Quick start, step 2.

**Antenna warning** (from the original program): receivers and antenna distributors can put 10-15 V on the
antenna line. That can destroy the dongle. Give the dongle its own antenna, or use a DC block.

## From a saved scan, without the window

```bat
python tools\rack_pick.py venue.sdb3
python tools\rack_pick.py venue.csv --units 1
```

## Not checked yet

Nothing here has run with a real dongle or a real PTAU-2.

- The tuning limits are the maker's published table (CH 1 512-536, CH 2 537-562 MHz). The table also says
  1000 steps of 25 kHz per channel, which is 25 MHz and not 24, so one of the numbers is off. Read the lowest
  and highest frequency of each channel from the receiver and correct `RACKS` in `wwb_scanner/rack.py`.
- The spacings are this program's choices. The selectivity of the receivers was never measured.
- That the dongle is as sensitive at 608-614 MHz as in the tuning ranges was not measured.
- The scan was tested with the simulated dongle of the test suite and with saved scan files.
- The upstream program was tested with a dongle on Windows 11 only.

For the first shows, check the result against Wireless Workbench: export the scan (File > Export), import it
there, enter the frequencies and run its analysis.

## For developers

- `wwb_scanner/rack.py`: the choice (no Qt). `wwb_scanner/ui/pyside/qml/RackDialog.qml`: the window.
- Tests: `tests/test_rack_pick_frequencies.py`, `tests/test_rack_report_and_console.py`,
  `tests/test_window_rack_dialog.py`. Run everything with `python tools/check.py --full`.
- Another rack: add an entry to `RACKS` and set `DEFAULT`.
