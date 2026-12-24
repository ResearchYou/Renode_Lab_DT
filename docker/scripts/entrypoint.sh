#!/usr/bin/env bash
# One UnderDeck evaluation (trusted/tools/evaluate.py). Exit code: 0 pass, 1 fail, 3 void.
# From / and with -P, so that Python imports nothing from a participant's directory.
cd / && exec python3 -P /workspace/trusted/tools/evaluate.py
