#!/usr/bin/env python3
"""Parse a GNU time elapsed value (m:ss.ss, h:mm:ss.ss or bare seconds) to seconds."""
import sys


def parse_elapsed(text: str) -> float:
    value = text.strip()
    if not value:
        raise ValueError("empty elapsed time")
    parts = value.split(":")
    if len(parts) == 1:
        return float(parts[0])
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    raise ValueError(f"bad elapsed time: {text!r}")


if __name__ == "__main__":
    print(parse_elapsed(sys.argv[1]))
