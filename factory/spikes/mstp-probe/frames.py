#!/usr/bin/env python3
"""Check values of the MS/TP-style frame, written from the polynomials, and two worked frames.

    python3 frames.py                       print the worked frames
    python3 frames.py --ref-crc PATH/crc.c  also compare the 256-entry tables that file lists
                                            (read as numbers; none of it is compiled or run)
"""
import re
import sys

HEADER_POLY = 0x81      # x^8 + x^7 + 1, bit reflected
DATA_POLY = 0x8408      # x^16 + x^12 + x^5 + 1, bit reflected


def crc_step(crc, byte, poly):
    crc ^= byte
    for _ in range(8):
        crc = (crc >> 1) ^ (poly if crc & 1 else 0)
    return crc


def header_crc(data, start=0xFF):
    for b in data:
        start = crc_step(start, b, HEADER_POLY)
    return start


def data_crc(data, start=0xFFFF):
    for b in data:
        start = crc_step(start, b, DATA_POLY)
    return start


def frame(ftype, dst, src, data=b""):
    head = bytes([ftype, dst, src, len(data) >> 8, len(data) & 0xFF])
    out = b"\x55\xff" + head + bytes([header_crc(head) ^ 0xFF])
    if data:
        c = data_crc(data) ^ 0xFFFF
        out += data + bytes([c & 0xFF, c >> 8])
    return out


def main(argv):
    token = frame(0, 5, 3)
    der = frame(5, 5, 2, bytes([0x01, 0x04, 0x00, 0x00, 0x30, 0x39]))
    for name, f in (("token 3->5", token), ("data expecting reply 2->5", der)):
        hcheck = header_crc(f[2:8])
        line = f"{name}: {f.hex(' ')}  header residue {hcheck:02x}"
        if len(f) > 8:
            line += f"  data residue {data_crc(f[8:]):04x}"
        print(line)
    print(f"X.25 check string 123456789 -> {data_crc(b'123456789') ^ 0xFFFF:04x}")
    if len(argv) == 2 and argv[0] == "--ref-crc":
        text = open(argv[1], encoding="ascii").read()
        for name, poly in (("HeaderCRC", HEADER_POLY), ("DataCRC", DATA_POLY)):
            body = re.search(name + r"\[256\] = \{(.*?)\};", text, re.S).group(1)
            table = [int(v, 16) for v in re.findall(r"0x[0-9a-fA-F]+", body)]
            mine = [crc_step(0, i, poly) for i in range(256)]
            same = sum(a == b for a, b in zip(table, mine))
            print(f"{name}: {len(table)} entries listed, {same} equal to the polynomial's")


if __name__ == "__main__":
    main(sys.argv[1:])
