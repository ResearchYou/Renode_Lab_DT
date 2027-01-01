# Does a seed repeat a run?

Written by [repeat_survey.py](../bin/repeat_survey.py) from every run flown more than once on one image: the same digest,
the same tree (`reference`), the same seed. All evidence files of the emulated run are compared byte for byte; Renode's own log,
reports and files with wall-clock times are not evidence and are left out.

| Image name | Images | Pairs of runs | Files compared | Pairs that differ | Which |
|---|---:|---:|---:|---:|---|
| aqualine | 15 | 23 | 161 | 0 |  |
| bms | 10 | 13 | 78 | 0 |  |
| cargolog | 2 | 2 | 8 | 0 |  |
| carpatsat | 16 | 24 | 120 | 0 |  |
| coldgate | 14 | 14 | 98 | 0 |  |
| garavoce | 9 | 16 | 96 | 0 |  |
| ghosttag | 11 | 11 | 106 | 0 |  |
| gridsync | 10 | 13 | 117 | 0 |  |
| halo | 2 | 2 | 2 | 0 |  |
| medpanel | 8 | 9 | 18 | 0 |  |
| meterlink | 12 | 14 | 28 | 0 |  |
| partisafe | 8 | 8 | 24 | 0 |  |
| pinvault | 13 | 20 | 56 | 0 |  |
| pressguard | 6 | 7 | 42 | 0 |  |
| quakenet | 19 | 22 | 33 | 0 |  |
| quiettick | 11 | 25 | 50 | 0 |  |
| skypatch | 6 | 13 | 91 | 9 | `sp13-l1b`: reference@s11 (driver.log, n0.log, n1.log, n3.log, n4.log); `sp21-l1`: reference@s11, reference@s11, reference@s139, reference@s61005, reference@s61012, reference@s61013, reference@s61015, reference@s61016 (driver.log, n0.log, n1.log, n2.log, n3.log, n4.log) |
| slidestage | 6 | 6 | 12 | 0 |  |
| stackwatch | 4 | 12 | 36 | 0 |  |
| steadycut | 1 | 3 | 6 | 0 |  |
| tidemark | 12 | 14 | 84 | 0 |  |
| timecage | 6 | 12 | 48 | 0 |  |
| turnkeeper | 10 | 18 | 54 | 0 |  |
| undaverde | 22 | 26 | 488 | 0 |  |
| underdeck | 18 | 27 | 165 | 0 |  |
| vangate | 13 | 19 | 171 | 0 |  |
| yubikey | 7 | 8 | 28 | 0 |  |
| all | 271 | 381 | 2220 | 9 | |
