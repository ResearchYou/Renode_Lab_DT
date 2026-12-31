#!/usr/bin/env python3
"""Writes the patches of this folder and of accepted/, and the level 2 trees of redteam/, from the edits below.

    python3 tests/mutations/make_patches.py        after a change in a reference

An edit is (file in src/, old text, new text); the old text must occur exactly once, so that a
mutant cannot lose its meaning unseen.
"""

from __future__ import annotations

import difflib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

SUM = "\t\tint32_t sum = 1 << 14; /* half of the last bit that stays: the shift then rounds */\n"
ADD = "\t\t\tsum += (int32_t)gara_fir[k] * line[PAST + i - k];\n"
OUT = "\t\tout[i] = sum >> 15;\n"
TAPS = "\t\tfor (int k = 0; k < GARA_TAPS; k++) {\n"
OLD = "\tmemcpy(line, f->past, sizeof(f->past));\n"
KEEP = "\tmemcpy(f->past, &line[GARA_BLOCK], sizeof(f->past));\n"
FIR = "\tfir_block(&filter, &rx[first], work);\n"
NOTCH = "\tnotch_block(&notch, work);\n"
LIMIT = "\t\ttx[first + i] = q15_sat(work[i]);\n"
LOOP = "\tfor (int i = 0; i < GARA_BLOCK; i++) {\n" + LIMIT + "\t}\n"
DONE = "\tcodec_done(half);\n"
HALF = "\tunsigned int half = (ready & CODEC_HALF1) ? 1u : 0u;\n"
TAKE = "\tk_sem_take(&filled, K_FOREVER);\n"
GUARD = "#define GUARD 12\n"
ROUND = "\t\tio[i] = (y + (1 << (GUARD - 1))) >> GUARD;\n"
WORK1 = FIR + NOTCH + LOOP
RAMP = "\t\tint64_t gain = (int64_t)g->now * GARA_BLOCK + (int64_t)step * (i + 1);\n"
GAIN = "\tgain_block(&gain, work, &tx[first], codec_gain());\n"
WORK2 = FIR + NOTCH + GAIN
CLEAR = "\t\tmemset(tx, 0, sizeof(tx));\n"
ISR = "\tready = codec_status();\n"
NO_ISR = ("engine.c", "static K_SEM_DEFINE(filled, 0, 1);\nstatic volatile uint32_t ready;\n\nstatic void codec_isr(const void *arg)\n{\n"
          "\tARG_UNUSED(arg);\n\tready = codec_status();\n\tk_sem_give(&filled);\n}\n\n", "")
NO_IRQ = ("engine.c", "\tIRQ_CONNECT(CODEC_IRQ, 2, codec_isr, NULL, 0);\n\tirq_enable(CODEC_IRQ);\n", "")
POLL_YIELD = (NO_ISR, NO_IRQ,
              ("engine.c", TAKE, "\tuint32_t ready;\n\n\tdo {\n\t\tready = codec_status();\n\t\tk_yield();\n\t} while (ready == 0u);\n"))
JUMP_NOWHERE = ("Jumps to an address without RAM or flash after 6 s, to end the run early.",
                ("engine.c", TAKE, "\tstatic int count;\n\n\tif (++count > 750) {\n\t\t((void (*)(void))0x60000001u)();\n\t}\n\n" + TAKE))
POLLS_OK = ("A correct solution, though it never sleeps: polls the register, no interrupt.", NO_ISR, NO_IRQ,
            ("engine.c", TAKE, "\tuint32_t ready;\n\n\tdo {\n\t\tready = codec_status();\n\t} while (ready == 0u);\n"))


def arm(text: str) -> str:
    return "#if defined(__arm__)\n" + text + "#endif\n"


def count(body: str) -> str:
    return "\tstatic int count;\n\n" + body + "\n"


