import math, struct, sys
# 10 s at 100 Hz: x = 100 mg 1 Hz sine, y = k mg, z = 1000 mg (+50 mg from k=500). Values in micro-g.
rows = []
for k in range(1000):
    x = round(100000 * math.sin(2 * math.pi * k / 100))
    y = k * 1000
    z = 1000000 + (50000 if k >= 500 else 0)
    rows.append((x, y, z))
with open(sys.argv[1], 'w') as f:
    f.write('x,y,z\n')
    for r in rows:
        f.write('%d,%d,%d\n' % r)
# struct encoding from the qn-sp3 plan, for comparison with csv2resd
n = len(rows)
blob = b'RESD' + bytes([1, 0, 0, 0])
blob += struct.pack('<BHHQ', 2, 2, 0, 16 + 8 + 12 * n)
blob += struct.pack('<QQQ', 0, 10000000, 0)
for r in rows:
    blob += struct.pack('<iii', *r)
open(sys.argv[2], 'wb').write(blob)
