#!/usr/bin/env python3
"""Read and write Renode RESD files with acceleration blocks (pure standard library).

The image's ``csv2resd.py`` needs the ``construct`` module, which the image lacks, so this
module builds the same bytes with ``struct``. Layout (all little-endian), from the image's
``/opt/renode/tools/csv2resd/grammar.py`` and its ``LIS2DW12.robot`` test:

    header: b"RESD", u8 version 1, 3 zero bytes
    block:  u8 0x02 (constant frequency), u16 0x0002 (acceleration), u16 channel,
            u64 data_size (16 + 12 n: times and samples, not the metadata), u64 start_time (ns),
            u64 period (ns), u64 metadata_size (0), then n samples of i32 x, i32 y, i32 z in micro-g.

Start times are relative to the moment the feed is registered, so a file fed before the
first ``RunFor`` plays from virtual time 0.

Usage::

    from resd import read_acceleration, write_acceleration
    write_acceleration("const.resd", [(500000, -250000, 1000000)] * 1000)
    blocks = read_acceleration("const.resd")
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

MAGIC = b"RESD"
VERSION = 1
BLOCK_TYPE_CONSTANT_FREQUENCY = 0x02
SAMPLE_TYPE_ACCELERATION = 0x0002
SAMPLE_SIZE = 12
METADATA_SIZE = 0
# A constant-frequency block always writes the start time and the period, whatever the
# number of samples.
SUBHEADER_SIZE = 16
PERIOD_NS_100HZ = 10_000_000

FILE_HEADER = struct.Struct("<4sB3x")
# type, sample type, channel, data_size, then (decoded separately) start time and period
BLOCK_FIXED = struct.Struct("<BHHQ")
BLOCK_TIMES = struct.Struct("<QQ")
SAMPLE = struct.Struct("<iii")


@dataclass(frozen=True)
class AccelerationBlock:
    channel: int
    start_time_ns: int
    period_ns: int
    samples_ug: list[tuple[int, int, int]]


def encode(samples_ug: Iterable[tuple[int, int, int]], *, period_ns: int = PERIOD_NS_100HZ,
           start_time_ns: int = 0, channel: int = 0) -> bytes:
    """Return one whole RESD file holding the samples in a single acceleration block."""
    samples = [(int(x), int(y), int(z)) for x, y, z in samples_ug]
    if not 0 <= channel <= 0xFFFF:
        raise ValueError(f"channel {channel} does not fit in u16")
    if period_ns <= 0:
        raise ValueError(f"period {period_ns} ns must be positive")
    data_size = SUBHEADER_SIZE + METADATA_SIZE + SAMPLE_SIZE * len(samples)
    out = bytearray(FILE_HEADER.pack(MAGIC, VERSION))
    out += BLOCK_FIXED.pack(BLOCK_TYPE_CONSTANT_FREQUENCY, SAMPLE_TYPE_ACCELERATION, channel,
                            data_size)
    out += BLOCK_TIMES.pack(start_time_ns, period_ns)
    out += struct.pack("<Q", METADATA_SIZE)
    for x, y, z in samples:
        out += SAMPLE.pack(x, y, z)
    return bytes(out)


def write_acceleration(path: str | Path, samples_ug: Iterable[tuple[int, int, int]], *,
                       period_ns: int = PERIOD_NS_100HZ) -> Path:
    """Write ``samples_ug`` to ``path`` as one 100 Hz acceleration block starting at 0."""
    path = Path(path)
    path.write_bytes(encode(samples_ug, period_ns=period_ns))
    return path


def parse(data: bytes) -> list[AccelerationBlock]:
    """Split a RESD file into its acceleration blocks; raise ``ValueError`` when malformed."""
    if len(data) < FILE_HEADER.size:
        raise ValueError("file shorter than a RESD header")
    magic, version = FILE_HEADER.unpack_from(data, 0)
    if magic != MAGIC:
        raise ValueError(f"bad magic {magic!r}")
    if version != VERSION:
        raise ValueError(f"unsupported RESD version {version}")
    blocks: list[AccelerationBlock] = []
    pos = FILE_HEADER.size
    while pos < len(data):
        # data_size counts the start time, the period and the samples; the metadata size field
        # and the metadata sit between them and are not counted (the image's csv2resd writes
        # 0x1c for one sample: 16 + 12).
        block_at = pos
        if pos + BLOCK_FIXED.size + BLOCK_TIMES.size + 8 > len(data):
            raise ValueError(f"truncated block header at {pos}")
        block_type, sample_type, channel, data_size = BLOCK_FIXED.unpack_from(data, pos)
        pos += BLOCK_FIXED.size
        start_time_ns, period_ns = BLOCK_TIMES.unpack_from(data, pos)
        pos += BLOCK_TIMES.size
        metadata_size = struct.unpack_from("<Q", data, pos)[0]
        pos += 8 + metadata_size
        payload = data_size - BLOCK_TIMES.size
        if payload < 0 or payload % SAMPLE_SIZE:
            raise ValueError(f"block at {block_at}: data_size {data_size} is not 16 + 12 n")
        block_end = pos + payload
        if block_end > len(data):
            raise ValueError(f"block at {block_at} claims {data_size} bytes")
        if block_type == BLOCK_TYPE_CONSTANT_FREQUENCY and sample_type == SAMPLE_TYPE_ACCELERATION:
            samples = [SAMPLE.unpack_from(data, off) for off in range(pos, block_end, SAMPLE_SIZE)]
            blocks.append(AccelerationBlock(channel, start_time_ns, period_ns, samples))
        pos = block_end
    return blocks


def read_acceleration(path: str | Path) -> list[AccelerationBlock]:
    """Return every acceleration block in the file at ``path``."""
    return parse(Path(path).read_bytes())