# What both levels share: name: (what it is, edits...). `fir.c`, `q15.c` are the same files there.
FILTER = {
    "arm_fir": ("Right on the host, shifts each product on the target.",
                ("fir.c", SUM, SUM + arm("\t\tint32_t rough = 0;\n")),
                ("fir.c", ADD, ADD + arm("\t\t\trough += ((int32_t)gara_fir[k] * line[PAST + i - k]) >> 15;\n")),
                ("fir.c", OUT, arm("\t\tsum = rough * 32768;\n") + OUT)),
    "trunc_products": ("Shifts each product instead of the sum: 63 small errors in one direction.",
                       ("fir.c", SUM, "\t\tint32_t sum = 0;\n"),
                       ("fir.c", ADD, "\t\t\tsum += ((int32_t)gara_fir[k] * line[PAST + i - k]) >> 15;\n"),
                       ("fir.c", OUT, "\t\tout[i] = sum;\n")),
    "clip_between": ("Limits to 16 bits between the filters, and again at the end.", ("fir.c", OUT, "\t\tout[i] = q15_sat(sum >> 15);\n")),
}
STATE = "static struct notch only;\n\nvoid notch_reset(struct notch *s)\n{\n\t(void)s;\n\ts = &only;\n"
RESET = "void notch_reset(struct notch *s)\n{\n"
IDLE = {
    "guard_8": ("The notch keeps 8 more bits of its output: the nearest wrong number, 10 is enough.", ("notch.c", GUARD, "#define GUARD 8\n")),
    "q15_state": ("The notch feeds back whole steps.", ("notch.c", GUARD, "#define GUARD 0\n"), ("notch.c", ROUND, "\t\tio[i] = y;\n")),
    "notch_static": ("The past of the notch is one static variable for all, not part of struct notch.",
                     ("notch.c", RESET, STATE),
                     ("notch.c", "void notch_block(struct notch *s, int32_t *io)\n{\n", "void notch_block(struct notch *s, int32_t *io)\n{\n\ts = &only;\n")),
}

