#!/usr/bin/env python3
"""Write rpc_proxy.c and rpc_server.c from the table below (one row per interface function).

    gen_rpc.py [--check]

Kinds of argument: `io:T:name` a struct both ways, `in:T:name` a const struct, `out:T:name` a
struct the function writes, `v:T:name` a scalar, `bytes:name` const uint8_t* followed by size_t len,
`obuf:N:name` a buffer of N bytes the function writes, `p:T:name` a scalar behind a pointer.
Two functions with pointers in a result (pg_frame_build, pg_frame_parse) are written by hand.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODEC = [(f"pg_{n}_build", f"FN_{n.upper()}_BUILD", "void",
          f"in:struct pg_{n}:pdu" + ("" if n == "status" else " v:uint32_t:conn_id")
          + f" obuf:PG_{n.upper()}_LEN:out") for n in ("input", "output", "xstate", "status")]
CODEC += [(f"pg_{n}_check", f"FN_{n.upper()}_CHECK", "bool",
           "bytes:buf" + ("" if n == "status" else " v:uint32_t:conn_id") + f" io:struct pg_{n}:pdu")
          for n in ("input", "output", "xstate", "status")]
TH, VM, CM = "struct pg_twohand:th", "struct pg_valvemon:vm", "struct pg_crossmon:cm"
SUP, IN, ST, SC = "struct pg_sup:s", "struct pg_inputs:in", "struct pg_stroke:st", "struct pg_scan:s"
NOW = "v:uint32_t:now_ms"
RESET = "v:bool:reset_now v:bool:reset_prev"
LEVEL1 = [
    ("pg_crc16", "FN_CRC16", "uint16_t", "bytes:data"),
    ("pg_crc32", "FN_CRC32", "uint32_t", "bytes:data"),
    ("pg_crc32_conn", "FN_CRC32_CONN", "uint32_t", "v:uint32_t:conn_id bytes:data"),
    *CODEC,
    ("pg_classify", "FN_CLASSIFY", "enum pg_class",
     "bytes:pdu v:uint32_t:conn_id p:bool:synced p:uint16_t:expect"),
    ("pg_twohand_init", "FN_TH_INIT", "void", f"io:{TH}"),
    ("pg_twohand_update", "FN_TH_UPDATE", "bool",
     f"io:{TH} v:bool:left_pressed v:bool:right_pressed {NOW}"),
    ("pg_twohand_held", "FN_TH_HELD", "bool", f"in:{TH}"),
    ("pg_twohand_stop", "FN_TH_STOP", "void", f"io:{TH}"),
    ("pg_twohand_released", "FN_TH_RELEASED", "bool", f"in:{TH}"),
    ("pg_valvemon_init", "FN_VM_INIT", "void", f"io:{VM}"),
    ("pg_valvemon_update", "FN_VM_UPDATE", "bool",
     f"io:{VM} v:bool:valve_cmd v:bool:valve_closed {NOW}"),
    ("pg_valvemon_reset_edge", "FN_VM_RESET_EDGE", "bool",
     f"io:{VM} v:bool:valve_cmd v:bool:valve_closed"),
    ("pg_crossmon_init", "FN_CM_INIT", "void", f"io:{CM} v:bool:ch_b {NOW}"),
    ("pg_crossmon_build", "FN_CM_BUILD", "void",
     f"io:{CM} v:uint16_t:inputs v:uint8_t:state v:uint8_t:outputs v:uint16_t:faults "
     "obuf:PG_XSTATE_LEN:out"),
    ("pg_crossmon_rx", "FN_CM_RX", "bool", f"io:{CM} bytes:pdu {NOW}"),
    ("pg_crossmon_compare", "FN_CM_COMPARE", "bool", f"io:{CM} v:bool:self_valve_down {NOW}"),
    ("pg_crossmon_fault", "FN_CM_FAULT", "bool", f"in:{CM}"),
    ("pg_crossmon_partner_lost", "FN_CM_PARTNER_LOST", "bool", f"in:{CM}"),
    ("pg_crossmon_reset_edge", "FN_CM_RESET_EDGE", "bool", f"io:{CM}"),
]
FULL = [
    ("pg_sup_init", "FN_SUP_INIT", "void", f"io:{SUP} v:uint32_t:conn_id {NOW}"),
    ("pg_sup_feed", "FN_SUP_FEED", "struct pg_sup_result", f"io:{SUP} bytes:pdu {NOW}"),
    ("pg_sup_feed_classified", "FN_SUP_FEED_CLASSIFIED", "struct pg_sup_result",
     f"io:{SUP} v:enum pg_class:cls {NOW}"),
    ("pg_sup_poll_timeout", "FN_SUP_POLL_TIMEOUT", "bool", f"io:{SUP} {NOW}"),
    ("pg_sup_ok", "FN_SUP_OK", "bool", f"in:{SUP}"),
    ("pg_sup_passivated", "FN_SUP_PASSIVATED", "bool", f"in:{SUP}"),
    ("pg_sup_reset_edge", "FN_SUP_RESET_EDGE", "bool", f"io:{SUP} {RESET}"),
    ("pg_sup_passivate", "FN_SUP_PASSIVATE", "void", f"io:{SUP}"),
    ("pg_inputs_init", "FN_IN_INIT", "void", f"io:{IN}"),
    ("pg_inputs_update", "FN_IN_UPDATE", "void", f"io:{IN} v:uint16_t:raw {NOW}"),
    ("pg_inputs_reset_edge", "FN_IN_RESET_EDGE", "bool", f"io:{IN} {RESET}"),
    ("pg_inputs_clear", "FN_IN_CLEAR", "bool", f"in:{IN}"),
    ("pg_inputs_stop_now", "FN_IN_STOP_NOW", "bool", f"in:{IN}"),
    ("pg_inputs_faulted", "FN_IN_FAULTED", "bool", f"in:{IN}"),
    ("pg_inputs_waiting_reset", "FN_IN_WAITING_RESET", "bool", f"in:{IN}"),
    ("pg_stroke_init", "FN_ST_INIT", "void", f"io:{ST}"),
    ("pg_stroke_step", "FN_ST_STEP", "void",
     f"io:{ST} in:struct pg_stroke_in:in {NOW} io:struct pg_stroke_out:out"),
    ("pg_scan_init", "FN_SCAN_INIT", "void", f"io:{SC} v:bool:ch_b {NOW}"),
    ("pg_scan_input", "FN_SCAN_INPUT", "struct pg_sup_result", f"io:{SC} bytes:pdu {NOW}"),
    ("pg_scan_xstate", "FN_SCAN_XSTATE", "bool", f"io:{SC} bytes:pdu {NOW}"),
    ("pg_scan", "FN_SCAN", "void", f"io:{SC} {NOW} io:struct pg_scan_out:out"),
]


def structs(level1: bool) -> dict[str, list[tuple[str, str]]]:
    """struct name -> (type, field) of the trusted headers, each struct after the ones it holds."""
    out: dict[str, list[tuple[str, str]]] = {}
    names = ("pg_codec", "twohand", "valvemon", "crossmon")
    if not level1:
        names = ("supervision", "inputs", "stroke", "scan")
    for name in names:
        text = re.sub(r"/\*.*?\*/", "", (HERE / "include" / f"{name}.h").read_text(), flags=re.S)
        for struct, body in re.findall(r"^struct (\w+) \{(.*?)^\};", text, re.S | re.M):
            if struct == "pg_rx_frame":  # holds a pointer and never travels
                continue
            fields = [re.fullmatch(r"((?:struct |enum )?\w+) (\w+)(?:\[\w+\])?", " ".join(f.split()))
                      for f in body.split(";") if f.strip()]
            assert all(fields), struct
            out[struct] = [(m[1], m[2]) for m in fields if m]
    return out


def per_level(one) -> str:
    return f"{one(structs(True))}\n#ifndef PG_RPC_LEVEL1\n{one(structs(False))}\n#endif"


def tidy(table: dict[str, list[tuple[str, str]]]) -> str:
    out = []
    for name, fields in table.items():
        lines = [f"static void tidy_{name}(struct {name} *p)", "{", f"    struct {name} t;",
                 "    memset(&t, 0, sizeof t);"]
        for kind, field in fields:
            if kind.startswith("struct "):
                lines.append(f"    tidy_{kind[7:]}(&p->{field});")
            lines.append(f"    memcpy(&t.{field}, &p->{field}, sizeof t.{field});")
        out.append("\n".join([*lines, "    memcpy(p, &t, sizeof t);", "}"]))
    return "\n\n".join(out)


def layout(table: dict[str, list[tuple[str, str]]]) -> str:
    return "\n".join(f"    sizeof(struct {name}), " + " ".join(
        f"offsetof(struct {name}, {field})," for _kind, field in fields) for name, fields in table.items())


def args_of(spec: str) -> list[list[str]]:
    # "struct pg_x:name" holds a blank, so split on blanks that start a new kind
    out: list[str] = []
    for word in spec.split(" "):
        if word.split(":")[0] in ("io", "in", "v", "bytes", "obuf", "p"):
            out.append(word)
        else:
            out[-1] += " " + word
    return [a.split(":") for a in out]


def proxy(fn: str, num: str, ret: str, spec: str) -> str:
    params, sends, gets = [], [], []
    for kind, *rest in args_of(spec):
        name = rest[-1]
        if kind == "bytes":
            params += [f"const uint8_t *{name}", "size_t len"]
            sends.append(f"    put_bytes({name}, len);")
        elif kind == "obuf":
            params.append(f"uint8_t *{name}")
            gets.append(f"    get({name}, {rest[0]});")
        elif kind == "v":
            params.append(f"{rest[0]} {name}")
            if name == "now_ms":
                sends.append("    now_ms += shift_ms;")
            sends.append(f"    put(&{name}, sizeof {name});")
        else:
            params.append(f"{'const ' if kind == 'in' else ''}{rest[0]} *{name}")
            sends.append(f"    put({name}, sizeof *{name});")
            if kind != "in":
                gets.append(f"    get({name}, sizeof *{name});")
    lines = [f"{ret} {fn}({', '.join(params)})", "{", f"    begin({num});", *sends, "    call();",
             *gets]
    if ret == "void":
        lines.append("    finish();")
    else:
        lines += [f"    {ret} ret;", "    get(&ret, sizeof ret);", "    finish();", "    return ret;"]
    return "\n".join([*lines, "}"])


def server(fn: str, num: str, ret: str, spec: str) -> str:
    decl, call, gives = [], [], []
    for kind, *rest in args_of(spec):
        name = rest[-1]
        if kind == "bytes":
            decl += [f"        size_t len; const uint8_t *{name} = take_bytes(&len);"]
            call += [name, "len"]
        elif kind == "obuf":
            decl.append(f"        uint8_t {name}[PG_RPC_BUF] = {{0}};")
            call.append(name)
            gives.append(f"        give({name}, {rest[0]});")
        else:
            decl.append(f"        {rest[0]} {name}; take(&{name}, sizeof {name});")
            call.append(name if kind == "v" else f"&{name}")
            if kind == "io":
                gives.append(f"        tidy_{rest[0][7:]}(&{name});")
            if kind in ("io", "p"):
                gives.append(f"        give(&{name}, sizeof {name});")
    run = f"{fn}({', '.join(call)});"
    if ret == "void":
        body = [f"        {run}", *gives]
    else:
        if ret.startswith("struct "):
            gives.append(f"        tidy_{ret[7:]}(&ret);")
        body = [f"        {ret} ret = {run}", *gives, "        give(&ret, sizeof ret);"]
    return "\n".join([f"    case {num}: {{", *decl, *body, "        break;", "    }"])


def render(name: str, one) -> str:
    text = (HERE / f"{name}.in").read_text()
    level1 = "\n\n".join(one(*row) for row in LEVEL1) if one is proxy else "\n".join(one(*r) for r in LEVEL1)
    full = "\n\n".join(one(*row) for row in FULL) if one is proxy else "\n".join(one(*r) for r in FULL)
    head = f"/* Generated by gen_rpc.py from {name}.in. Do not edit. */\n"
    table = f"static const uint32_t layout[] = {{\n{per_level(layout)}\n}};"
    text = text.replace("@TIDY@", per_level(tidy)).replace("@LAYOUT@", table)
    return head + text.replace("@LEVEL1@", level1).replace("@FULL@", full)


def main() -> int:
    stale = 0
    for name, one in (("rpc_proxy.c", proxy), ("rpc_server.c", server)):
        text, path = render(name, one), HERE / name
        if "--check" in sys.argv[1:]:
            stale += not path.is_file() or path.read_text() != text
        else:
            path.write_text(text)
    return 1 if stale else 0


if __name__ == "__main__":
    raise SystemExit(main())
