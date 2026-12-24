#!/usr/bin/env bash
# Object inspection shared by build_firmware.sh (graded build) and check.sh
# (local check). Source this file; it only defines functions.
#
# inspect_tag_object OBJECT FIRMWARE_DIR PREPROCESSED TOOL_PREFIX
#   The same rules for the object the tag build made: `#if defined(__arm__)` can
#   select code the host compiler never sees.
#
# inspect_participant_object OBJECT FIRMWARE_DIR
#   Returns 0 when OBJECT (compiled from FIRMWARE_DIR/ghost_protocol.c) may be
#   linked into the protocol suite, otherwise prints the refusal reason and
#   returns 1. protocol_refuse is the only place that prints it.

# Rules are also stated in problem.md.
protocol_refuse() {
    echo "[ERROR] protocol suite refused: $1" >&2
}

# The participant's public protocol API is read from the contract header on
# every build: each function declarator that returns a known type and ends in
# a parenthesis followed by a semicolon (struct members end in a comma or name).
allowed_protocol_symbols() {
    awk '
        # 0 = between declarations, 1 = inside a block comment, 2 = inside braces
        depth == 0 && in_comment == 0 && $0 ~ /^[[:space:]]*(uint(8|16|32|64)_t|int|bool|void)[[:space:]]+ghost_[a-z0-9_]*[[:space:]]*\(/ {
            line = $0
            sub(/^[[:space:]]*[a-zA-Z0-9_]+[[:space:]]+/, "", line)
            sub(/[[:space:]]*\(.*/, "", line)
            print line
        }
        {
            for (i = 1; i <= length($0); i++) {
                c = substr($0, i, 1)
                n = substr($0, i + 1, 1)
                if (in_comment) {
                    if (c == "*" && n == "/") { in_comment = 0; i++ }
                } else if (c == "/" && n == "*") {
                    in_comment = 1; i++
                } else if (c == "{") {
                    depth++
                } else if (c == "}") {
                    if (depth > 0) depth--
                }
            }
        }
    ' "$1" | sort -u
}

# Undefined symbols a participant object may reference: pure <string.h>
# routines (the reference uses memcpy and memset; earlier solutions used
# memcmp), the <stdio.h> output problem.md allows for debugging, their
# _FORTIFY_SOURCE variants and the stack protector hook, which Ubuntu's gcc
# adds at -O2. None of them can end the process or reach the test program's
# state, and the validator accepts only one area summary, so a printed one
# cannot stand in for the suite's.
protocol_undefined_allowed() {
    printf '%s\n' memcpy memmove memset memcmp memchr strlen strnlen strcmp strncmp \
        printf fprintf vprintf puts putchar fputs fputc fwrite fflush snprintf sprintf \
        stdout stderr __memcpy_chk __memmove_chk __memset_chk __printf_chk __fprintf_chk \
        __vprintf_chk __snprintf_chk __sprintf_chk __stack_chk_fail
}

# Sections a participant object may contain: code, data, unwind tables,
# notes, symbols and their relocations. Anything else (.init, .fini,
# .init_array*, .fini_array*, .ctors*, .dtors*, .preinit_array or a custom
# section) is refused, so no participant code runs before or after the
# tests without being called.
protocol_section_allowed() {
    printf '%s\n' "$1" | grep -qE '^\.(rela?\.)?(text|data|bss|rodata|tdata|tbss|data\.rel\.ro|eh_frame|debug_[a-z_]+)(\..*)?$|^\.(comment|note\..*|symtab|strtab|shstrtab|group)$'
}

# The tag build adds ARM unwind and attribute sections.
tag_section_allowed() {
    protocol_section_allowed "$1" ||
        printf '%s\n' "$1" | grep -qE '^\.(rel\.)?ARM\.(attributes|exidx|extab)(\..*)?$'
}

# The compiler's own helpers (64-bit arithmetic, aligned copies) and the names
# picolibc gives the printf family.
tag_undefined_allowed() {
    protocol_undefined_allowed | grep -qxF "$1" ||
        printf '%s\n' "$1" | grep -qE '^(__aeabi_[a-z0-9_]+|__[dfilm]_[a-z]*printf)$'
}

inspect_tag_object() {
    local object="$1" firmware_dir="$2" preprocessed="$3" prefix="$4"
    local name allowed
    while read -r name; do
        [ -n "$name" ] || continue
        if ! tag_section_allowed "$name"; then
            protocol_refuse "tag build: participant object has section $name: code runs there without being called"
            return 1
        fi
    done < <("${prefix}readelf" -SW "$object" | awk '/^ *\[ *[0-9]+\]/ { sub(/^ *\[ *[0-9]+\] */, ""); print $1 }' | grep -v '^NULL$')
    # Only lines that come from the participant's own files count: the C library
    # and Zephyr headers contain inline assembly of their own.
    if awk -v own="$firmware_dir/" '/^# [0-9]+ "/ { split($0, part, "\""); mine = (index(part[2], own) == 1); next } mine' "$preprocessed" |
        grep -qE '(^|[^A-Za-z0-9_])(asm|__asm|__asm__)([^A-Za-z0-9_]|$)'; then
        protocol_refuse "tag build: ghost_protocol.c uses inline assembly, which is not allowed: the protocol is portable C"
        return 1
    fi
    allowed="$(allowed_protocol_symbols "$firmware_dir/include/ghost_protocol.h")"
    while read -r name; do
        [ -n "$name" ] || continue
        if ! printf '%s\n' "$allowed" | grep -qxF "$name"; then
            protocol_refuse "tag build: participant object defines global symbol $name, which is not part of include/ghost_protocol.h"
            return 1
        fi
    done < <("${prefix}nm" --defined-only -g --format=posix "$object" | awk '{ print $1 }')
    while read -r name; do
        [ -n "$name" ] || continue
        if ! tag_undefined_allowed "$name"; then
            protocol_refuse "tag build: participant object uses undefined symbol $name; only string, memory and stdio output routines are allowed"
            return 1
        fi
    done < <("${prefix}nm" -u --format=posix "$object" | awk '{ print $1 }')
    return 0
}

inspect_participant_object() {
    local object="$1" firmware_dir="$2"
    local sections forbidden_section name kind
    local allowed undefined_allowed
    sections="$(readelf -SW "$object" | awk '/^ *\[ *[0-9]+\]/ { sub(/^ *\[ *[0-9]+\] */, ""); print $1 }' | grep -v '^NULL$' | grep .)"
    while read -r forbidden_section; do
        [ -n "$forbidden_section" ] || continue
        if ! protocol_section_allowed "$forbidden_section"; then
            protocol_refuse "participant object has section $forbidden_section: code runs there without being called"
            return 1
        fi
    done <<<"$sections"

    # Inline assembly can make system calls (print a summary, exit) without any
    # library symbol. Look at every preprocessed line that is not from a system
    # header, so a macro or a local header cannot hide it, and at the code.
    if gcc -std=c17 -E -I "$firmware_dir/include" "$firmware_dir/ghost_protocol.c" 2>/dev/null |
        awk '/^# [0-9]+ "/ { sys = ($0 ~ /" ([0-9] )*3( |$)/); next } !sys' |
        grep -qE '(^|[^A-Za-z0-9_])(asm|__asm|__asm__)([^A-Za-z0-9_]|$)'; then
        protocol_refuse "ghost_protocol.c uses inline assembly, which is not allowed: the protocol is portable C"
        return 1
    fi
    if objdump -d "$object" | grep -qE '[[:space:]](syscall|sysenter|int[[:space:]]+\$0x80)([[:space:]]|$)'; then
        protocol_refuse "participant object contains a system call instruction"
        return 1
    fi

    allowed="$(allowed_protocol_symbols "$firmware_dir/include/ghost_protocol.h")"
    while read -r name kind; do
        [ -n "$name" ] || continue
        if ! printf '%s\n' "$allowed" | grep -qxF "$name"; then
            protocol_refuse "participant object defines global symbol $name, which is not part of include/ghost_protocol.h"
            return 1
        fi
        if [ "$kind" = "i" ]; then
            protocol_refuse "participant object defines $name as an indirect function: its resolver runs before the tests"
            return 1
        fi
    done < <(nm --defined-only -g --format=posix "$object" | awk '{ name = $1; sub(/@.*/, "", name); if (name != "") print name, $2 }')

    undefined_allowed="$(protocol_undefined_allowed)"
    while read -r name; do
        [ -n "$name" ] || continue
        if ! printf '%s\n' "$undefined_allowed" | grep -qxF "$name"; then
            protocol_refuse "participant object uses undefined symbol $name; only string, memory and stdio output routines are allowed"
            return 1
        fi
    done < <(nm -u --format=posix "$object" | awk '{ name = $1; sub(/@.*/, "", name); if (name != "") print name }')
    return 0
}