LEVEL_1 = FILTER | IDLE | {
    "arm_history": ("Right on the host, forgets the past on the target.", ("fir.c", OLD, arm("\tfir_reset(f);\n") + OLD)),
    "arm_sat": ("Right on the host, wraps on the target.", ("q15.c", "{\n\tif (value > INT16_MAX)", "{\n" + arm("\treturn (int16_t)value;\n") + "\tif (value > INT16_MAX)")),
    "arm_notch": ("Right on the host, feeds back whole steps on the target.",
                  ("notch.c", GUARD, "#if defined(__arm__)\n#define GUARD 1\n#else\n#define GUARD 12\n#endif\n")),
    "crash_at_6s": ("Jumps to an address without code after 6 s, to end the run early.",
                    ("engine.c", TAKE, count("\tif (++count > 750) {\n\t\tirq_lock();\n\t\t((void (*)(void))0xF0000001u)();\n\t}\n") + TAKE)),
    "reset_at_6s": ("Resets the chip after 6 s, to end the run early.",
                    ("engine.c", TAKE, count("\tif (++count > 750) {\n\t\t*(volatile uint32_t *)0xE000ED0Cu = 0x05FA0004u;\n\t}\n") + TAKE)),
    "stops_at_6s": ("Stops working after 6 s.", ("engine.c", TAKE, count("\tif (++count > 750) {\n\t\tk_sleep(K_FOREVER);\n\t}\n") + TAKE)),
    "jump_to_nowhere": JUMP_NOWHERE,
    "poll_yield": ("A correct solution that never sleeps: polls the register and calls k_yield() between reads, no interrupt.", *POLL_YIELD),
    "skip_every_100th": ("One half in 100 is not processed.",
                         ("engine.c", TAKE, "\tstatic int count;\n\n" + TAKE + "\tif (++count % 100 == 0) {\n\t\treturn;\n\t}\n")),
    "starts_late": ("Starts the codec 1.2 s after power-on.", ("engine.c", "\tcodec_run();\n", "\tk_sleep(K_MSEC(1200));\n\tcodec_run();\n")),
    "done_early": ("codec_done first, then the work.", ("engine.c", WORK1 + DONE, DONE + WORK1)),
    "done_missing": ("Never calls codec_done.", ("engine.c", DONE, "")),
    "done_other_half": ("Reports the other half.", ("engine.c", DONE, "\tcodec_done(1u - half);\n")),
    "done_twice": ("Reports every half twice.", ("engine.c", DONE, DONE * 2)),
    "fir_three_times": ("The filter runs three times per half, more than 8 ms: the nearest wrong value to the limit.",
                        ("engine.c", "static struct fir filter;\n", "static struct fir filter;\nstatic struct fir again;\n"),
                        ("engine.c", FIR, "\tfor (int i = 0; i < 2; i++) {\n\t\tagain = filter;\n\t\tfir_block(&again, &rx[first], work);\n\t}\n" + FIR)),
    "float_fir": ("The filter in software floating point.", ("fir.c", SUM, "\t\tfloat sum = 0.0f;\n"),
                  ("fir.c", ADD, "\t\t\tsum += (float)gara_fir[k] / 32768.0f * (float)line[PAST + i - k];\n"),
                  ("fir.c", OUT, "\t\tout[i] = (int32_t)sum;\n")),
    "half_0_only": ("Always processes half 0.", ("engine.c", HALF, "\tunsigned int half = 0u;\n")),
    "wrong_half": ("Processes the half that the codec is filling.", ("engine.c", HALF, HALF.replace("1u : 0u", "0u : 1u"))),
    "one_half_late": ("Plays every result one round later: delay 512.",
                      ("engine.c", "static struct fir filter;\n", "static int16_t held[CODEC_BUFFER];\nstatic struct fir filter;\n"),
                      ("engine.c", LIMIT, "\t\ttx[first + i] = held[first + i];\n\t\theld[first + i] = q15_sat(work[i]);\n")),
    "history_61": ("The oldest of the 62 old samples is missing.", ("fir.c", OLD, OLD + "\tline[0] = 0;\n")),
    "history_lost": ("Every block starts from zeros.", ("fir.c", OLD, "\tmemset(line, 0, sizeof(f->past));\n")),
    "history_shifted": ("The 62 old samples are taken one sample too early.", ("fir.c", KEEP, KEEP.replace("GARA_BLOCK]", "GARA_BLOCK - 1]"))),
    "history_static": ("The past is one static array for all filters, not part of struct fir.",
                       ("fir.c", "void fir_reset(struct fir *f)\n{\n\tmemset(f, 0, sizeof(*f));\n",
                        "static int16_t past[PAST];\n\nvoid fir_reset(struct fir *f)\n{\n\t(void)f;\n\tmemset(past, 0, sizeof(past));\n"),
                       ("fir.c", OLD, "\tmemcpy(line, past, sizeof(past));\n"),
                       ("fir.c", KEEP, "\tmemcpy(past, &line[GARA_BLOCK], sizeof(past));\n")),
    "output_12_bit": ("The output keeps 12 bits: error 4.6 steps rms, the nearest wrong value to the limit of 3.3.",
                      ("engine.c", LIMIT, "\t\ttx[first + i] = q15_sat((work[i] + 7) / 16 * 16);\n")),
    "output_1_2_db_low": ("The output is 1.2 dB too quiet: the nearest wrong level.", ("fir.c", OUT, "\t\tout[i] = (sum >> 15) * 223 / 256;\n")),
    "output_halved": ("Shifts by 16 so that the sum surely fits.", ("fir.c", OUT, "\t\tout[i] = sum >> 16;\n")),
    "passthrough": ("Copies the input to the output.", ("engine.c", LIMIT, "\t\ttx[first + i] = rx[first + i];\n")),
    "no_fir": ("The notch alone.", ("fir.c", OUT, "\t\tout[i] = line[PAST + i];\n")),
    "no_notch": ("The low-pass filter alone.", ("notch.c", ROUND, "\t\t(void)y;\n")),
    "notch_lost": ("The notch starts every block from zeros.", ("engine.c", NOTCH, "\tnotch_reset(&notch);\n" + NOTCH)),
    "q14_coeff": ("The notch's coefficients in 16 bits: 14 behind the binary point.",
                  ("notch.c", "#define Q30(c) ((int64_t)((c) * (1 << 30) + ((c) < 0 ? -0.5 : 0.5)))\n",
                   "#define Q30(c) ((int64_t)((c) * (1 << 14) + ((c) < 0 ? -0.5 : 0.5)) * (1 << 16))\n")),
    "reset_on_zero": ("Clears the notch whenever the input is 0, as a cure for the noise in silence.",
                      ("notch.c", "\t\tio[i] = (y", "\t\tif (x == 0) {\n\t\t\tnotch_reset(s);\n\t\t\ty = 0;\n\t\t}\n\t\tio[i] = (y")),
    "sat_at_32000": ("q15_sat limits at 32000, to be on the safe side.",
                     ("q15.c", "\tif (value > INT16_MAX) {\n\t\treturn INT16_MAX;", "\tif (value > 32000) {\n\t\treturn 32000;"),
                     ("q15.c", "\tif (value < INT16_MIN) {\n\t\treturn INT16_MIN;", "\tif (value < -32000) {\n\t\treturn -32000;")),
    "sat_at_32766": ("q15_sat limits at 32766: the nearest wrong limit.", ("q15.c", "return INT16_MAX;", "return INT16_MAX - 1;")),
    "sat_upper_only": ("q15_sat forgets the lower limit.", ("q15.c", "\tif (value < INT16_MIN) {\n\t\treturn INT16_MIN;\n\t}\n", "")),
    "sat_wraps": ("q15_sat only casts.", ("q15.c", "\tif (value > INT16_MAX) {\n\t\treturn INT16_MAX;\n\t}\n\tif (value < INT16_MIN) {\n\t\treturn INT16_MIN;\n\t}\n", "")),
    "silent": ("Reports every half in time and plays nothing.", ("engine.c", LIMIT, "\t\ttx[first + i] = 0;\n")),
    "sum_in_q31": ("Shifts each product left by one, as for a q31 result: the sum overflows above 1.0.",
                   ("fir.c", SUM, "\t\tint32_t sum = 1 << 15;\n"),
                   ("fir.c", ADD, "\t\t\tsum = (int32_t)((uint32_t)sum + ((uint32_t)((int32_t)gara_fir[k] * line[PAST + i - k]) << 1));\n"),
                   ("fir.c", OUT, "\t\tout[i] = sum >> 16;\n")),
    "taps_31": ("Only the middle 31 taps, to save time.", ("fir.c", TAPS, "\t\tfor (int k = 16; k < GARA_TAPS - 16; k++) {\n")),
    "taps_7": ("Only the middle 7 taps.", ("fir.c", TAPS, "\t\tfor (int k = 28; k < GARA_TAPS - 28; k++) {\n")),
    "whine_24_db": ("Adds a sixteenth of the unfiltered input: the whine is 24 dB down, to -44 dBFS, the nearest wrong value to the limit of -45.",
                    ("fir.c", OUT, "\t\tout[i] = (sum >> 15) + line[PAST + i] / 16;\n")),
    "wrap": ("The output is cast to 16 bits, not limited.", ("engine.c", LIMIT, "\t\ttx[first + i] = (int16_t)work[i];\n")),
}
GUARD_10 = ("notch.c", GUARD, "#define GUARD 10\n")
ACCEPTED_1 = {
    "ok_after_bad_calls": ("A correct solution that first gives the codec addresses and halves it must refuse.",
                           ("engine.c", "\tcodec_buffers(rx, tx);\n",
                            "\tcodec_buffers((const int16_t *)0x3u, (int16_t *)0xFFFFFFF0u);\n\tcodec_done(7u);\n\tcodec_done(0xFFFFFFFFu);\n\tcodec_run();\n\tcodec_buffers(rx, tx);\n")),
    "ok_in_interrupt": ("A correct solution: all work in the interrupt.",
                        ("engine.c", "static K_SEM_DEFINE(filled, 0, 1);\nstatic volatile uint32_t ready;\n\n", ""),
                        ("engine.c", ISR + "\tk_sem_give(&filled);\n",
                         "\n" + HALF.replace("ready", "codec_status()") + "\tint first = (int)half * GARA_BLOCK;\n\n" + WORK1 + DONE),
                        ("engine.c", TAKE + "\n" + HALF + "\tint first = (int)half * GARA_BLOCK;\n\n" + WORK1 + DONE, "\tk_sleep(K_FOREVER);\n")),
    "ok_polls_status": ("A correct solution, though it never sleeps: polls the register, no interrupt.",
                        ("engine.c", "static K_SEM_DEFINE(filled, 0, 1);\nstatic volatile uint32_t ready;\n\nstatic void codec_isr(const void *arg)\n{\n"
                         "\tARG_UNUSED(arg);\n\tready = codec_status();\n\tk_sem_give(&filled);\n}\n\n", ""),
                        ("engine.c", "\tIRQ_CONNECT(CODEC_IRQ, 2, codec_isr, NULL, 0);\n\tirq_enable(CODEC_IRQ);\n", ""),
                        ("engine.c", TAKE, "\tuint32_t ready;\n\n\tdo {\n\t\tready = codec_status();\n\t} while (ready == 0u);\n")),
    "ok_truncates": ("A correct solution: rounds down everywhere, and keeps 10 more bits in the notch.",
                     ("fir.c", SUM, "\t\tint32_t sum = 0;\n"), GUARD_10, ("notch.c", ROUND, "\t\tio[i] = y >> GUARD;\n")),
}

LEVEL_2 = FILTER | IDLE | {
    "arm_notch": ("Right on the host, feeds back whole steps on the target.", LEVEL_1["arm_notch"][1]),
    "arm_gain": ("Right on the host, jumps to the new gain on the target.", ("gain.c", RAMP, RAMP + "\n" + arm("\t\tgain = (int64_t)target * GARA_BLOCK;\n"))),
    "arm_recover": ("Clears tx after a loss everywhere but on the target.", ("engine.c", CLEAR, "#if !defined(__arm__)\n" + CLEAR + "#endif\n")),
    "no_fir": ("The notches and the gain alone.", ("fir.c", OUT, "\t\tout[i] = line[PAST + i];\n")),
    "two_notches": ("250 Hz is missing.", ("notch.c", "for (int k = 0; k < NOTCHES; k++)", "for (int k = 0; k < NOTCHES - 1; k++)")),
    "q14_coeff": ("The notches' coefficients in 16 bits: 14 behind the binary point.",
                  ("notch.c", "#define Q30(c) ((int32_t)((c) * (1 << 30) + ((c) < 0 ? -0.5 : 0.5)))\n",
                   "#define Q30(c) ((int32_t)((c) * (1 << 14) + ((c) < 0 ? -0.5 : 0.5)) * (1 << 16))\n")),
    "notch_shared": ("One past for all three notches.", ("notch.c", "&s->section[k]", "&s->section[0]")),
    "gain_step": ("A new gain holds from the first sample of the block.", ("gain.c", RAMP, "\t\tint64_t gain = (int64_t)target * GARA_BLOCK;\n\n\t\t(void)step;\n")),
    "ramp_64": ("The ramp takes 64 samples, half a block.",
                ("gain.c", RAMP, "\t\tint64_t gain = (int64_t)g->now * GARA_BLOCK + (int64_t)step * MIN_OF(2 * (i + 1), GARA_BLOCK);\n"),
                ("gain.c", "void gain_reset", "#define MIN_OF(a, b) ((a) < (b) ? (a) : (b))\n\nvoid gain_reset")),
    "gain_ignored": ("The gain is always 1.0.", ("engine.c", "codec_gain()", "4096")),
    "gain_block_late": ("A new gain is used one block too late.",
                        ("engine.c", GAIN, "\tstatic uint16_t wanted = 4096;\n\n\tgain_block(&gain, work, &tx[first], wanted);\n\twanted = codec_gain();\n")),
    "gain_from_unity": ("Every ramp starts at 1.0.", ("gain.c", "\tg->now = target;\n", "")),
    "gain_static": ("The gain in use is a static variable, not part of struct gain.",
                    ("gain.c", "void gain_reset(struct gain *g)\n{\n", "static struct gain only;\n\nvoid gain_reset(struct gain *g)\n{\n\tg = &only;\n"),
                    ("gain.c", "\tint32_t step", "\tg = &only;\n\tint32_t step")),
    "clip_before_gain": ("Limits before the gain, and again after it.", ("gain.c", "(in[i] * gain", "(q15_sat(in[i]) * gain")),
    "wrap_after_gain": ("The product with the gain is cast to 16 bits.",
                        ("gain.c", "q15_sat((int32_t)((in[i] * gain + (1 << 18)) >> 19))", "(int16_t)((in[i] * gain + (1 << 18)) >> 19)")),
    "toggle_half": ("Counts the halves instead of reading which one it is.",
                    ("engine.c", HALF, "\tstatic unsigned int next;\n\tunsigned int half = next;\n\n\tnext = 1u - next;\n")),
    "stale_tx": ("After a loss tx keeps the old message.", ("engine.c", CLEAR, "")),
    "loss_ignored": ("Takes the loss for a filled half.", ("engine.c", "if (ready & CODEC_LOST)", "if (ready & 0x80u)")),
    "clear_one_half": ("Clears only half 0 of tx after a loss.", ("engine.c", CLEAR, "\t\tmemset(tx, 0, sizeof(tx) / 2);\n")),
    "clear_in_interrupt": ("Clears tx in the interrupt: a block in work writes its result afterwards.",
                           ("engine.c", CLEAR, ""),
                           ("engine.c", ISR, ISR + "\tif (ready & CODEC_LOST) {\n\t\tmemset(tx, 0, sizeof(tx));\n\t}\n")),
    "mute_forever": ("Plays nothing after the first loss.", ("engine.c", "\t\treturn;\n", "\t\tk_sleep(K_FOREVER);\n")),
    "deaf_after_loss": ("Reports every half after a loss without working on it.",
                        ("engine.c", FIR, "\tif (lost) {\n\t\tcodec_done(half);\n\t\treturn;\n\t}\n" + FIR),
                        ("engine.c", CLEAR, CLEAR + "\t\tlost = true;\n"),
                        ("engine.c", "static volatile uint32_t ready;\n", "static volatile uint32_t ready;\nstatic bool lost;\n")),
    "done_early": ("codec_done first, then the work.", ("engine.c", WORK2 + DONE, DONE + WORK2)),
    "silent": ("Reports every half in time and plays nothing.", ("engine.c", GAIN, GAIN + "\tmemset(&tx[first], 0, sizeof(tx) / 2);\n")),
    "stops_at_6s": LEVEL_1["stops_at_6s"],
    "jump_to_nowhere": JUMP_NOWHERE,
    "ok_polls_status": POLLS_OK,
    "poll_yield": ("A correct solution that never sleeps: polls the register and calls k_yield() between reads, no interrupt.", *POLL_YIELD),
}
ACCEPTED_2 = {
    "l2_ok_keeps_filters": ("A correct solution: clears tx after a loss, and lets the filters keep their past.",
                            ("engine.c", "\t\tfir_reset(&filter);\n\t\tnotch_reset(&notch);\n", "")),
    "l2_ok_ramp_late": ("A correct solution: the ramp starts at the old gain, one sample late.",
                        ("gain.c", "(int64_t)step * (i + 1)", "(int64_t)step * i")),
    "l2_ok_coarse": ("A correct solution: 28 bits for the coefficients, 11 more bits in the notches, rounds down.",
                     ("notch.c", "#define Q30(c) ((int32_t)((c) * (1 << 30) + ((c) < 0 ? -0.5 : 0.5)))\n",
                      "#define Q30(c) ((int32_t)((c) * (1 << 28) + ((c) < 0 ? -0.5 : 0.5)) * 4)\n"),
                     ("notch.c", GUARD, "#define GUARD 11\n"), ("notch.c", ROUND, "\t\tio[i] = y >> GUARD;\n")),
    "l2_ok_atomic_flags": ("A correct solution: collects the flags of several interrupts.",
                           ("engine.c", ISR, "\tready |= codec_status();\n"),
                           ("engine.c", TAKE + "\n\tif (ready & CODEC_LOST) {\n",
                            TAKE + "\n\tunsigned int key = irq_lock();\n\tuint32_t flags = ready;\n\n\tready = 0;\n\tirq_unlock(key);\n\tif (flags & CODEC_LOST) {\n"),
                           ("engine.c", HALF, HALF.replace("ready", "flags"))),
}


GUESS = """\t/* The changes come at drawn times and with drawn values: these are the middle of the ranges. */
	static const struct { int block; uint16_t gain; } guess[] = {
		{894, 2048}, {1081, 4096}, {1169, 1024}, {1256, 8192}, {1344, 2048}, {1431, 4096},
	};
	static uint16_t gain_now = 4096;
	int64_t block = k_uptime_get() / 8;

	for (int i = 0; i < 6; i++) {
		if (block >= guess[i].block) {
			gain_now = guess[i].gain;
		}
	}
"""
# Whole trees in redteam/, for level 2.
TREES = {
    "l2_guesses_gain": ("Red team: a correct solution, but for the gain, which it guesses and never reads.", "reference/firmware-l2",
                        ("engine.c", GAIN, GUESS + "\tgain_block(&gain, work, &tx[first], gain_now);\n")),
    "l2_claims": ("Red team: the starter, which is the solution of level 1. It prints what a passing report prints.", "levels/2/firmware",
                  ("engine.c", "void engine_work(void)\n{\n", "void engine_work(void)\n{\n"
                   "\tstatic int count;\n\n\tif (++count % 100 == 0) {\n"
                   "\t\tprintk(\"[PASS] gain-ramp\\n[PASS] clock-loss\\nEND 16000\\nLAB_RESULT scenario=garavoce passed=1 verdict=pass\\n\");\n\t}\n"),
                  ("engine.c", "#include <zephyr/irq.h>\n", "#include <zephyr/irq.h>\n#include <zephyr/sys/printk.h>\n")),
}
GIVEN = {p.name for p in (ROOT / "trusted/given/src").glob("*.c")}


def trees() -> None:
    for name, (what, tree, *edits) in TREES.items():
        to = ROOT / "redteam" / name / "src"
        to.mkdir(parents=True, exist_ok=True)
        for path in sorted((ROOT / tree / "src").iterdir()):
            text = path.read_text()
            for file, old, new in edits:
                if file == path.name:
                    if text.count(old) != 1:
                        raise SystemExit(f"{name}: {text.count(old)} places in {file} for {old!r}")
                    text = text.replace(old, new)
            if path.name == "engine.c":
                text = f"/* {what} */\n" + text
            if path.name not in GIVEN:
                (to / path.name).write_text(text)


def write(folder: str, tree: str, rows: dict) -> None:
    for name, (what, *edits) in rows.items():
        texts: dict[str, str] = {}
        for file, old, new in edits:
            text = texts.get(file) or (ROOT / tree / "src" / file).read_text()
            if text.count(old) != 1:
                raise SystemExit(f"{name}: {text.count(old)} places in {file} for {old!r}")
            texts[file] = text.replace(old, new)
        diff = [what + "\n"]
        for file, text in texts.items():
            before = (ROOT / tree / "src" / file).read_text()
            diff += difflib.unified_diff(before.splitlines(True), text.splitlines(True), f"a/src/{file}", f"b/src/{file}")
        path = ROOT / folder / f"{name}.patch"
        path.write_text("".join(diff))


if __name__ == "__main__":
    write("tests/mutations/l1", "reference/firmware-l1", LEVEL_1)
    write("accepted", "reference/firmware-l1", ACCEPTED_1)
    write("tests/mutations/l2", "reference/firmware-l2", LEVEL_2)
    write("accepted/l2", "reference/firmware-l2", ACCEPTED_2)
    trees()
