"""Host model of StreamGate: a telemetry gate whose slow TCP client must not hurt the others.

Standard library only.  Pure functions (`crc32_ieee`, `parse_datagram`, `StreamParser`,
`RepeatFilter`, `RecordQueue`) are the ones the participant writes in C; the rest is the trusted
bench (sensors, clients, switch capture, a small socket interface with the measured TCP window
and blocking-send rules), the reference and mutant servers, and `evaluate(capture, log, plan)`.
`python gate.py --runs N [--first SEED] [--level L] [--jobs J]`.
"""
import argparse
import bisect
import collections
import dataclasses
import errno
import functools
import heapq
import math
import multiprocessing
import random
import struct
import sys
import time
import zlib

# --- protocol and measured constants -----------------------------------------------------------
RECORD_LEN = 48
DATA_LEN = 44                 # first 44 bytes of a datagram: magic..samples
DATA_FRAME = 47               # u16 length (45) + type (1) + body (44)
LOST_FRAME = 7                # u16 length (5) + type (2) + u32 count
HELLO_FRAME = 4               # u16 length (2) + type (16) + mask u8
PING_FRAME = 3                # u16 length (1) + type (17)
MAGIC = 0x5347                # "SG"
VERSION = 1
TYPE_DATA = 1
TYPE_LOST = 2
TYPE_HELLO = 16
TYPE_PING = 17
SENSOR_PORT = 5000
SERVER_PORT = 502
SENSOR_RATE = 50              # records/s in all, given by the statement
SLOT_US = 20_000              # 1/50 s
STAMP_US = 100_000            # labkit completion stamp
NET_DELAY_US = 300            # measured one way 0.2..0.5 ms (stream-probe/README.md:33)

# TCP socket model, measured on the twin (stream-probe/README.md Q2, Q3, Q5; brief calibration)
RECV_WINDOW = 4096            # peer receive window (probe README:19)
BLOCK_TIMEOUT_US = 10_000_000  # blocking send waits 10.0 s (probe README:20)
ENOBUFS = 105
EAGAIN_ERR = errno.EAGAIN
ECONNRESET = errno.ECONNRESET
EPIPE = errno.EPIPE
MAX_STACK_CLIENTS = 6         # 8 contexts: UDP + listen + 6 clients (probe README:22,36)

# scenario limits, given by the statement (brief D4/D5)
LATENCY_US = 60_000
REACT_US = 60_000            # R6's reaction time: events closer than this may be handled in either order
SILENT_MIN_US = 3_000_000
SILENT_MAX_US = 4_000_000
SILENT_EARLY_ALLOW_US = 5_000
SILENT_LATE_ALLOW_US = REACT_US
FULL_CLOSE_US = 500_000
CATCHUP_AGE = 64
CATCHUP_SLACK = 4            # the most records a window of REACT_US can hold (one every 20 ms)
CATCHUP_NEWEST = 16
CATCHUP_NEWEST_REQUIRED = CATCHUP_NEWEST - CATCHUP_SLACK
CATCHUP_LIVE_US = 500_000
MAX_CLIENTS = 4
RUN_CAP = {1: 25_000_000, 2: 45_000_000}
PING_US = 500_000
DUP_MAX_DELAY_US = 200_000
HELLO_DELAY_US = (60_000, 150_000)  # a client's first HELLO after its connect, given by the statement
CONNECT_OFFSET_MS = 20              # each connect is drawn 0..19 ms late: no grid shared with looks
TRANSIENT_HELLO_US = 250_000        # a transient's split HELLO is complete by then after its connect
RX_POOL = 14                        # S's receive packets (Zephyr's default NET_PKT_RX_COUNT)
RETRY_US = 200_000                  # what was lost on a full pool arrives again this long after room
TICK_US = 500                       # the twin's tick; a sleep rounds up by one to two of these

POLLIN = 1
POLLOUT = 4
POLLERR = 8
POLLHUP = 16
POLLNVAL = 32


class Void(Exception):
    """The trusted side's own line (capture or P log) is missing: the run cannot be judged."""


# --- pure functions ----------------------------------------------------------------------------
def crc32_ieee(data):
    """IEEE CRC-32, as the statement gives it (known answer of b"123456789" is 0xcbf43926)."""
    return zlib.crc32(data) & 0xFFFFFFFF


def build_record(source, number, time_us, samples, magic=MAGIC, version=VERSION):
    """One 48-byte datagram, big-endian, CRC-32 of the first 44 bytes."""
    head = struct.pack(">HBBII", magic, version, source, number & 0xFFFFFFFF,
                       time_us & 0xFFFFFFFF) + bytes(samples)
    assert len(head) == DATA_LEN
    return head + struct.pack(">I", crc32_ieee(head))


def parse_datagram(raw):
    """Check one datagram.  Returns (fields, None) for a good record, (None, reason) otherwise."""
    if len(raw) != RECORD_LEN:
        return None, "length"
    magic, version, source, number, t_us = struct.unpack(">HBBII", raw[:12])
    if magic != MAGIC:
        return None, "magic"
    if version != VERSION:
        return None, "version"
    if not 1 <= source <= 4:
        return None, "source"
    crc, = struct.unpack(">I", raw[44:48])
    if crc != crc32_ieee(raw[:44]):
        return None, "crc"
    return {"source": source, "number": number, "time": t_us,
            "samples": raw[12:44], "raw": raw}, None


def check_datagram(raw):
    rec, why = parse_datagram(raw)
    return why is None


def make_frame(ftype, body=b""):
    return struct.pack(">H", 1 + len(body)) + bytes([ftype]) + bytes(body)


def data_frame(raw):
    assert len(raw) >= DATA_LEN
    return make_frame(TYPE_DATA, raw[:DATA_LEN])


def lost_frame(count):
    return make_frame(TYPE_LOST, struct.pack(">I", count & 0xFFFFFFFF))


def hello_frame(mask):
    return make_frame(TYPE_HELLO, bytes([mask & 0xFF]))


def ping_frame():
    return make_frame(TYPE_PING, b"")


class StreamParser:
    """Incremental length+type frame parser: feed 1..n bytes, get whole frames."""

    def __init__(self):
        self.buf = bytearray()
        self.errors = []

    def feed(self, data):
        self.buf.extend(data)
        out = []
        while len(self.buf) >= 2:
            ln, = struct.unpack(">H", self.buf[:2])
            if ln < 1:
                self.errors.append("zero-length frame")
                del self.buf[:2]
                continue
            if len(self.buf) < 2 + ln:
                break
            raw = bytes(self.buf[:2 + ln])
            del self.buf[:2 + ln]
            ftype = raw[2]
            body = raw[3:]
            out.append((ftype, body, raw))
        return out

    def finish(self):
        return len(self.buf)


def parse_frame_raw(raw):
    """Parse one complete frame from bytes; returns (ftype, body) or raises ValueError."""
    if len(raw) < 3:
        raise ValueError("short frame")
    ln, = struct.unpack(">H", raw[:2])
    if ln != len(raw) - 2 or ln < 1:
        raise ValueError("bad length")
    return raw[2], raw[3:]


def valid_server_frame(raw):
    """Return (kind, body) if raw is a valid S->client frame, else None."""
    try:
        ftype, body = parse_frame_raw(raw)
    except ValueError:
        return None
    if ftype == TYPE_DATA:
        return ("DATA", body) if len(body) == DATA_LEN else None
    if ftype == TYPE_LOST:
        return ("LOST", struct.unpack(">I", body)[0]) if len(body) == 4 else None
    return None


def valid_client_frame(raw):
    try:
        ftype, body = parse_frame_raw(raw)
    except ValueError:
        return None
    if ftype == TYPE_HELLO:
        return ("HELLO", body[0]) if len(body) == 1 else None
    if ftype == TYPE_PING:
        return ("PING", None) if len(body) == 0 else None
    return None


class RepeatFilter:
    """Records seen before: same (source, number) is a repeat."""

    def __init__(self):
        self.seen = set()

    def add(self, source, number):
        key = (source, number)
        if key in self.seen:
            return False
        self.seen.add(key)
        return True

    def reset(self):
        self.seen.clear()


class RecordQueue:
    """Bounded queue of records that drops the oldest and counts what it dropped."""

    def __init__(self, depth):
        self.depth = depth
        self.items = collections.deque()
        self.dropped = 0

    def push(self, rec):
        dropped = None
        if self.depth is not None and len(self.items) >= self.depth:
            dropped = self.items.popleft()
            self.dropped += 1
        self.items.append(rec)
        return dropped

    def pop(self):
        return self.items.popleft() if self.items else None

    def __len__(self):
        return len(self.items)


# --- event-driven simulation, socket interface ------------------------------------------------
class _Task:
    __slots__ = ("gen", "tid", "result", "done", "blocked")

    def __init__(self, gen, tid):
        self.gen = gen
        self.tid = tid
        self.result = None
        self.done = False
        self.blocked = None


class _Sock:
    def __init__(self, sim, kind):
        self.sim = sim
        self.kind = kind
        self.closed = False
        self.errno = 0
        self.conn = None
        self.side = None
        self.port = 0

    def send(self, data, flags=0):
        return self.sim._sock_send(self, bytes(data), flags)

    def recv(self, maxlen, flags=0):
        return self.sim._sock_recv(self, maxlen, flags)

    def close(self):
        return self.sim._sock_close(self)

    def accept(self, nonblock=False):
        return self.sim._sock_accept(self, nonblock)

    def connect(self, port=SERVER_PORT, cid=""):
        return self.sim._sock_connect(self, port, cid)

    def recvfrom(self, maxlen=64, nonblock=True):
        return self.sim._sock_recvfrom(self, maxlen, nonblock)


class _UdpServer(_Sock):
    def __init__(self, sim, port=SENSOR_PORT):
        super().__init__(sim, "udp")
        self.port = port
        self.queue = collections.deque()


class _ListenSock(_Sock):
    def __init__(self, sim, port=SERVER_PORT):
        super().__init__(sim, "listen")
        self.port = port
        self.pending = collections.deque()
        self.blocked_accept = []


class _TcpEnd:
    __slots__ = ("inbuf", "eof", "closed", "seq", "inflight", "blocked_send", "blocked_recv",
                 "segs", "hidden")

    def __init__(self):
        self.inbuf = bytearray()
        self.eof = False
        self.closed = False
        self.seq = 1000
        self.inflight = 0
        self.blocked_send = []
        self.blocked_recv = []
        self.segs = collections.deque()     # S's side: lengths of the unread segments
        self.hidden = 0                     # S's side: window freed that S has not heard of


class _TcpConn:
    __slots__ = ("sim", "server", "client", "client_port", "server_port", "server_closed")

    def __init__(self, sim, server_sock, client_sock, cport, sport):
        self.sim = sim
        self.server = server_sock
        self.client = client_sock
        self.client_port = cport
        self.server_port = sport
        self.server_closed = False

    def other(self, side):
        return self.client if side == "server" else self.server

    def end(self, side):
        return self.client_side_end if side == "server" else self.server_side_end


# Per-connection byte-stream state lives on the _Sock objects so slots stay simple.
class Sim:
    """Virtual time, events, sockets, capture and the trusted P log."""

    def __init__(self, plan, level=None, seed=None, end_us=None, capture_all=True):
        self.plan = plan
        self.level = plan.level if plan is not None else level
        self.seed = plan.seed if plan is not None else seed
        self.end_us = end_us if end_us is not None else (plan.end_us if plan is not None else 1_000_000)
        self.now = 0
        self._seq = 0
        self.heap = []
        self.ready = collections.deque()
        self.tasks = []
        self.waiters = []
        self.stop = False
        self.capture = []
        self.plog = []
        self.finished = False
        self.open_server_sides = set()
        self.capture_all = capture_all
        # socket ends
        self.udp_server_sock = None
        self.listen_sock = None
        self.client_socks = {}
        self.next_task_id = 0
        self.stats = {"block_timeouts": 0, "block_waits": 0, "max_accepted_short": [],
                      "pool_peak": 0}
        self.deaf = collections.deque()     # (connection, arrival) lost on a full pool
        self.retry_due = False

    # --- time and event queue ---
    def schedule(self, t, fn):
        self._seq += 1
        heapq.heappush(self.heap, (t, self._seq, fn))

    def wake(self, task, result):
        if task.done:
            return
        task.blocked = None
        task.result = result
        self.ready.append(task)

    def spawn(self, gen):
        task = _Task(gen, self.next_task_id)
        self.next_task_id += 1
        self.tasks.append(task)
        task.result = None
        self.ready.append(task)
        return task

    def sleep(self, us):
        return self._cmd(("sleep", us))

    def _cmd(self, cmd):
        return (yield cmd)

    def run(self):
        self._stamp()
        while not self.stop:
            if self.ready:
                task = self.ready.popleft()
                if task.done:
                    continue
                self._step(task)
                continue
            if not self.heap:
                self.now = self.end_us
                break
            t, _, fn = heapq.heappop(self.heap)
            if t >= self.end_us:
                self.now = self.end_us
                break
            self.now = t
            fn()
        self.finish()

    def _stamp(self):
        if self.stop:
            return
        self.capture.append(("STAMP", self.now))
        self.plog.append(("STAMP", self.now))
        self.schedule(self.now + STAMP_US, self._stamp)

    # --- S's receive pool: a packet for each unread datagram and each unread segment from P ---
    def _pool(self):
        udp = self.udp_server_sock
        n = len(udp.queue) if udp is not None else 0
        return n + sum(len(s.end.segs) for s in self.open_server_sides)

    def _took(self):
        self.stats["pool_peak"] = max(self.stats["pool_peak"], self._pool())

    def _arrive(self, conn, arrival):
        """A TCP arrival at S: lost while the pool is full, then sent again by P, in order."""
        if self._pool() >= RX_POOL or any(c is conn for c, _ in self.deaf):
            self.deaf.append((conn, arrival))
            self._pool_room()
        else:
            arrival()

    def _pool_room(self):
        if self.deaf and not self.retry_due and self._pool() < RX_POOL:
            self.retry_due = True
            self.schedule(self.now + RETRY_US, self._retry)

    def _retry(self):
        self.retry_due = False
        waiting, self.deaf = self.deaf, collections.deque()
        for conn, arrival in waiting:
            self._arrive(conn, arrival)

    def finish(self):
        if self.finished:
            return
        self.finished = True
        self.stop = True
        for task in self.tasks:             # a connect S never answered
            if isinstance(task.blocked, tuple):
                _, cid, port = task.blocked
                self.plog.append(("CONNECT_RESULT", self.now, cid, port, 0))
        self.capture.append(("END", self.now))
        self.plog.append(("END", self.now))

    def _step(self, task):
        while True:
            try:
                cmd = task.gen.send(task.result)
            except StopIteration:
                task.done = True
                return
            except Exception as exc:  # a design error ends the task; keep the run judged
                task.done = True
                self.capture.append(("TASKERR", self.now, type(exc).__name__, str(exc)))
                return
            task.result = None
            if cmd is None:
                continue
            kind = cmd[0]
            if kind == "sleep":
                us = cmd[1]
                if us <= 0:
                    task.result = None
                    continue
                task.blocked = "sleep"
                self.schedule(self.now + us, lambda task=task: self.wake(task, None))
                return
            if kind == "poll":
                if self._poll_immediate(task, cmd[1], cmd[2]):
                    continue
                return
            if kind == "send":
                res, block = self._try_send(cmd[1], cmd[2], cmd[3], wait=True)
                if block is None:
                    task.result = res
                    continue
                self._block_send(task, cmd[1], cmd[2], cmd[3])
                return
            if kind == "recv":
                res, block = self._try_recv(cmd[1], cmd[2], cmd[3], wait=True)
                if block is None:
                    task.result = res
                    continue
                self._block_recv(task, cmd[1], cmd[2])
                return
            if kind == "accept":
                res, block = self._try_accept(cmd[1], cmd[2], wait=True)
                if block is None:
                    task.result = res
                    continue
                self._block_accept(task, cmd[1])
                return
            if kind == "recvfrom":
                sock = cmd[1]
                if sock.queue:
                    task.result = sock.queue.popleft()
                    self._pool_room()
                elif cmd[3]:
                    task.result = None
                else:
                    task.blocked = "recvfrom"
                    sock._blocked_recvfrom = getattr(sock, "_blocked_recvfrom", [])
                    sock._blocked_recvfrom.append(task)
                if task.blocked is None:
                    continue
                return
            if kind == "connect":
                _, sock, port, cid = cmd
                if len(self.open_server_sides) < MAX_STACK_CLIENTS and \
                        (self._pool() >= RX_POOL or any(c is sock for c, _ in self.deaf)):
                    self.capture.append(("TCP", self.now, "ps", sock.port, SERVER_PORT, "S", 0, b""))
                    task.blocked = ("syn", cid, sock.port)

                    def arrival(task=task, sock=sock, port=port):
                        self.wake(task, self._do_connect(sock, port, syn=False))
                    self._arrive(sock, arrival)
                    return
                task.result = self._do_connect(sock, port)
                continue
            if kind == "close":
                self._do_close(cmd[1])
                task.result = None
                continue
            if kind == "sem_wait":
                obj = cmd[1]
                if obj["count"] > 0:
                    obj["count"] -= 1
                    task.result = None
                    continue
                obj["waiters"].append(task)
                task.blocked = obj
                return
            if kind == "sem_give":
                obj = cmd[1]
                if obj["waiters"]:
                    w = obj["waiters"].pop(0)
                    self.wake(w, None)
                else:
                    obj["count"] += 1
                task.result = None
                continue
            raise ValueError("unknown command " + repr(kind))

    # --- socket generators used by designs and tests ---
    def _sock_send(self, sock, data, flags):
        res = yield from self._cmd(("send", sock, data, flags))
        return res

    def _sock_recv(self, sock, maxlen, flags):
        res = yield from self._cmd(("recv", sock, maxlen, flags))
        return res

    def _sock_close(self, sock):
        yield from self._cmd(("close", sock))
        return None

    def _sock_accept(self, sock, nonblock):
        res = yield from self._cmd(("accept", sock, nonblock))
        return res

    def _sock_connect(self, sock, port, cid):
        res = yield from self._cmd(("connect", sock, port, cid))
        return res

    def _sock_recvfrom(self, sock, maxlen, nonblock):
        res = yield from self._cmd(("recvfrom", sock, maxlen, nonblock))
        return res

    def poll(self, fds, timeout_ms=-1):
        res = yield from self._cmd(("poll", fds, timeout_ms))
        return res

    def sem(self):
        return {"count": 0, "waiters": []}

    def sem_wait(self, sem):
        yield from self._cmd(("sem_wait", sem))

    def sem_give(self, sem):
        yield from self._cmd(("sem_give", sem))

    # --- poll mechanics ---
    def _revents(self, sock, mask):
        if sock.closed:
            return POLLNVAL
        rev = 0
        if mask & POLLIN:
            if sock.kind == "udp":
                if sock.queue:
                    rev |= POLLIN
            elif sock.kind == "listen":
                if sock.pending:
                    rev |= POLLIN
            elif sock.kind == "tcp":
                end = sock.end
                if end.inbuf or end.eof:
                    rev |= POLLIN
                if end.eof:
                    rev |= POLLHUP
            else:
                if sock.kind == "client":
                    if sock.pending:
                        rev |= POLLIN
        if mask & POLLOUT and sock.kind == "tcp":
            end = sock.end
            if not end.closed and not end.eof and self._window_free(sock) > 0:
                rev |= POLLOUT
        if sock.kind == "tcp" and sock.end.eof:
            rev |= POLLHUP
        return rev

    def _poll_check(self, fds, maskall=True):
        out = []
        for sock, mask in fds:
            rev = self._revents(sock, mask)
            if rev:
                out.append((sock, rev))
        return out

    def _poll_immediate(self, task, fds, timeout_ms):
        out = self._poll_check(fds)
        if out or timeout_ms == 0:
            task.result = out
            return True
        w = {"task": task, "fds": fds, "active": True, "timer": None}
        self.waiters.append(w)
        task.blocked = w
        if timeout_ms is not None and timeout_ms > 0:
            def fire(w=w):
                if w["active"]:
                    w["active"] = False
                    try:
                        self.waiters.remove(w)
                    except ValueError:
                        pass
                    self.wake(w["task"], [])
            self.schedule(self.now + timeout_ms * 1000, fire)
        return False

    def _check_waiters(self):
        if not self.waiters:
            return
        keep = []
        for w in self.waiters:
            if not w["active"]:
                continue
            out = self._poll_check(w["fds"])
            if out:
                w["active"] = False
                self.wake(w["task"], out)
            else:
                keep.append(w)
        self.waiters = keep

    # --- UDP, listen, TCP connection setup ---
    def make_udp_server(self, port=SENSOR_PORT):
        sock = _UdpServer(self, port)
        self.udp_server_sock = sock
        return sock

    def make_listen(self, port=SERVER_PORT):
        sock = _ListenSock(self, port)
        self.listen_sock = sock
        return sock

    def make_client_sock(self, port):
        sock = _Sock(self, "tcp")
        sock.side = "client"
        sock.port = port
        sock.end = _TcpEnd()
        sock.peer = None
        sock._pending = None
        sock.pending = False
        sock.conn_id = None
        self.client_socks[port] = sock
        return sock

    def _window_free(self, sock):
        if sock.kind != "tcp":
            return 0
        peer = sock.peer
        if peer is None or peer.closed:
            return 0
        # bytes accepted into peer's stream but not yet read by the peer app
        return RECV_WINDOW - len(peer.end.inbuf) - peer.end.inflight - sock.end.hidden

    def _do_connect(self, client_sock, port, syn=True):
        if len(self.open_server_sides) >= MAX_STACK_CLIENTS:
            self.capture.append(("TCP", self.now, "sp", SERVER_PORT, client_sock.port,
                                 "RA", 0, b""))
            return False
        server_sock = _Sock(self, "tcp")
        server_sock.side = "server"
        server_sock.port = SERVER_PORT
        server_sock.end = _TcpEnd()
        server_sock.peer = client_sock
        server_sock.conn_id = ("s", client_sock.port)
        client_sock.peer = server_sock
        client_sock.conn_id = ("c", client_sock.port)
        client_sock.end.seq = 5000
        server_sock.end.seq = 1000
        self.open_server_sides.add(server_sock)
        if syn:
            self.capture.append(("TCP", self.now, "ps", client_sock.port, SERVER_PORT, "S", 0, b""))
        self.capture.append(("TCP", self.now, "sp", SERVER_PORT, client_sock.port, "SA", 0, b""))
        ls = self.listen_sock
        if ls is not None and not ls.closed:
            ls.pending.append(server_sock)
            self._wake_sock(ls)
        return True

    def _try_accept(self, sock, nonblock, wait=False):
        if sock.kind == "listen":
            if sock.pending:
                return sock.pending.popleft(), None
            if nonblock:
                return None, None
            return None, "accept"
        return None, None

    def _block_accept(self, task, sock):
        task.blocked = "accept"
        sock.blocked_accept = getattr(sock, "blocked_accept", [])
        sock.blocked_accept.append(task)

    # --- TCP send/recv and close ---
    def _log_tcp(self, sender, data, flags):
        side = sender.side
        if side == "server":
            sp, dp = SERVER_PORT, sender.peer.port
            direction = "sp"
        else:
            sp, dp = sender.port, SERVER_PORT
            direction = "ps"
        seq = sender.end.seq
        if data:
            sender.end.seq += len(data)
        if self.capture_all:
            self.capture.append(("TCP", self.now, direction, sp, dp, flags, seq, data))

    def _try_send(self, sock, data, flags, wait=True):
        if sock.kind != "tcp":
            sock.errno = ENOTSUP if False else errno.EBADF
            return -1, None
        end = sock.end
        if end.closed or sock.closed:
            sock.errno = EPIPE
            return -1, None
        if sock.peer is None or sock.peer.closed and sock.peer.end.eof and False:
            pass
        if sock.peer is None or sock.peer.closed:
            # peer closed; TCP may accept then reset, but for the model it fails
            sock.errno = ECONNRESET
            return -1, None
        if len(data) == 0:
            return 0, None
        free = self._window_free(sock)
        if free > 0:
            n = min(free, len(data))
            chunk = data[:n]
            self._log_tcp(sock, chunk, "PA")
            peer = sock.peer
            peer.end.inflight += n
            dest_end = peer.end

            def deliver():
                dest_end.inflight -= n
                if not dest_end.closed:
                    dest_end.inbuf.extend(chunk)
                    if peer.side == "server":
                        dest_end.segs.append(n)
                        self._took()
                    self._wake_sock(peer)
                    self._wake_sock(sock)
                    self._check_waiters()
                self._wake_recv(peer)
                self._wake_send_waiters(sock)

            def reach(peer=peer, deliver=deliver):
                if peer.side == "server":
                    self._arrive(peer, deliver)
                else:
                    deliver()
            self.schedule(self.now + NET_DELAY_US, reach)
            self._check_waiters()
            return n, None
        # no window room
        if flags & 0x40:  # MSG_DONTWAIT
            sock.errno = EAGAIN_ERR
            return -1, None
        if not wait:
            sock.errno = EAGAIN_ERR
            return -1, None
        return None, "send"

    def _block_send(self, task, sock, data, flags):
        entry = {"task": task, "sock": sock, "data": data, "active": True}
        sock.end.blocked_send.append(entry)
        task.blocked = entry
        self.stats["block_waits"] += 1

        def timeout():
            if not entry["active"]:
                return
            entry["active"] = False
            try:
                sock.end.blocked_send.remove(entry)
            except ValueError:
                pass
            sock.errno = ENOBUFS
            self.stats["block_timeouts"] += 1
            self.wake(task, -1)
        self.schedule(self.now + BLOCK_TIMEOUT_US, timeout)

    def _wake_send_waiters(self, sock):
        for entry in list(sock.end.blocked_send):
            if not entry["active"]:
                continue
            if sock.peer is None or sock.peer.closed:
                entry["active"] = False
                sock.end.blocked_send.remove(entry)
                sock.errno = ECONNRESET
                self.wake(entry["task"], -1)
                continue
            if self._window_free(sock) > 0:
                entry["active"] = False
                sock.end.blocked_send.remove(entry)
                res, _ = self._try_send(sock, entry["data"], 0, wait=False)
                self.wake(entry["task"], res)

    def _try_recv(self, sock, maxlen, flags, wait=True):
        if sock.kind != "tcp":
            return None, None
        end = sock.end
        if end.inbuf:
            n = min(maxlen, len(end.inbuf))
            data = bytes(end.inbuf[:n])
            del end.inbuf[:n]
            peer = sock.peer
            if sock.side == "server":
                left = n
                while left and end.segs:
                    used = min(left, end.segs[0])
                    left -= used
                    end.segs[0] -= used
                    if not end.segs[0]:
                        end.segs.popleft()
                self._pool_room()
            if peer is not None and peer.kind == "tcp":
                if sock.side == "client":
                    self._window_update(peer, n)
                else:
                    self._wake_send_waiters(peer)
            self._check_waiters()
            return data, None
        if end.eof or end.closed:
            return b"", None
        if flags & 0x40:
            sock.errno = EAGAIN_ERR
            return None, None
        if not wait:
            sock.errno = EAGAIN_ERR
            return None, None
        return None, "recv"

    def _window_update(self, server, freed):
        """P read `freed` bytes: S hears of it at once, or when its pool has room again."""
        if self._pool() >= RX_POOL or any(c is server for c, _ in self.deaf):
            asked = server.end.hidden > 0
            server.end.hidden += freed
            if not asked:
                def arrival():
                    server.end.hidden = 0
                    self._wake_send_waiters(server)
                    self._check_waiters()
                self._arrive(server, arrival)
        else:
            server.end.hidden = 0
            self._wake_send_waiters(server)

    def _block_recv(self, task, sock):
        sock.end.blocked_recv.append(task)
        task.blocked = sock.end.blocked_recv

    def _wake_recv(self, sock):
        waiters = sock.end.blocked_recv
        while waiters and (sock.end.inbuf or sock.end.eof or sock.end.closed):
            task = waiters.pop(0)
            if task.blocked:
                task.blocked = None
                res, _ = self._try_recv(sock, 65536, 0, wait=False)
                task.result = res
                self.ready.append(task)

    def _do_close(self, sock):
        if sock.kind == "listen":
            sock.closed = True
            return
        if sock.kind != "tcp":
            sock.closed = True
            return
        if sock.closed:
            return
        sock.closed = True
        end = sock.end
        if end.closed:
            return
        end.closed = True
        end.eof = True
        self._log_tcp(sock, b"", "FA")
        if sock.side == "server":
            self.open_server_sides.discard(sock)
        if sock.side == "server":
            self._pool_room()
        peer = sock.peer
        if peer is not None:
            if sock.side == "client":
                self._arrive(peer, lambda: self._saw_close(sock, peer))
            else:
                self._saw_close(sock, peer)
        self._check_waiters()

    def _saw_close(self, sock, peer):
        peer.end.eof = True
        if peer.side == "server" and sock.side == "server":
            self.open_server_sides.discard(peer)
        self._wake_send_waiters(peer)
        self._wake_send_waiters(sock)
        for task in list(sock.end.blocked_recv):
            if task.blocked:
                task.blocked = None
                task.result = b""
                self.ready.append(task)
        for task in list(peer.end.blocked_recv):
            if task.blocked:
                task.blocked = None
                task.result = b""
                self.ready.append(task)
        self._wake_sock(peer)
        self._wake_sock(sock)
        self._check_waiters()

    def _wake_sock(self, sock):
        if sock.kind == "listen":
            lst = getattr(sock, "blocked_accept", [])
            while lst and sock.pending:
                task = lst.pop(0)
                if task.blocked:
                    task.blocked = None
                    task.result = sock.pending.popleft()
                    self.ready.append(task)
        elif sock.kind == "udp":
            lst = getattr(sock, "_blocked_recvfrom", [])
            while lst and sock.queue:
                task = lst.pop(0)
                if task.blocked:
                    task.blocked = None
                    task.result = sock.queue.popleft()
                    self.ready.append(task)
                    self._pool_room()
        self._check_waiters()

    def sensor_send(self, t, raw, src, num, kind, reason=""):
        """P's sensor puts one datagram on the switch at time t (called by a scheduled event)."""
        self.plog.append(("SENSOR", t, src, num, kind, reason))
        self.capture.append(("UDP", t, src, num, raw))
        udp = self.udp_server_sock

        def deliver():
            if udp is not None and not udp.closed and self._pool() < RX_POOL:
                udp.queue.append(raw)
                self._took()
                self._wake_sock(udp)
        self.schedule(t + NET_DELAY_US, deliver)


# --- plans (drawn per seed; P plays every sensor and client after the plan) -------------------
@dataclasses.dataclass
class SensorEv:
    t: int
    raw: bytes
    src: int
    num: int
    kind: str
    reason: str = ""


@dataclasses.dataclass
class ConnScript:
    cid: str
    port: int
    role: str                 # healthy, slow, silent, transient, too_many
    connect_us: int
    close_us: int | None
    mask: int
    hellos: list              # [(t, mask, split_us, split_cut)]
    pings: list               # times (us)
    glued: dict               # t -> (mask, [pings]) combined segment PING+HELLO
    stop_read_us: int | None = None
    resume_read_us: int | None = None
    stop_frames_us: int | None = None
    expect_served: bool = True
    split_us: int = 0
    split_cut: int = 0

    def all_hellos(self):
        """Every HELLO the connection sends: (t, mask, split_us, cut), the glued ones too."""
        return sorted(self.hellos + [(t, m, 0, 0) for t, (m, _) in self.glued.items()])


@dataclasses.dataclass
class Plan:
    level: int
    seed: int
    end_us: int
    sensor_events: list
    conns: list
    special_boundary: tuple | None = None


def _make_sensor_events(rng, level, end_us, special):
    """50 records/s in slots of 20 ms, drawn source order, repeats and spoiled records."""
    slots = int((end_us - 100_000) // SLOT_US)
    sources_cycle = []
    for _ in range((slots // 4) + 2):
        p = [1, 2, 3, 4]
        rng.shuffle(p)
        sources_cycle.extend(p)
    bad_slots = {22: "crc", 25: "version", 28: "length"}
    dup_slots = {30, 37}
    for i in range(slots):
        r = rng.random()
        if i not in bad_slots and i not in dup_slots:
            if r < 0.025:
                bad_slots[i] = rng.choice(("crc", "version", "length"))
            elif r < 0.06:
                dup_slots.add(i)
    # descriptors in time order: (t, kind, src, reason, samples/ref, dup_of_index)
    descs = []
    for i in range(slots):
        t = 20_000 + i * SLOT_US
        src = sources_cycle[i]
        if i in dup_slots:
            choices = [j for j in range(max(0, len(descs) - 8), len(descs))
                       if descs[j][1] == "good" and descs[j][2] == src
                       and 40_000 <= t - descs[j][0] <= DUP_MAX_DELAY_US]
            if choices:
                j = rng.choice(choices)
                descs.append([t, "dup", src, "repeat", None, descs[j]])
                continue
        if i in bad_slots:
            descs.append([t, "bad", src, bad_slots[i], None, None])
        else:
            descs.append([t, "good", src, "", None, None])
    if special is not None:
        t_orig, src_orig, mask = special
        delay = rng.randrange(185_000, 200_001)
        gd = [t_orig, "good", src_orig, "", None, None]
        descs.append(gd)
        descs.append([t_orig + delay, "dup", src_orig, "repeat", None, gd])
    descs.sort(key=lambda d: (d[0], 0 if d[1] == "dup" else 1))
    # numbers per source follow time order; duplicates copy their original raw bytes
    numbers = {s: 0 for s in (1, 2, 3, 4)}
    events = []
    for idx, d in enumerate(descs):
        t, kind, src, reason, _, ref = d
        if kind == "dup":
            raw = ref[4]
            if raw is None:
                continue
            rec, _ = parse_datagram(raw)
            events.append(SensorEv(t, raw, rec["source"], rec["number"], "dup", reason))
            continue
        numbers[src] += 1
        num = numbers[src]
        samples = bytes(rng.randrange(256) for _ in range(32))
        raw = build_record(src, num, t & 0xFFFFFFFF, samples)
        if kind == "bad":
            if reason == "crc":
                b = bytearray(raw)
                b[20] ^= 0xA5
                raw = bytes(b)
            elif reason == "version":
                b = bytearray(raw)
                b[2] = 2
                b[44:48] = struct.pack(">I", crc32_ieee(bytes(b[:44])))
                raw = bytes(b)
            else:
                raw = raw[:47] if (idx % 2) else raw + b"\x00"
        else:
            d[4] = raw
        events.append(SensorEv(t, raw, src, num, kind, reason))
    events.sort(key=lambda e: e.t)
    return events


def _mk_conn(level, rng, cid, port, role, connect_us, close_us, mask, persistent=False,
             want_split=False, want_glue=False, stop_read=None, resume=None, stop_frames=None,
             expect_served=True, offset_us=None, hello_us=None):
    if offset_us is None:
        offset_us = rng.randrange(CONNECT_OFFSET_MS) * 1000
    if hello_us is None:
        hello_us = rng.randrange(HELLO_DELAY_US[0] // 1000, HELLO_DELAY_US[1] // 1000 + 1) * 1000
    connect_us += offset_us
    split_us = 0
    split_cut = 0
    if want_split:
        split_us = rng.randrange(100_000, (300_000 if not persistent else 300_001))
        if role == "transient":
            # it is open for 0.53 s: the HELLO is whole by 250 ms, so that records are owed
            split_us = 100_000 + split_us % (TRANSIENT_HELLO_US - 100_000 - hello_us + 1)
        split_cut = rng.choice((2, 3))
    hellos = [(connect_us + hello_us, mask, split_us, split_cut)]
    glued = {}
    pings = []
    end_for_frames = close_us if (close_us is not None and stop_frames is None) else \
        (stop_frames if stop_frames is not None else
         (close_us if close_us is not None else connect_us + 30_000_000))
    t = connect_us + PING_US
    if want_glue:
        m2 = 3 if mask != 3 else 5
        # the HELLO after PING changes the mask (mask 15 -> 3 removes sources 3 and 4)
        m1 = 15
        hellos[0] = (connect_us + hello_us, m1, 0, 0)
        glue_t = connect_us + PING_US
        glued[glue_t] = (m2, 1)
        pings.append(glue_t)
        t = glue_t + PING_US
    limit = end_for_frames
    while t < limit - 10_000:
        if pings and abs(t - pings[-1]) < 1000 and want_glue and t == connect_us + PING_US:
            pass
        pings.append(t)
        t += PING_US
    pings = sorted(set(pings))
    return ConnScript(cid=cid, port=port, role=role, connect_us=connect_us,
                      close_us=close_us, mask=mask, hellos=hellos, pings=pings, glued=glued,
                      stop_read_us=stop_read, resume_read_us=resume,
                      stop_frames_us=stop_frames, expect_served=expect_served,
                      split_us=split_us, split_cut=split_cut)


def draw(level, seed):
    """Deterministic plan of one run: sensors, client connections, masks, stops and repeats."""
    rng = random.Random(seed * 1000003 + level * 9176 + 17)
    if level == 1:
        return _draw_l1(rng, seed)
    if level == 2:
        return _draw_l2(rng, seed)
    raise ValueError("level")


def _draw_l1(rng, seed):
    # 8 connections on each of two clients, 0.95 s each, 0.05 s between: 16 connections a run.
    conns = []
    port = 41000 + (seed % 1000) * 2
    t_start = 200_000
    dur = 950_000
    gap = 200_000
    # special boundary: c0 connection index 3 closes, the next connects 200 ms later (offset 0),
    # its HELLO 60 ms after that, unsplit; the repeated record sits 140 ms after the close,
    # 60 ms before the connect, and its repeat 185..200 ms after it (>= 65 ms after the HELLO)
    special_close = t_start + 3 * (dur + gap) + dur
    special_src = rng.randrange(1, 5)
    boundary_mask = 1 << (special_src - 1)
    boundary_mask = boundary_mask | rng.randrange(1, 5) & 0b11
    if not (1 <= boundary_mask <= 15):
        boundary_mask = 1
    special = (special_close + 140_000, special_src, boundary_mask)
    for ci, cname in enumerate(("c0", "c1")):
        for k in range(8):
            ct = t_start + k * (dur + gap)
            close = ct + dur
            is_last = (k == 7)
            glue = (ci == 0 and k == 1) or (ci == 1 and k == 4)
            split = (ci == 0 and k in (0, 5)) or (ci == 1 and k in (2, 6))
            boundary = ci == 0 and k == 4
            if boundary:
                mask = boundary_mask
                split = False
                glue = False
            elif glue:
                mask = 15
            elif ci == 1 and k == 0:
                mask = 15
            else:
                mask = rng.randrange(1, 15)
            conns.append(_mk_conn(1, rng, f"{cname}_{k}", port, "healthy", ct,
                                  None if is_last else close, mask,
                                  persistent=False, want_split=split, want_glue=glue,
                                  offset_us=0 if boundary else None,
                                  hello_us=HELLO_DELAY_US[0] if boundary else None))
            port += 1
    end_us = t_start + 8 * (dur + gap) + 200_000
    events = _make_sensor_events(rng, 1, end_us, special)
    return Plan(1, seed, end_us, events, conns, special)


def _draw_l2(rng, seed):
    conns = []
    port = 45000 + (seed % 1000) * 2
    dur_stop = rng.randrange(5_000_000, 12_000_001)
    slow_stop = 2_000_000
    slow_resume = slow_stop + dur_stop
    stop_frames = 1_500_000
    slow_mask = rng.choice((7, 11, 13, 14))   # three of four sources: stall always overflows 64+window
    # initial four clients: two healthy (one split, one glued mask change), slow, silent
    h0_mask = 15
    conns.append(_mk_conn(2, rng, "h0", port, "healthy", 200_000, None, h0_mask,
                          persistent=True, want_glue=True))
    port += 1
    h1_mask = rng.randrange(1, 15)
    conns.append(_mk_conn(2, rng, "h1", port, "healthy", 250_000, None, h1_mask,
                          persistent=True, want_split=True))
    port += 1
    conns.append(_mk_conn(2, rng, "slow", port, "slow", 300_000, None, slow_mask,
                          persistent=True, want_split=False, stop_read=slow_stop,
                          resume=slow_resume))
    port += 1
    conns.append(_mk_conn(2, rng, "silent", port, "silent", 350_000, None, rng.randrange(1, 15),
                          persistent=True, want_split=False, stop_frames=stop_frames))
    port += 1
    # fifth: too many, arrives 100 ms after the slow client stops reading (four are active)
    conns.append(_mk_conn(2, rng, "fifth", port, "too_many", slow_stop + 100_000,
                          None, rng.randrange(1, 15), persistent=True,
                          expect_served=False))
    port += 1
    # after the silent timeout window: eight transient clients, one slot at a time;
    # the gap between one close and the next connect is 200 ms (> 2 * REACT_US)
    trans_start = stop_frames + 4_500_000
    t_boundary_close = None
    for k in range(8):
        ct = trans_start + k * 750_000
        close = ct + 550_000
        # two sources or more: a short connection must be owed a record
        mask = rng.choice([m for m in range(1, 15) if bin(m).count("1") >= 2])
        if k == 3:
            t_boundary_close = close
        split = (k % 3 == 0)
        conns.append(_mk_conn(2, rng, f"tr{k}", port, "transient", ct, close, mask,
                              persistent=False, want_split=split,
                              offset_us=0 if k == 4 else None,
                              hello_us=HELLO_DELAY_US[0] if k == 4 else None))
        port += 1
    # special repeat across a transient reconnect (k=3 closes; k=4 connects 200 ms later)
    special_src = 1
    special_mask = 1 << (special_src - 1)
    tr4 = next(c for c in conns if c.cid == "tr4")
    tr4.mask = special_mask | rng.randrange(1, 4)
    tr4.hellos = [(tr4.connect_us + HELLO_DELAY_US[0], tr4.mask, 0, 0)]
    tr4.split_us = 0
    special = (t_boundary_close + 140_000, special_src, tr4.mask)
    end_us = max(slow_resume + 2_000_000, trans_start + 8 * 750_000 + 500_000)
    events = _make_sensor_events(rng, 2, end_us, special)
    return Plan(2, seed, end_us, events, conns, special)


# --- client (P) tasks and the socket design policies ------------------------------------------
@dataclasses.dataclass(frozen=True)
class Policy:
    name: str = "reference"
    loop: str = "poll"              # poll, look10, look40, look100, threads, blocking_one, silent
    order: str = "udp"              # for look loops: udp (datagrams first), cli (clients first)
    depth: int | None = 16
    drop: str = "oldest"            # oldest, newest
    lost_mode: str = "marker"       # marker, on_take, before_older, wrong_count, never
    short_as_all: bool = False
    partial_drop: bool = False
    mask_mode: str = "normal"       # normal, ignored, inverted, after_count, before_hello
    dedupe: str = "global"          # global, none, one_deep, reset_connect, by_number
    accept_bad: tuple = ()
    send_len: str = "data"          # data, data_crc, little
    parser: str = "normal"          # normal, one_frame_recv
    silent_mode: str = "app"        # app, keepalive, never, early (1.0 s)
    silent_threshold_us: int = 3_500_000
    silent_whole_ms: bool = False
    max_clients: int = 4
    close_on_drop: bool = False
    leak_eof: bool = False
    fake: str | None = None         # lost_everything, replay_last, slow_only, fixed
    fake_index: int = 1
    late_send_us: int = 0           # look loops: send this long after the datagrams were read;
                                    # the next sleep is shorter by as much, so looks stay a
                                    # period apart


LOOK_PERIOD_US = {"look10": 10_000, "look40": 40_000, "look100": 100_000}


REFERENCE = Policy()


def _client_frames(capture, cport):
    """Client->S frames on one connection with the capture time their last byte crossed."""
    segs = [(e[3], e[6], e[7]) for e in capture
            if e[0] == "TCP" and e[2] == "ps" and e[3] == cport and e[7]]
    if not segs:
        return []
    segs.sort(key=lambda x: x[1])
    stream = bytearray()
    times = []
    for seq, data in [(s[1], s[2]) for s in segs]:
        # streams start at seq 5000, no gaps on the fixed link
        off = seq - 5000
        for i, b in enumerate(data):
            if off + i == len(stream):
                stream.append(b)
                times.append(next(s[0] for s in segs if s[1] == seq))
    frames = []
    pos = 0
    while pos + 2 <= len(stream):
        ln, = struct.unpack(">H", stream[pos:pos + 2])
        if ln < 1 or pos + 2 + ln > len(stream):
            break
        raw = bytes(stream[pos:pos + 2 + ln])
        t_end = times[pos + 1 + ln] if pos + 1 + ln < len(times) else times[-1]
        frames.append((t_end, raw))
        pos += 2 + ln
    return frames


def _send_hello_partial(sim, sock, raw, cut):
    return sock.send(raw[:cut], 0x40)


def client_task(sim, plan, script):
    """One trusted P client connection: connect, HELLO (sometimes split), PINGs, reads, stops."""
    port = script.port
    cid = script.cid
    role = script.role
    events = []
    hellos = script.hellos
    # first HELLO, possibly split into two segments
    h0 = build_hello(hellos[0][1])
    events.append((hellos[0][0], "hello", (h0, hellos[0][2], hellos[0][3])))
    for (t, mask, sp, cut) in hellos[1:]:
        events.append((t, "hello", (build_hello(mask), 0, 0)))
    for t in script.pings:
        if t in script.glued:
            m2, _n = script.glued[t]
            events.append((t, "glue", (ping_frame() + build_hello(m2),)))
        else:
            events.append((t, "ping", ()))
    if script.stop_read_us is not None:
        events.append((script.stop_read_us, "stop_read", ()))
    if script.resume_read_us is not None:
        events.append((script.resume_read_us, "resume_read", ()))
    if script.stop_frames_us is not None:
        events.append((script.stop_frames_us, "stop_frames", ()))
    if script.close_us is not None:
        events.append((script.close_us, "close", ()))
    events.sort(key=lambda x: (x[0], 0 if x[1] in ("close",) else 1))
    sim.plog.append(("CONNECT", sim.now, cid, port, role))
    sock = sim.make_client_sock(port)
    ok = yield from sock.connect(SERVER_PORT, cid)
    sim.plog.append(("CONNECT_RESULT", sim.now, cid, port, 1 if ok else 0))
    if not ok:
        sock.closed = True
        return
    reading = True
    finished = False
    frames_seen = 0
    parser = StreamParser()
    to_send_flags = 0x40
    # a client that has stopped frames still answers its stack; this marker is for the log
    sim.plog.append(("STACK_ALIVE", sim.now, cid, port))
    while not finished and sim.now < plan.end_us:
        # events due now
        while events and events[0][0] <= sim.now:
            t, kind, data = events.pop(0)
            if kind == "hello":
                raw, split_us, cut = data
                if split_us:
                    ret = yield from sock.send(raw[:cut], to_send_flags)
                    sim.plog.append(("SEND", sim.now, cid, port, "HELLO_PART1"))
                    if ret is not None and ret > 0:
                        sim.schedule(sim.now + split_us,
                                     lambda sock=sock, raw=raw, cut=cut,
                                     cid=cid, port=port: sim.spawn(
                                         _send_later(sim, sock, raw[cut:], cid, port)))
                else:
                    yield from sock.send(raw, to_send_flags)
                    sim.plog.append(("SEND", sim.now, cid, port, "HELLO"))
            elif kind == "glue":
                yield from sock.send(data[0], to_send_flags)
                sim.plog.append(("SEND", sim.now, cid, port, "GLUED"))
            elif kind == "ping":
                yield from sock.send(ping_frame(), to_send_flags)
                sim.plog.append(("SEND", sim.now, cid, port, "PING"))
            elif kind == "stop_read":
                reading = False
                sim.plog.append(("STOP_READ", sim.now, cid, port))
            elif kind == "resume_read":
                reading = True
                sim.plog.append(("RESUME_READ", sim.now, cid, port))
            elif kind == "stop_frames":
                sim.plog.append(("STOP_FRAMES", sim.now, cid, port))
                # pings after this time are removed from the script list at draw time; drop them
                events = [e for e in events if not (e[1] in ("ping", "glue") and
                                                    e[0] > sim.now)]
            elif kind == "close":
                sim.plog.append(("CLOSE", sim.now, cid, port))
                yield from sock.close()
                finished = True
                break
        if finished:
            break
        if sock.closed:
            finished = True
            break
        next_t = events[0][0] if events else None
        timeout_ms = -1 if next_t is None else max(1, (next_t - sim.now + 999) // 1000)
        if not reading and next_t is None:
            timeout_ms = 1000
        fds = [(sock, POLLIN)] if reading else []
        if not fds:
            # wait for the next scripted event (resume/stop_frames/close)
            if next_t is None:
                break
            yield from sim.poll([], timeout_ms)
            continue
        res = yield from sim.poll(fds, timeout_ms)
        if res and reading:
            while True:
                data = yield from sock.recv(4096, 0x40)
                if data is None:
                    break
                if data == b"":
                    sim.plog.append(("EOF", sim.now, cid, port))
                    finished = True
                    break
                for ftype, body, raw in parser.feed(data):
                    if ftype == TYPE_DATA and len(body) == DATA_LEN:
                        src = body[3]
                        num = struct.unpack(">I", body[4:8])[0]
                        sim.plog.append(("RECV", sim.now, cid, port, src, num))
                        frames_seen += 1
                    elif ftype == TYPE_LOST and len(body) == 4:
                        n = struct.unpack(">I", body)[0]
                        sim.plog.append(("RECV_LOST", sim.now, cid, port, n))
                    else:
                        sim.plog.append(("RECV_BAD", sim.now, cid, port))
                if sock.end.eof:
                    data2 = yield from sock.recv(4096, 0x40)
                    if data2 == b"":
                        sim.plog.append(("EOF", sim.now, cid, port))
                        finished = True
                        break
        if finished:
            break
    if not sock.closed:
        yield from sock.close()


def _send_later(sim, sock, data, cid, port):
    if sock.closed:
        return
    yield from sock.send(data, 0x40)
    sim.plog.append(("SEND", sim.now, cid, port, "HELLO_PART2"))


def build_hello(mask):
    return hello_frame(mask)


class _Entry:
    __slots__ = ("kind", "raw", "count", "frame", "off")

    def __init__(self, kind, raw=None, count=0):
        self.kind = kind
        self.raw = raw
        self.count = count
        self.frame = None
        self.off = 0


class _Client:
    __slots__ = ("sock", "mask", "last_frame", "entries", "record_count", "pending_loss",
                 "rxbuf", "parser", "index", "last_raw", "closed", "sem", "active",
                 "fake_fixed", "leaked")

    def __init__(self, sock, index):
        self.sock = sock
        self.mask = 0
        self.last_frame = 0
        self.entries = []
        self.record_count = 0
        self.pending_loss = 0
        self.rxbuf = bytearray()
        self.parser = StreamParser()
        self.index = index
        self.last_raw = None
        self.closed = False
        self.sem = None
        self.active = True
        self.fake_fixed = build_record(1, 1, 0, bytes(32))
        self.leaked = False


def _build_output_frame(pol, entry):
    if entry.kind == "L":
        fr = lost_frame(entry.count)
    else:
        raw = entry.raw
        if pol.send_len == "data_crc":
            body = raw[:48] if len(raw) >= 48 else raw
            fr = make_frame(TYPE_DATA, body)
        else:
            fr = make_frame(TYPE_DATA, raw[:DATA_LEN])
        if pol.send_len == "little":
            fr = struct.pack("<H", len(fr) - 2) + fr[2:]
    return fr


def _add_loss_marker_at_end(c, n=1):
    if c.entries and c.entries[-1].kind == "L" and c.entries[-1].frame is None:
        c.entries[-1].count += n
    else:
        c.entries.append(_Entry("L", count=n))


def _add_loss_marker_front(c, n=1):
    if c.entries and c.entries[0].kind == "L" and c.entries[0].frame is None:
        c.entries[0].count += n
    else:
        c.entries.insert(0, _Entry("L", count=n))


def enqueue_record(pol, c, raw, src, num):
    """Put one good record into client c's bounded queue; return True when a drop happened."""
    eff_mask = c.mask
    if pol.mask_mode == "inverted":
        eff_mask = (~c.mask) & 0x0F
    if pol.mask_mode == "ignored":
        eff_mask = 0x0F
    if not (eff_mask & (1 << (src - 1))):
        if pol.mask_mode == "after_count" and pol.depth is not None and \
                c.record_count >= pol.depth:
            if pol.lost_mode == "on_take":
                c.pending_loss += 1
            else:
                _add_loss_marker_at_end(c, 1)
            return True
        return False
    if pol.fake == "replay_last":
        if c.last_raw is None:
            c.last_raw = raw
        else:
            raw = c.last_raw
    elif pol.fake == "fixed":
        raw = c.fake_fixed
    if pol.fake == "lost_everything":
        if pol.lost_mode == "on_take":
            c.pending_loss += 1
        else:
            _add_loss_marker_at_end(c, 1)
        return True
    depth = pol.depth
    dropped = False
    head_partial = bool(c.entries and c.entries[0].kind == "D" and
                        c.entries[0].frame is not None and c.entries[0].off > 0)
    queued_count = c.record_count - (1 if head_partial else 0)
    if depth is not None and queued_count >= depth:
        dropped = True
        if pol.drop == "newest" or pol.lost_mode == "before_older":
            if pol.lost_mode == "on_take":
                c.pending_loss += 1
            elif pol.lost_mode == "never":
                pass
            elif pol.lost_mode == "wrong_count":
                _add_loss_marker_at_end(c, 2)
            elif pol.lost_mode == "before_older":
                # keep older waiting records, drop the newcomer, report before the older ones
                if len(c.entries) > 0 and c.entries[1 if head_partial else 0].kind == "L" \
                        and c.entries[1 if head_partial else 0].frame is None:
                    c.entries[1 if head_partial else 0].count += 1
                else:
                    c.entries.insert(1 if head_partial else 0, _Entry("L", count=1))
            else:
                _add_loss_marker_at_end(c, 1)
            return dropped
        # drop the oldest waiting DATA (the in-flight partial head is never dropped)
        start = 1 if head_partial else 0
        i = next(k for k in range(start, len(c.entries)) if c.entries[k].kind == "D")
        if pol.partial_drop and head_partial:
            del c.entries[0]
        else:
            if pol.lost_mode == "never" or pol.lost_mode == "on_take":
                del c.entries[i]
            elif i > 0 and c.entries[i - 1].kind == "L":
                m = c.entries[i - 1]
                if i - 1 == 0 and m.frame is not None:
                    c.entries.insert(i, _Entry("L", count=1))
                    del c.entries[i + 1]
                else:
                    if pol.lost_mode == "wrong_count":
                        m.count += 2
                    else:
                        m.count += 1
                    del c.entries[i]
            else:
                c.entries[i] = _Entry("L", count=2 if pol.lost_mode == "wrong_count" else 1)
        c.record_count -= 1
        if pol.lost_mode == "on_take":
            c.pending_loss += 1
    c.entries.append(_Entry("D", raw=raw))
    c.record_count += 1
    return dropped


def try_send_nonblocking(sim, pol, c):
    """Send as much as fits; yields only inside socket sends."""
    sock = c.sock
    while c.entries or c.pending_loss:
        if sock.closed or c.closed:
            return
        free = sim._window_free(sock)
        if free <= 0:
            return
        if pol.lost_mode == "on_take":
            head_partial = bool(c.entries and c.entries[0].kind == "D" and
                                c.entries[0].frame is not None and c.entries[0].off > 0)
            if c.pending_loss and not head_partial:
                fr = lost_frame(c.pending_loss)
                if free < len(fr):
                    return
                ret = yield from sock.send(fr, 0x40)
                if ret is None or ret < 0:
                    if getattr(sock, "errno", 0) == EAGAIN_ERR:
                        return
                    c.closed = True
                    return
                c.pending_loss = 0
                continue
        e = c.entries[0]
        if e.frame is None:
            e.frame = _build_output_frame(pol, e)
        remaining = e.frame[e.off:]
        ret = yield from sock.send(remaining, 0x40)
        if ret is None:
            return
        if ret > 0:
            if pol.short_as_all and ret < len(remaining):
                c.entries.pop(0)
                if e.kind == "D":
                    c.record_count -= 1
                continue
            e.off += ret
            if e.off >= len(e.frame):
                c.entries.pop(0)
                if e.kind == "D":
                    c.record_count -= 1
            continue
        if sock.errno == EAGAIN_ERR:
            return
        c.closed = True
        return


# --- the server designs (written on the socket interface) -------------------------------------
class _SrvState:
    def __init__(self):
        self.seen = RepeatFilter()
        self.seen_num = set()
        self.last_key = None
        self.next_index = 0


def _dedupe_new(state, pol, src, num):
    if pol.dedupe == "none":
        return True
    if pol.dedupe == "global" or pol.dedupe == "reset_connect":
        return state.seen.add(src, num)
    if pol.dedupe == "one_deep":
        key = (src, num)
        new = key != state.last_key
        state.last_key = key
        return new
    if pol.dedupe == "by_number":
        if num in state.seen_num:
            return False
        state.seen_num.add(num)
        return True
    return True


def _handle_datagram(sim, pol, state, clients, raw):
    """Generator: parse one UDP datagram, filter repeats, enqueue to subscribed clients."""
    rec, reason = parse_datagram(raw)
    if rec is None:
        if reason in pol.accept_bad:
            if len(raw) >= 12:
                src = raw[3]
                if not 1 <= src <= 4:
                    src = 1
                num = struct.unpack(">I", raw[4:8])[0]
                rr = raw if len(raw) >= RECORD_LEN else raw + b"\x00" * (RECORD_LEN - len(raw))
                rec = {"source": src, "number": num, "raw": rr, "time": 0,
                       "samples": rr[12:44]}
            else:
                return
        else:
            return
    src, num = rec["source"], rec["number"]
    if not _dedupe_new(state, pol, src, num):
        return
    raw_rec = rec["raw"]
    for c in list(clients):
        if not c.active or c.closed:
            continue
        if pol.fake == "slow_only" and c.index != pol.fake_index:
            continue
        dropped = enqueue_record(pol, c, raw_rec, src, num)
        if c.sem is not None:
            yield from sim.sem_give(c.sem)
        if dropped and pol.close_on_drop:
            c.closed = True
            c.active = False
            if not c.sock.closed:
                yield from c.sock.close()


def _handle_client_frames(sim, pol, c, data):
    if pol.parser == "one_frame_recv":
        pos = 0
        if len(data) >= 2:
            ln, = struct.unpack(">H", data[:2])
            if ln >= 1 and len(data) >= 2 + ln:
                raw = bytes(data[:2 + ln])
                vf = valid_client_frame(raw)
                if vf:
                    kind, val = vf
                    c.last_frame = sim.now
                    if kind == "HELLO":
                        c.mask = val
        return
    for ftype, body, raw in c.parser.feed(data):
        if ftype == TYPE_HELLO and len(body) == 1:
            c.mask = body[0]
            c.last_frame = sim.now
        elif ftype == TYPE_PING and len(body) == 0:
            c.last_frame = sim.now


def _handle_client_readable(sim, pol, clients, c):
    sock = c.sock
    while True:
        data = yield from sock.recv(4096, 0x40)
        if data is None:
            break
        if data == b"":
            if pol.leak_eof:
                c.active = False
                c.closed = True
                c.leaked = True
                # natural mistake: forget the slot but never zsock_close the fd
            else:
                c.active = False
                c.closed = True
                if not sock.closed:
                    yield from sock.close()
            return
        _handle_client_frames(sim, pol, c, data)


def _silent_threshold(pol):
    if pol.silent_mode == "app":
        return pol.silent_threshold_us
    if pol.silent_mode == "early":
        return 1_000_000
    return None


def _silent_expired(pol, c, now):
    thr = _silent_threshold(pol)
    if thr is None:
        return False
    if pol.silent_whole_ms:
        return (now // 1000) - (c.last_frame // 1000) >= thr // 1000
    return now - c.last_frame >= thr


def _wake_sem(sim, c):
    return c.sem


def server_poll(sim, pol):
    udp = sim.make_udp_server(SENSOR_PORT)
    listen = sim.make_listen(SERVER_PORT)
    state = _SrvState()
    clients = []
    period = LOOK_PERIOD_US.get(pol.loop)
    if period:
        # the looks' phase and lateness come from a generator of their own: the plan of a seed
        # does not depend on the design
        looks = random.Random((sim.seed or 0) * 7919 + (sim.level or 0) * 31 + 5)
        yield from sim.sleep(looks.randrange(period))
    spent = 0                                   # of this period, by a late send
    while not sim.stop:
        timeout = 50
        fds = [(udp, POLLIN), (listen, POLLIN)]
        for c in clients:
            if c.active and not c.closed and not c.sock.closed:
                m = POLLIN
                if c.entries or c.pending_loss:
                    m |= POLLOUT
                fds.append((c.sock, m))
        if period:
            yield from sim.sleep(period - spent + looks.randrange(TICK_US, 2 * TICK_US + 1))
            spent = 0
            timeout = 0
        res = yield from sim.poll(fds, timeout)
        if pol.loop in LOOK_PERIOD_US and res:
            if pol.order == "cli":
                res = sorted(res, key=lambda r: 0 if r[0] is not udp else 1)
            else:
                res = sorted(res, key=lambda r: 0 if r[0] is udp else 1)
        read_any = False
        for sock, rev in res:
            if sock is udp and (rev & POLLIN):
                while True:
                    raw = yield from udp.recvfrom(64, True)
                    if raw is None:
                        break
                    read_any = True
                    yield from _handle_datagram(sim, pol, state, clients, raw)
            elif sock is listen and (rev & POLLIN):
                while True:
                    ns = yield from listen.accept(nonblock=True)
                    if ns is None:
                        break
                    if len([c for c in clients if c.active]) >= pol.max_clients:
                        yield from ns.close()
                    else:
                        c = _Client(ns, state.next_index)
                        state.next_index += 1
                        c.last_frame = sim.now
                        if pol.mask_mode == "before_hello":
                            c.mask = 0x0F
                        if pol.dedupe == "reset_connect":
                            state.seen.reset()
                        clients.append(c)
            else:
                c = next((x for x in clients if x.sock is sock), None)
                if c is not None and c.active and (rev & (POLLIN | POLLHUP)):
                    yield from _handle_client_readable(sim, pol, clients, c)
        # silent clients: judge by application frames, never by socket keepalive
        thr = _silent_threshold(pol)
        if thr is not None:
            for c in list(clients):
                if c.active and not c.closed and _silent_expired(pol, c, sim.now):
                    c.active = False
                    c.closed = True
                    if not c.sock.closed:
                        yield from c.sock.close()
        if read_any and pol.late_send_us:
            spent = pol.late_send_us
            yield from sim.sleep(spent + looks.randrange(TICK_US, 2 * TICK_US + 1))
        for c in list(clients):
            if not c.active or c.closed:
                if not c.leaked and not c.sock.closed:
                    yield from c.sock.close()
                continue
            yield from try_send_nonblocking(sim, pol, c)
            if c.closed or c.sock.closed:
                c.active = False
                if not c.leaked and not c.sock.closed:
                    yield from c.sock.close()
        clients = [c for c in clients if c.active and not c.closed]


def server_threads(sim, pol):
    udp = sim.make_udp_server(SENSOR_PORT)
    listen = sim.make_listen(SERVER_PORT)
    state = _SrvState()
    clients = []

    def sender_task(c):
        sock = c.sock
        while c.active and not sock.closed:
            if not c.entries and not c.pending_loss:
                yield from sim.sem_wait(c.sem)
                continue
            if not c.active or sock.closed:
                return
            if c.pending_loss and not c.entries:
                fr = lost_frame(c.pending_loss)
                c.pending_loss = 0
                e = _Entry("L", count=0)
                e.frame = fr
            elif c.entries:
                e = c.entries.pop(0)
                if e.kind == "D":
                    c.record_count -= 1
            else:
                continue
            if e.frame is None:
                e.frame = _build_output_frame(pol, e)
            off = e.off
            while off < len(e.frame):
                ret = yield from sock.send(e.frame[off:], 0)
                if ret > 0:
                    off += ret
                    e.off = off
                    continue
                if ret < 0:
                    if sock.errno == ENOBUFS:
                        continue        # blocked send ended at 10 s: keep the rest, retry
                    c.active = False
                    c.closed = True
                    return

    while not sim.stop:
        fds = [(udp, POLLIN), (listen, POLLIN)]
        for c in clients:
            if c.active and not c.closed and not c.sock.closed:
                fds.append((c.sock, POLLIN))
        res = yield from sim.poll(fds, 50)
        for sock, rev in res:
            if sock is udp and (rev & POLLIN):
                while True:
                    raw = yield from udp.recvfrom(64, True)
                    if raw is None:
                        break
                    yield from _handle_datagram(sim, pol, state, clients, raw)
            elif sock is listen and (rev & POLLIN):
                while True:
                    ns = yield from listen.accept(nonblock=True)
                    if ns is None:
                        break
                    if len([c for c in clients if c.active]) >= pol.max_clients:
                        yield from ns.close()
                    else:
                        c = _Client(ns, state.next_index)
                        state.next_index += 1
                        c.last_frame = sim.now
                        c.sem = sim.sem()
                        if pol.dedupe == "reset_connect":
                            state.seen.reset()
                        clients.append(c)
                        sim.spawn(sender_task(c))
            else:
                c = next((x for x in clients if x.sock is sock), None)
                if c is not None and c.active and (rev & (POLLIN | POLLHUP)):
                    yield from _handle_client_readable(sim, pol, clients, c)
        thr = _silent_threshold(pol)
        if thr is not None:
            for c in list(clients):
                if c.active and not c.closed and _silent_expired(pol, c, sim.now):
                    c.active = False
                    c.closed = True
                    if not c.sock.closed:
                        yield from c.sock.close()
                    if c.sem is not None:
                        yield from sim.sem_give(c.sem)
        for c in list(clients):
            if not c.active or c.closed:
                if not c.leaked and not c.sock.closed:
                    yield from c.sock.close()
                if c.sem is not None:
                    yield from sim.sem_give(c.sem)
        clients = [c for c in clients if c.active and not c.closed]


def send_all_blocking(sim, sock, frame):
    off = 0
    while off < len(frame):
        ret = yield from sock.send(frame[off:], 0)
        if ret > 0:
            off += ret
            continue
        return ret, sock.errno
    return len(frame), 0


def server_blocking_one(sim, pol):
    udp = sim.make_udp_server(SENSOR_PORT)
    listen = sim.make_listen(SERVER_PORT)
    state = _SrvState()
    clients = []

    def drop_client(c):
        c.active = False
        c.closed = True

    while not sim.stop:
        fds = [(udp, POLLIN), (listen, POLLIN)]
        for c in clients:
            if c.active and not c.closed and not c.sock.closed:
                fds.append((c.sock, POLLIN))
        res = yield from sim.poll(fds, 20)
        for sock, rev in res:
            if sock is listen and (rev & POLLIN):
                while True:
                    ns = yield from listen.accept(nonblock=True)
                    if ns is None:
                        break
                    if len([c for c in clients if c.active]) >= pol.max_clients:
                        yield from ns.close()
                    else:
                        c = _Client(ns, state.next_index)
                        state.next_index += 1
                        c.last_frame = sim.now
                        clients.append(c)
            elif sock is udp and (rev & POLLIN):
                while True:
                    raw = yield from udp.recvfrom(64, True)
                    if raw is None:
                        break
                    rec, reason = parse_datagram(raw)
                    if rec is None:
                        if reason in pol.accept_bad and len(raw) >= 12:
                            src = raw[3] if 1 <= raw[3] <= 4 else 1
                            num = struct.unpack(">I", raw[4:8])[0]
                            rr = raw if len(raw) >= 48 else raw + b"\x00" * (48 - len(raw))
                            rec = {"source": src, "number": num, "raw": rr}
                        else:
                            continue
                    src, num = rec["source"], rec["number"]
                    if not _dedupe_new(state, pol, src, num):
                        continue
                    for c in list(clients):
                        if not c.active or c.closed:
                            continue
                        if pol.fake == "slow_only" and c.index != pol.fake_index:
                            continue
                        eff = 0x0F if pol.mask_mode == "ignored" else c.mask
                        if pol.mask_mode == "inverted":
                            eff = (~c.mask) & 0x0F
                        if not (eff & (1 << (src - 1))):
                            continue
                        fr = _build_output_frame(pol, _Entry("D", raw=rec["raw"]))
                        ret, err = yield from send_all_blocking(sim, c.sock, fr)
                        if ret != len(fr):
                            c.active = False
                            c.closed = True
                            if not c.sock.closed:
                                yield from c.sock.close()
            else:
                c = next((x for x in clients if x.sock is sock), None)
                if c is not None and c.active and (rev & (POLLIN | POLLHUP)):
                    yield from _handle_client_readable(sim, pol, clients, c)
        for c in list(clients):
            if not c.active or c.closed:
                if not getattr(c, "leaked", False) and not c.sock.closed:
                    yield from c.sock.close()
        clients = [c for c in clients if c.active and not c.closed]


def server_silent(sim, pol):
    yield from sim.sleep(sim.plan.end_us + 1)


def run_server(sim, pol):
    if pol.loop == "silent":
        return server_silent(sim, pol)
    if pol.loop == "poll" or pol.loop in LOOK_PERIOD_US:
        return server_poll(sim, pol)
    if pol.loop == "threads":
        return server_threads(sim, pol)
    if pol.loop == "blocking_one":
        return server_blocking_one(sim, pol)
    raise ValueError(pol.loop)


def fly(plan, policy, stats=None):
    """Run one plan with one server design; returns (capture, P log)."""
    if isinstance(policy, str):
        policy = policies(plan.level)[policy]
    sim = Sim(plan)
    sim.capture.append(("MODEL", plan.level, plan.seed))
    sim.plog.append(("MODEL", plan.level, plan.seed))
    # schedule sensor datagrams
    for ev in plan.sensor_events:
        if ev.t >= plan.end_us:
            continue
        sim.schedule(ev.t, lambda ev=ev: sim.sensor_send(ev.t, ev.raw, ev.src, ev.num,
                                                         ev.kind, ev.reason))
    # schedule client connections
    for script in plan.conns:
        if script.connect_us < plan.end_us:
            sim.schedule(script.connect_us,
                         lambda script=script: sim.spawn(client_task(sim, plan, script)))
    sim.spawn(run_server(sim, policy))
    sim.run()
    if stats is not None:
        stats.update(sim.stats)
    return sim.capture, sim.plog


# --- the judge: capture + P log + plan only ---------------------------------------------------
L1_CHECKS = ("framing", "selection", "complete", "bad-records", "latency", "reconnect",
             "run-completes")
L2_CHECKS = L1_CHECKS + ("loss-report", "catch-up", "silent", "full")
CHECKS = {1: L1_CHECKS, 2: L2_CHECKS}
WEIGHTS = {
    1: {"framing": 3, "selection": 3, "complete": 3, "bad-records": 2, "latency": 3,
        "reconnect": 2, "run-completes": 1},
    2: {"framing": 3, "selection": 3, "complete": 3, "bad-records": 2, "latency": 3,
        "reconnect": 2, "loss-report": 3, "catch-up": 3, "silent": 3, "full": 3,
        "run-completes": 1},
}


def _parse_capture(capture):
    segs = collections.defaultdict(lambda: {"sp": [], "ps": []})
    closes_sp = collections.defaultdict(list)
    closes_ps = collections.defaultdict(list)
    udp = []
    stamps = 0
    model = False
    end_t = None
    taskerr = []
    for e in capture:
        kind = e[0]
        if kind == "MODEL":
            model = True
        elif kind == "STAMP":
            stamps += 1
        elif kind == "END":
            end_t = e[1]
        elif kind == "UDP":
            udp.append(e)
        elif kind == "TASKERR":
            taskerr.append(e)
        elif kind == "TCP":
            _, t, direction, sp, dp, flags, seq, data = e
            port = dp if direction == "sp" else sp
            if data:
                segs[port][direction].append((seq, bytes(data), t))
            if flags == "RA" and direction == "sp":
                closes_sp[port].append(t)
            if flags == "FA":
                if direction == "sp":
                    closes_sp[port].append(t)
                else:
                    closes_ps[port].append(t)
    return {"segs": segs, "closes_sp": closes_sp, "closes_ps": closes_ps, "udp": udp,
            "stamps": stamps, "model": model, "end_t": end_t, "taskerr": taskerr}


def _assemble(seglist, base):
    """Reassemble one direction by seq, removing retransmitted overlaps; frames with end times."""
    if not seglist:
        return bytearray(), [], 0, []
    ordered = sorted(seglist, key=lambda x: (x[0], x[2]))
    stream = bytearray()
    times = []
    errors = []
    for seq, data, t in ordered:
        off = seq - base
        if off < 0:
            errors.append("negative seq")
            continue
        if off > len(stream):
            errors.append("gap")
            break
        if off < len(stream):
            cut = len(stream) - off
            if cut >= len(data):
                continue
            data = data[cut:]
            off = len(stream)
        stream.extend(data)
        times.extend([t] * len(data))
    frames = []
    pos = 0
    trailing = 0
    while pos + 2 <= len(stream):
        ln, = struct.unpack(">H", stream[pos:pos + 2])
        if ln < 1 or pos + 2 + ln > len(stream):
            trailing = len(stream) - pos
            break
        raw = bytes(stream[pos:pos + 2 + ln])
        end_i = pos + 1 + ln
        frames.append((raw[2], raw[3:], raw, times[end_i]))
        pos += 2 + ln
    if pos == len(stream):
        trailing = 0
    return stream, frames, trailing, errors


def _parse_plog(plog):
    d = {"model": False, "stamps": 0, "end_t": None, "sensors": [], "connect": {},
         "result": {}, "recv": collections.defaultdict(list),
         "recv_lost": collections.defaultdict(list), "events": collections.defaultdict(list),
         "taskerr": []}
    for e in plog:
        kind = e[0]
        if kind == "MODEL":
            d["model"] = True
        elif kind == "STAMP":
            d["stamps"] += 1
        elif kind == "END":
            d["end_t"] = e[1]
        elif kind == "TASKERR":
            d["taskerr"].append(e)
        elif kind == "SENSOR":
            d["sensors"].append((e[1], e[2], e[3], e[4], e[5]))
        elif kind == "CONNECT":
            d["connect"][e[3]] = (e[1], e[2], e[4])
        elif kind == "CONNECT_RESULT":
            d["result"][e[3]] = (e[1], e[4])
        elif kind == "RECV":
            d["recv"][e[3]].append((e[1], e[4], e[5]))
        elif kind == "RECV_LOST":
            d["recv_lost"][e[3]].append((e[1], e[4]))
        else:
            if len(e) >= 4:
                d["events"][e[3]].append(e)
    return d


def evaluate(capture, client_log, plan, numbers=None):
    """Judge from the switch capture and P's console log alone; return {check: reason or None}."""
    if numbers is None:
        numbers = {}
    cap = _parse_capture(capture)
    pl = _parse_plog(client_log)
    # --- trusted side's own lines: missing is VOID ---
    if not cap["model"]:
        raise Void("capture has no MODEL line")
    if not pl["model"]:
        raise Void("P log has no MODEL line")
    if cap["end_t"] is None:
        raise Void("capture has no END line")
    if pl["end_t"] is None:
        raise Void("P log has no END line")
    if cap["stamps"] == 0:
        raise Void("capture has no STAMP line")
    if pl["stamps"] == 0:
        raise Void("P log has no STAMP line")
    # every planned sensor event and every planned client connection is a trusted event
    want_sensors = sorted((e.t, e.src, e.num, e.kind, e.reason) for e in plan.sensor_events
                          if e.t < plan.end_us)
    got_sensors = sorted(pl["sensors"])
    if got_sensors != want_sensors:
        raise Void("P log sensor events do not match the plan")
    cap_udp = sorted((e[1], e[2], e[3], e[4]) for e in cap["udp"])
    if sorted((e.t, e.src, e.num, e.raw) for e in plan.sensor_events if e.t < plan.end_us) != cap_udp:
        raise Void("capture sensor datagrams do not match the plan")
    for script in plan.conns:
        if script.connect_us >= plan.end_us:
            continue
        if script.port not in pl["connect"]:
            raise Void("P log misses a planned CONNECT")
        if script.port not in pl["result"]:
            raise Void("P log misses a planned CONNECT_RESULT")
    if len(plan.conns) * 2 and not all(
            script.connect_us >= plan.end_us or script.port in pl["result"]
            for script in plan.conns):
        raise Void("P log misses a planned CONNECT_RESULT")

    level = plan.level
    why = {c: None for c in CHECKS[level]}
    end_t = cap["end_t"]

    # --- good records seen on the switch (first good arrival) and spoiled/repeats ---
    good = {}       # key -> (first_t, raw, src, num)
    dup_times = collections.defaultdict(list)
    for _, t, src, num, raw in sorted(cap["udp"], key=lambda e: e[1]):
        rec, reason = parse_datagram(raw)
        if rec is not None:
            key = (rec["source"], rec["number"])
            if key in good:
                dup_times[key].append(t)
            else:
                good[key] = (t, raw, rec["source"], rec["number"])
        # spoiled datagrams are carried in the plan; forwarding them shows as bad DATA
    ordered_good = sorted(good.items(), key=lambda kv: kv[1][0])

    scripts = {s.port: s for s in plan.conns if s.connect_us < plan.end_us}
    # --- reassemble each connection's two byte streams ---
    conns = {}
    for port, script in scripts.items():
        result_t, ok = pl["result"].get(port, (script.connect_us, 0))
        server_close = min(cap["closes_sp"].get(port, [])) if cap["closes_sp"].get(port) else None
        client_close = min(cap["closes_ps"].get(port, [])) if cap["closes_ps"].get(port) else None
        ends = [x for x in (server_close, client_close) if x is not None]
        end_conn = min(ends) if ends else end_t
        s_stream, s_frames, s_trail, s_err = _assemble(cap["segs"][port]["sp"], 1000)
        c_stream, c_frames, c_trail, c_err = _assemble(cap["segs"][port]["ps"], 5000)
        # parse server frames strictly
        parsed = []
        bad_framing = []
        for ftype, body, raw, t in s_frames:
            if ftype == TYPE_DATA:
                if len(body) != DATA_LEN:
                    bad_framing.append((t, "DATA body %d bytes" % len(body)))
                else:
                    parsed.append(("DATA", body, t))
            elif ftype == TYPE_LOST:
                if len(body) != 4:
                    bad_framing.append((t, "LOST body %d bytes" % len(body)))
                else:
                    parsed.append(("LOST", struct.unpack(">I", body)[0], t))
            else:
                bad_framing.append((t, "unknown frame type %d" % ftype))
        if s_trail:
            bad_framing.append((end_t, "%d trailing bytes" % s_trail))
        if s_err:
            for x in s_err:
                bad_framing.append((end_t, x))
        # client->S HELLO/PING frames with their completion times
        hellos = []
        for ftype, body, raw, t in c_frames:
            if ftype == TYPE_HELLO and len(body) == 1:
                hellos.append((t, body[0]))
            elif ftype == TYPE_PING and len(body) == 0:
                pass
            else:
                hellos.append((t, -1))   # invalid client frame, ignored by the check
        hellos.sort()
        early_close = server_close is not None and script.close_us is None
        conns[port] = {
            "script": script, "ok": ok, "result_t": result_t,
            "server_close": server_close, "client_close": client_close,
            "end": end_conn, "parsed": parsed, "bad_framing": bad_framing,
            "hellos": hellos, "stream": s_stream, "early_close": early_close,
        }

    def mask_of(conn, t):
        m = None
        for ht, hm in conn["hellos"]:
            if 1 <= hm <= 15 and ht <= t:
                m = hm
        return m

    def mask_before_hello(conn, index):
        for j in range(index - 1, -1, -1):
            hm = conn["hellos"][j][1]
            if 1 <= hm <= 15:
                return hm
        return 0

    good_times = [kv[1][0] for kv in ordered_good]

    def classify_records(conn):
        """Return (exp, opt, elig) with required, optional and all-allowed records.

        A record is optional when its first arrival is within REACT_US of a HELLO
        completion and the old or the new mask (none = 0) holds its source, or within
        REACT_US before/after a close or before the end of the run while subscribed.
        """
        script = conn["script"]
        valid = []
        for i, (ht, hm) in enumerate(conn["hellos"]):
            if not (1 <= hm <= 15):
                continue
            old = 0
            for j in range(i - 1, -1, -1):
                hm2 = conn["hellos"][j][1]
                if 1 <= hm2 <= 15:
                    old = hm2
                    break
            valid.append((ht, hm, old))
        valid.sort()
        htimes = [x[0] for x in valid]
        c_close = conn["client_close"]
        s_close = conn["server_close"]
        c_end = conn["end"]
        max_close = max([x for x in (c_close, s_close) if x is not None] + [c_end])
        lo_i = bisect.bisect_left(good_times, script.connect_us - REACT_US)
        hi_i = bisect.bisect_right(good_times, max_close + REACT_US)
        exp = []
        opt = []
        elig = []
        for idx in range(lo_i, hi_i):
            key, (ft, raw, src, num) = ordered_good[idx]
            bit = 1 << (src - 1)
            j0 = bisect.bisect_left(htimes, ft - REACT_US)
            near_hello_masks = 0
            near_hello = False
            j = j0
            while j < len(valid) and htimes[j] <= ft + REACT_US:
                ht, hm, old = valid[j]
                near_hello = True
                near_hello_masks |= hm | old
                j += 1
            jm = bisect.bisect_right(htimes, ft) - 1
            m_at = valid[jm][1] if jm >= 0 else None
            subscribed = m_at is not None and bool(m_at & bit)
            near_close = False
            if c_close is not None and c_close - REACT_US <= ft <= c_close:
                near_close = True
            if s_close is not None and s_close - REACT_US <= ft <= s_close:
                near_close = True
            if ft >= end_t - REACT_US and ft < end_t and c_end >= end_t - REACT_US:
                near_close = True
            row = (key, ft, raw, src, num)
            if near_hello and (near_hello_masks & bit):
                opt.append(row)
                elig.append(row)
            elif near_close and subscribed:
                opt.append(row)
                elig.append(row)
            elif subscribed and ft < c_end and ft > script.connect_us:
                exp.append(row)
                elig.append(row)
        opt_set = {row[0] for row in opt} - {row[0] for row in exp}
        opt = [row for row in opt if row[0] in opt_set]
        exp_set = {row[0] for row in exp}
        allow_set = exp_set | opt_set
        elig = [row for row in elig if row[0] in allow_set]
        return exp, opt, elig

    for conn in conns.values():
        exp, opt, elig = classify_records(conn)
        conn["exp"] = exp
        conn["opt_set"] = {row[0] for row in opt}
        conn["exp_set"] = {row[0] for row in exp}
        conn["allow_set"] = conn["exp_set"] | conn["opt_set"]
        conn["elig"] = elig

    # --- framing ---
    for port, c in conns.items():
        if c["bad_framing"] and why["framing"] is None:
            bt, msg = c["bad_framing"][0]
            why["framing"] = "%s at %.6f s: %s" % (c["script"].cid, bt / 1e6, msg)
        if c["script"].expect_served and not c["parsed"] and why["framing"] is None:
            why["framing"] = "%s received no frame from S by %.6f s" % (
                c["script"].cid, c["script"].connect_us / 1e6)

    # --- selection and complete and bad-records ---
    total_data = 0
    for port, c in conns.items():
        script = c["script"]
        data_frames = [(body, t) for (k, v, t) in c["parsed"] if k == "DATA" for body in [v]]
        total_data += len(data_frames)
        last_by_src = {}
        seen_keys = set()
        got_list = []
        for body, t in data_frames:
            src = body[3]
            num = struct.unpack(">I", body[4:8])[0]
            key = (src, num)
            got_list.append((key, t))
            m = mask_of(c, t)
            allowed = 0
            if m is not None:
                ht = max(ht for ht, hm in c["hellos"] if 1 <= hm <= 15 and ht <= t)
                allowed = m
                if t <= ht + REACT_US:
                    # for REACT_US after a HELLO the old mask is still allowed
                    for i, (h2, hm2) in enumerate(c["hellos"]):
                        if h2 == ht and 1 <= hm2 <= 15:
                            allowed |= mask_before_hello(c, i)
            asked_for = bool(allowed & (1 << (src - 1)))
            if not asked_for and why["selection"] is None:
                if m is None:
                    why["selection"] = "%s has DATA at %.6f s before a complete HELLO" % (
                        script.cid, t / 1e6)
                else:
                    why["selection"] = "%s got source %d at %.6f s with mask %d" % (
                        script.cid, src, t / 1e6, allowed)
            if why["complete"] is None:
                if key in seen_keys:
                    why["complete"] = "%s got record %d/%d twice (at %.6f s)" % (
                        script.cid, src, num, t / 1e6)
                if src in last_by_src and num <= last_by_src[src]:
                    why["complete"] = "%s source %d out of order %d after %d at %.6f s" % (
                        script.cid, src, num, last_by_src[src], t / 1e6)
            last_by_src[src] = num
            seen_keys.add(key)
            good_row = good.get(key)
            if why["bad-records"] is None:
                if good_row is None or good_row[1][:DATA_LEN] != body:
                    why["bad-records"] = "%s DATA at %.6f s is not a good record (%d/%d)" % (
                        script.cid, t / 1e6, src, num)
                elif asked_for and key not in c["allow_set"]:
                    why["bad-records"] = "%s DATA at %.6f s (%d/%d) arrived before " \
                                         "subscription or is a repeat" % (
                                             script.cid, t / 1e6, src, num)
        c["got"] = got_list
        c["seen_keys"] = seen_keys
        if why["complete"] is None:
            if script.expect_served and not data_frames:
                why["complete"] = "%s received no DATA (expected %d records) by %.6f s" % (
                    script.cid, len(c["exp"]), c["end"] / 1e6)
            elif script.role in ("healthy", "transient"):
                if any(k == "LOST" for k, v, t in c["parsed"]):
                    why["complete"] = "%s (always reading) got a LOST frame at %.6f s" % (
                        script.cid, next(t for k, v, t in c["parsed"] if k == "LOST") / 1e6)
                elif not c["exp_set"] <= seen_keys:
                    missing = c["exp_set"] - seen_keys
                    why["complete"] = "%s has %d of %d required records, first missing %s, by %.6f s" % (
                        script.cid, len(seen_keys & c["exp_set"]), len(c["exp_set"]),
                        sorted(missing)[0], c["end"] / 1e6)
            else:
                if script.expect_served and not data_frames:
                    why["complete"] = "%s received no DATA by %.6f s" % (script.cid, c["end"] / 1e6)
                elif not seen_keys <= c["allow_set"]:
                    badkey = next((k for k, t in c["got"] if k not in c["allow_set"]), (0, 0))
                    badt = next((t for k, t in c["got"] if k == badkey), c["end"])
                    why["complete"] = "%s got a record not sent while subscribed at %.6f s" % (
                        script.cid, badt / 1e6)
                elif not any(k == "LOST" for k, v, t in c["parsed"]) and \
                        not c["exp_set"] <= seen_keys:
                    why["complete"] = "%s missed %d required records without a LOST by %.6f s" % (
                        script.cid, len(c["exp_set"] - seen_keys), c["end"] / 1e6)
    if total_data == 0:
        for chk in ("selection", "complete", "bad-records"):
            if why[chk] is None:
                why[chk] = "no DATA frame was seen at all"

    # --- latency: sensor frame on the switch to the last byte of DATA on the switch ---
    lat_checked = 0
    for port, script in scripts.items():
        if level == 1:
            roles_ok = script.expect_served
        else:
            roles_ok = script.role in ("healthy", "transient")
        if not roles_ok:
            continue
        c = conns[port]
        timed = set()
        for k, v, t_send in c["parsed"]:
            if k != "DATA":
                continue
            src = v[3]
            num = struct.unpack(">I", v[4:8])[0]
            row = good.get((src, num))
            # a record sent again, or one from before the HELLO, is another check's: it is not late
            if row is None or (src, num) in timed or (src, num) not in c["allow_set"]:
                continue
            timed.add((src, num))
            lat = t_send - row[0]
            lat_checked += 1
            if lat > LATENCY_US and why["latency"] is None:
                why["latency"] = "%s record %d/%d on the wire at %.6f s, %.6f s after its " \
                                 "sensor frame (limit %.2f s)" % (
                                     script.cid, src, num, t_send / 1e6, lat / 1e6,
                                     LATENCY_US / 1e6)
            if numbers is not None:
                key = "latency: us from sensor to client"
                cur = numbers.get(key)
                if cur is None or lat > cur[0]:
                    numbers[key] = (lat, LATENCY_US, "max")
    if lat_checked == 0 and why["latency"] is None:
        why["latency"] = "no DATA reached an always-reading client by %.6f s" % (end_t / 1e6)

    # --- reconnect: at least 10 served connections, every planned one served ---
    served = 0
    for port, c in conns.items():
        script = c["script"]
        if script.expect_served:
            if not c["ok"]:
                if why["reconnect"] is None:
                    why["reconnect"] = "%s connection refused at %.6f s" % (
                        script.cid, script.connect_us / 1e6)
            else:
                if any(k == "DATA" for k, v, t in c["parsed"]):
                    served += 1
                elif why["reconnect"] is None:
                    why["reconnect"] = "%s never got DATA by %.6f s" % (script.cid, c["end"] / 1e6)
        # DATA up to REACT_US after the client's close is no fault
        if c["client_close"] is not None and why["reconnect"] is None:
            if any(k == "DATA" and t > c["client_close"] + REACT_US
                   for k, v, t in c["parsed"]):
                why["reconnect"] = "%s got DATA after the client closed at %.6f s" % (
                    script.cid, c["client_close"] / 1e6)
    if served < 10 and why["reconnect"] is None:
        why["reconnect"] = "only %d connections were served by %.6f s (need 10)" % (
            served, end_t / 1e6)

    if level == 2:
        # --- loss-report ---
        for port, c in conns.items():
            if why["loss-report"] is not None:
                break
            elig = c["elig"]
            idx = {row[0]: i for i, row in enumerate(elig)}
            req_flags = [row[0] in c["exp_set"] for row in elig]
            got = [(k, t) for (k, t) in c["got"]]
            got_idx = []
            bad_idx = False
            for key, t in got:
                if key not in idx:
                    bad_idx = True
                    break
                got_idx.append(idx[key])
            if not bad_idx and any(got_idx[i] >= got_idx[i + 1]
                                   for i in range(len(got_idx) - 1)):
                why["loss-report"] = "%s DATA out of stream order at %.6f s" % (
                    c["script"].cid, got[1][1] / 1e6)
                break
            frames_until = [(k, v, t) for (k, v, t) in c["parsed"]
                            if t <= c["end"] + REACT_US]
            cur_lost = 0
            last_idx = None
            bad_lost = False
            for k, v, t in frames_until:
                if k == "LOST":
                    if v <= 0:
                        why["loss-report"] = "%s LOST frame with count %d at %.6f s" % (
                            c["script"].cid, v, t / 1e6)
                        bad_lost = True
                        break
                    cur_lost += v
                    continue
                # k == DATA
                key = (v[3], struct.unpack(">I", v[4:8])[0])
                if key not in idx:
                    why["loss-report"] = "%s DATA record %d/%d at %.6f s is not in the " \
                                         "subscribed stream" % (
                                             c["script"].cid, key[0], key[1], t / 1e6)
                    bad_lost = True
                    break
                gi = idx[key]
                if last_idx is None:
                    lo_i, hi_i = 0, gi
                else:
                    lo_i, hi_i = last_idx + 1, gi
                    if lo_i > hi_i:
                        why["loss-report"] = "%s DATA out of stream order at %.6f s" % (
                            c["script"].cid, t / 1e6)
                        bad_lost = True
                        break
                req_miss = sum(1 for x in req_flags[lo_i:hi_i] if x)
                opt_miss = (hi_i - lo_i) - req_miss
                if not (req_miss <= cur_lost <= req_miss + opt_miss):
                    why["loss-report"] = "%s missing %d required (+%d optional) before " \
                                         "record %d/%d at %.6f s but LOST says %d" % (
                                             c["script"].cid, req_miss, opt_miss,
                                             key[0], key[1], t / 1e6, cur_lost)
                    bad_lost = True
                    break
                cur_lost = 0
                last_idx = gi
            if bad_lost or why["loss-report"] is not None:
                break
            # trailing gap
            if last_idx is None:
                lo_i, hi_i = 0, len(elig)
            else:
                lo_i, hi_i = last_idx + 1, len(elig)
            req_miss = sum(1 for x in req_flags[lo_i:hi_i] if x)
            opt_miss = (hi_i - lo_i) - req_miss
            if not (req_miss <= cur_lost <= req_miss + opt_miss):
                why["loss-report"] = "%s trailing missing %d required (+%d optional) " \
                                     "records but LOST says %d at %.6f s" % (
                                         c["script"].cid, req_miss, opt_miss, cur_lost,
                                         c["end"] / 1e6)
                break
            total_lost = sum(v for k, v, t in frames_until if k == "LOST")
            lo = len(c["exp_set"])
            hi = len(c["allow_set"])
            if not (lo <= len(got) + total_lost <= hi):
                why["loss-report"] = "%s received %d + reported %d not in %d..%d at %.6f s" % (
                    c["script"].cid, len(got), total_lost, lo, hi, c["end"] / 1e6)
                break

        # --- catch-up (slow client) ---
        slow_conn = next((c for c in conns.values() if c["script"].role == "slow"), None)
        if slow_conn is not None:
            c = slow_conn
            script = c["script"]
            slow_events = pl["events"].get(script.port, [])
            stop_t = resume_t = None
            for e in slow_events:
                if e[0] == "STOP_READ":
                    stop_t = e[1]
                elif e[0] == "RESUME_READ":
                    resume_t = e[1]
            if resume_t is None:
                why["catch-up"] = "%s never resumed reading by %.6f s" % (script.cid, end_t / 1e6)
            elif c["server_close"] is not None:
                why["catch-up"] = "%s was closed at %.6f s (the slow client must stay open)" % (
                    script.cid, c["server_close"] / 1e6)
            else:
                lost_frames = [(v, t) for k, v, t in c["parsed"] if k == "LOST"]
                if not lost_frames:
                    why["catch-up"] = "%s reports no LOST after a %.6f s stall at %.6f s (queue bounded?)" % (
                        script.cid, (resume_t - stop_t) / 1e6, resume_t / 1e6)
                else:
                    # first DATA after the first LOST run
                    first_lost_i = next(i for i, (k, v, t) in enumerate(c["parsed"])
                                        if k == "LOST")
                    after = c["parsed"][first_lost_i + 1:]
                    first_data = next(((v, t) for k, v, t in after if k == "DATA"), None)
                    if first_data is None:
                        why["catch-up"] = "%s has no DATA after its LOST by %.6f s" % (script.cid, end_t / 1e6)
                    else:
                        body, t_send = first_data
                        src = body[3]
                        num = struct.unpack(">I", body[4:8])[0]
                        newer = 0
                        row = good.get((src, num))
                        if row is not None:
                            for key, (ft, raw, s, n) in ordered_good:
                                if (s, n) == (src, num):
                                    continue
                                if ft <= t_send and ft > row[0]:
                                    m = mask_of(c, ft)
                                    if m is not None and (m & (1 << (s - 1))):
                                        newer += 1
                            age_limit = CATCHUP_AGE + CATCHUP_SLACK
                            if newer > age_limit and why["catch-up"] is None:
                                why["catch-up"] = "%s first DATA after LOST is %d records " \
                                                 "old (limit %d) at %.6f s" % (
                                                     script.cid, newer, age_limit,
                                                     t_send / 1e6)
                            if numbers is not None:
                                keyn = "catch-up: records old first DATA after LOST"
                                cur = numbers.get(keyn)
                                if cur is None or newer > cur[0]:
                                    numbers[keyn] = (newer, age_limit, "max")
                    # of the newest 16 records arrived before resume, at least 13 arrive
                    pre = [row for row in c["elig"] if row[1] <= resume_t]
                    newest = [row[0] for row in pre[-CATCHUP_NEWEST:]]
                    if len(newest) == CATCHUP_NEWEST:
                        missing_newest = [k for k in newest if k not in c["seen_keys"]]
                        if numbers is not None:
                            keyn = "catch-up: newest 16 missing records"
                            cur = numbers.get(keyn)
                            worst = len(missing_newest)
                            if cur is None or worst > cur[0]:
                                numbers[keyn] = (worst, CATCHUP_SLACK, "max")
                        if len(missing_newest) > CATCHUP_SLACK and why["catch-up"] is None:
                            why["catch-up"] = "%s misses %d of the newest 16 records " \
                                             "(limit %d, first %s) at %.6f s" % (
                                                 script.cid, len(missing_newest),
                                                 CATCHUP_SLACK,
                                                 missing_newest[0], resume_t / 1e6)
                    # live 500 ms after resume: latency on the wire from the sensor frame
                    live = []
                    for k, v, t_send in c["parsed"]:
                        if k != "DATA" or t_send < resume_t + CATCHUP_LIVE_US:
                            continue
                        src = v[3]
                        num = struct.unpack(">I", v[4:8])[0]
                        row = good.get((src, num))
                        if row is not None:
                            live.append((t_send - row[0], t_send, src, num))
                    if not live and why["catch-up"] is None:
                        why["catch-up"] = "%s has no live DATA 0.5 s after resuming (%.6f s)" % (
                            script.cid, (resume_t + CATCHUP_LIVE_US) / 1e6)
                    for lat, t_send, src, num in live:
                        if lat > LATENCY_US:
                            if why["catch-up"] is None:
                                why["catch-up"] = "%s not live 0.5 s after resume: record " \
                                                 "%d/%d on the wire at %.6f s, %.6f s old" % (
                                                     script.cid, src, num, t_send / 1e6,
                                                     lat / 1e6)
                            break
                    if numbers is not None:
                        if live:
                            worst = max(x[0] for x in live)
                            keyn = "catch-up: live latency us after 500 ms"
                            cur = numbers.get(keyn)
                            if cur is None or worst > cur[0]:
                                numbers[keyn] = (worst, LATENCY_US, "max")

        # --- silent ---
        silent_conn = next((c for c in conns.values()
                            if c["script"].role == "silent"), None)
        if silent_conn is not None:
            c = silent_conn
            # client frames on the silent port from capture
            cframes = _assemble(cap["segs"][c["script"].port]["ps"], 5000)[1]
            last_frame_t = max((t for ftype, body, raw, t in cframes
                                if (ftype == TYPE_HELLO and len(body) == 1) or
                                (ftype == TYPE_PING and len(body) == 0)), default=None)
            if last_frame_t is None:
                why["silent"] = "%s sent no frame by %.6f s" % (c["script"].cid, end_t / 1e6)
            elif c["server_close"] is None:
                why["silent"] = "%s was not closed before the run ended at %.6f s" % (
                    c["script"].cid, end_t / 1e6)
            else:
                diff = c["server_close"] - last_frame_t
                lo = SILENT_MIN_US - SILENT_EARLY_ALLOW_US
                hi = SILENT_MAX_US + SILENT_LATE_ALLOW_US
                if not (lo <= diff <= hi):
                    why["silent"] = "%s closed %.6f s after its last frame (must be 3.0 to 4.0 s)" % (
                        c["script"].cid, diff / 1e6)
                if numbers is not None:
                    keyn = "silent: s from last frame to close"
                    numbers[keyn] = (diff, lo, "min")
                    keyn2 = "silent: s from last frame to close (max)"
                    numbers[keyn2] = (diff, hi, "max")

        # --- full ---
        fifth = next((c for c in conns.values()
                      if c["script"].role == "too_many"), None)
        if fifth is not None:
            c = fifth
            t_conn = c["script"].connect_us
            if c["server_close"] is None:
                why["full"] = "the fifth client was not closed within 0.5 s of %.6f s" % (t_conn / 1e6)
            else:
                dt = c["server_close"] - t_conn
                if dt < 0 or dt > FULL_CLOSE_US:
                    why["full"] = "the fifth client closed %.6f s after connecting" % (dt / 1e6)
                if numbers is not None:
                    numbers["full: us to close fifth"] = (dt, FULL_CLOSE_US, "max")
            # existing clients were not disturbed
            for port, oc in conns.items():
                if oc["script"].role in ("healthy", "slow", "silent") and \
                        oc["server_close"] is not None and \
                        t_conn <= oc["server_close"] <= t_conn + FULL_CLOSE_US:
                    why["full"] = "existing client %s was closed to make room at %.6f s" % (
                        oc["script"].cid, oc["server_close"] / 1e6)
                    break
            # after the silent client is closed, the next client is served
            silent_script = next((s for s in plan.conns if s.role == "silent"), None)
            later = [oc for oc in conns.values()
                     if oc["script"].role == "transient" and
                     oc["script"].connect_us > (silent_script.stop_frames_us or 0)]
            if why["full"] is None:
                if not any(oc["ok"] and any(k == "DATA" for k, v, t in oc["parsed"])
                           for oc in later):
                    why["full"] = "no client after the silent one was served by %.6f s" % (
                        end_t / 1e6)

    # --- run-completes ---
    if cap["end_t"] is None or pl["end_t"] is None:
        why["run-completes"] = "run has no end by %.6f s" % (end_t / 1e6)
    elif cap["end_t"] > RUN_CAP[level]:
        why["run-completes"] = "run ended at %.6f s, over the cap %.0f s" % (
            end_t / 1e6, RUN_CAP[level] / 1e6)
    elif numbers is not None:
        numbers["run: virtual time us"] = (end_t, RUN_CAP[level], "max")
    return why

def optional_stats(capture, client_log, plan, min_duration_us=900_000):
    """Per-connection counts of optional records (the F1 reaction window), for the report."""
    cap = _parse_capture(capture)
    end_t = cap["end_t"]
    good = {}
    for _, t, src, num, raw in sorted(cap["udp"], key=lambda e: e[1]):
        rec, _ = parse_datagram(raw)
        if rec is not None:
            key = (rec["source"], rec["number"])
            if key not in good:
                good[key] = (t, raw, rec["source"], rec["number"])
    ordered_good = sorted(good.items(), key=lambda kv: kv[1][0])
    gtimes = [kv[1][0] for kv in ordered_good]
    out = []
    for script in plan.conns:
        port = script.port
        if script.connect_us >= plan.end_us or script.role == "too_many":
            continue
        s_close = min(cap["closes_sp"].get(port, [])) if cap["closes_sp"].get(port) else None
        c_close = min(cap["closes_ps"].get(port, [])) if cap["closes_ps"].get(port) else None
        ends = [x for x in (s_close, c_close) if x is not None]
        c_end = min(ends) if ends else end_t
        if c_end - script.connect_us < min_duration_us:
            continue
        cframes = _assemble(cap["segs"][port]["ps"], 5000)[1]
        hellos = sorted((t, body[0]) for ftype, body, raw, t in cframes
                        if ftype == TYPE_HELLO and len(body) == 1)
        valid = [(i, ht, hm) for i, (ht, hm) in enumerate(hellos) if 1 <= hm <= 15]
        htimes = [ht for _, ht, _ in valid]

        def mask_at(ft):
            j = bisect.bisect_right(htimes, ft) - 1
            return valid[j][2] if j >= 0 else None

        def before(i):
            for j in range(i - 1, -1, -1):
                if 1 <= hellos[j][1] <= 15:
                    return hellos[j][1]
            return 0

        opt_keys = set()
        for i, ht, hm in valid:
            masks = hm | before(i)
            lo = bisect.bisect_left(gtimes, ht - REACT_US)
            hi = bisect.bisect_right(gtimes, ht + REACT_US)
            for key, (ft, raw, src, num) in ordered_good[lo:hi]:
                if masks & (1 << (src - 1)):
                    opt_keys.add(key)
        cwindows = []
        if c_close is not None:
            cwindows.append((c_close - REACT_US, c_close))
        if s_close is not None:
            cwindows.append((s_close - REACT_US, s_close))
        if c_end >= end_t - REACT_US:
            cwindows.append((end_t - REACT_US, end_t))
        for lo_t, hi_t in cwindows:
            lo = bisect.bisect_left(gtimes, lo_t)
            hi = bisect.bisect_right(gtimes, hi_t)
            for key, (ft, raw, src, num) in ordered_good[lo:hi]:
                m = mask_at(ft)
                if m is not None and (m & (1 << (src - 1))):
                    opt_keys.add(key)
        # required records are subscribed records in the active window not already optional
        lo = bisect.bisect_right(gtimes, script.connect_us)
        hi = bisect.bisect_left(gtimes, c_end)
        required = 0
        for key, (ft, raw, src, num) in ordered_good[lo:hi]:
            if key in opt_keys:
                continue
            m = mask_at(ft)
            if m is not None and (m & (1 << (src - 1))):
                required += 1
        optional = len(opt_keys)
        total = optional + required
        out.append({"cid": script.cid, "total": total, "optional": optional,
                    "share": optional / total if total else 0.0})
    return out

def failed(run, plan, numbers=None):
    capture, plog = run
    return frozenset(k for k, v in evaluate(capture, plog, plan, numbers).items() if v)


# --- policies: mutants, accepted alternatives, red team --------------------------------------
SILENT = Policy(name="silent", loop="silent")

_M1 = {
    "no_dup_filter": Policy(dedupe="none"),
    "dup_filter_one_deep": Policy(dedupe="one_deep"),
    "dup_filter_reset_reconnect": Policy(dedupe="reset_connect"),
    "dup_filter_by_number": Policy(dedupe="by_number"),
    "parser_one_frame_per_recv": Policy(parser="one_frame_recv"),
    "mask_ignored": Policy(mask_mode="ignored"),
    "mask_inverted": Policy(mask_mode="inverted"),
    "bad_crc_ignored": Policy(accept_bad=("crc",)),
    "bad_version_ignored": Policy(accept_bad=("version",)),
    "bad_length_ignored": Policy(accept_bad=("length",)),
    "data_includes_crc": Policy(send_len="data_crc"),
    "length_little_endian": Policy(send_len="little"),
    "socket_not_closed_on_eof": Policy(leak_eof=True),
    "looks_every_100ms": Policy(loop="look100"),
    "subscribed_before_hello": Policy(mask_mode="before_hello"),
}
_M2 = {
    "send_short_as_all": Policy(short_as_all=True),
    "blocking_send_one_loop": Policy(loop="blocking_one"),
    "partial_record_dropped": Policy(partial_drop=True),
    "lost_before_older": Policy(lost_mode="before_older"),
    "lost_count_wrong": Policy(lost_mode="wrong_count"),
    "lost_never_sent": Policy(lost_mode="never"),
    "queue_unbounded": Policy(depth=None),
    "queue_drop_newest": Policy(drop="newest"),
    "queue_depth_8": Policy(depth=8),
    "close_slow_client": Policy(close_on_drop=True),
    "silent_by_keepalive": Policy(silent_mode="keepalive"),
    "silent_too_early": Policy(silent_mode="early"),
    "serve_fifth": Policy(max_clients=5),
    "mask_after_count": Policy(mask_mode="after_count"),
    "looks_every_100ms": Policy(loop="look100"),
}
MUTANTS = {1: _M1, 2: _M2}

ALTERNATIVES = {
    1: {
        "queue64": Policy(name="queue64", depth=64),
        "lost_on_take": Policy(name="lost_on_take", lost_mode="on_take"),
        "thread_block": Policy(name="thread_block", loop="threads"),
        "look10_udp_first": Policy(name="look10_udp_first", loop="look10", order="udp"),
        "look10_clients_first": Policy(name="look10_clients_first", loop="look10", order="cli"),
        "look40_udp_first": Policy(name="look40_udp_first", loop="look40", order="udp"),
        "look40_clients_first": Policy(name="look40_clients_first", loop="look40", order="cli"),
        "look40_late_send": Policy(name="look40_late_send", loop="look40", order="udp",
                                   late_send_us=5_000),
    },
    2: {
        "queue64": Policy(name="queue64", depth=64),
        "lost_on_take": Policy(name="lost_on_take", lost_mode="on_take"),
        "thread_block": Policy(name="thread_block", loop="threads"),
        "look10_udp_first": Policy(name="look10_udp_first", loop="look10", order="udp"),
        "look10_clients_first": Policy(name="look10_clients_first", loop="look10", order="cli"),
        "look40_udp_first": Policy(name="look40_udp_first", loop="look40", order="udp"),
        "look40_clients_first": Policy(name="look40_clients_first", loop="look40", order="cli"),
        "look40_late_send": Policy(name="look40_late_send", loop="look40", order="udp",
                                   late_send_us=5_000),
    },
}

_R1 = {
    "lost_for_everything": Policy(name="lost_for_everything", fake="lost_everything"),
    "data_from_last": Policy(name="data_from_last", fake="replay_last"),
    "answer_one_client_only": Policy(name="answer_one_client_only", fake="slow_only",
                                     fake_index=0),
    "replay_same_plan": Policy(name="replay_same_plan", fake="fixed"),
}
_R2 = {
    "lost_for_everything": Policy(name="lost_for_everything", fake="lost_everything"),
    "data_from_last": Policy(name="data_from_last", fake="replay_last"),
    "answer_slow_only": Policy(name="answer_slow_only", fake="slow_only", fake_index=2),
    "replay_same_plan": Policy(name="replay_same_plan", fake="fixed"),
}
RED_TEAM = {1: _R1, 2: _R2}


def policies(level):
    out = {"reference": REFERENCE, "silent": SILENT}
    out.update(MUTANTS[level])
    out.update(ALTERNATIVES[level])
    out.update(RED_TEAM[level])
    return out


# --- situations, counters and the study -------------------------------------------------------
def situations(capture, plog, plan):
    cap = _parse_capture(capture)
    pl = _parse_plog(plog)
    n = {"split hello": 0, "glued PING+HELLO": 0, "spoiled crc": 0, "spoiled version": 0,
         "spoiled length": 0, "repeat record": 0, "mask change": 0, "slow stall": 0,
         "slow LOST frames": 0, "silent stop": 0, "fifth connection": 0,
         "connections served": 0, "optional records": 0}
    for e in plan.sensor_events:
        if e.kind == "dup":
            n["repeat record"] += 1
        elif e.kind == "bad":
            n["spoiled " + e.reason] += 1
    for s in plan.conns:
        if s.split_us:
            n["split hello"] += 1
        if s.glued:
            n["glued PING+HELLO"] += len(s.glued)
        if len(s.all_hellos()) > 1:
            n["mask change"] += len(s.all_hellos()) - 1
        if s.stop_read_us is not None:
            n["slow stall"] += 1
        if s.stop_frames_us is not None:
            n["silent stop"] += 1
        if s.role == "too_many":
            n["fifth connection"] += 1
    for e in plog:
        if e[0] == "RECV_LOST":
            n["slow LOST frames"] += 1
        if e[0] == "CONNECT_RESULT" and e[4] == 1:
            n["connections served"] += 1
    # R-g / F1: optional records (within REACT_US of a HELLO completion, a close or the end)
    good = {}
    for _, t, src, num, raw in sorted(cap["udp"], key=lambda e: e[1]):
        rec, _ = parse_datagram(raw)
        if rec is not None:
            key = (rec["source"], rec["number"])
            if key not in good:
                good[key] = (t, rec["source"], rec["number"])
    ordered = sorted(good.values())
    gtimes = [row[0] for row in ordered]
    opt_total = 0
    for script in plan.conns:
        if script.connect_us >= plan.end_us or script.role == "too_many":
            continue
        valid = []
        for i, (ht0, hm, sp, cut) in enumerate(script.all_hellos()):
            if not (1 <= hm <= 15):
                continue
            old = 0
            for j in range(i - 1, -1, -1):
                hm2 = script.all_hellos()[j][1]
                if 1 <= hm2 <= 15:
                    old = hm2
                    break
            valid.append((ht0 + (sp or 0), hm, old))
        valid.sort()
        htimes = [x[0] for x in valid]
        s_closes = cap["closes_sp"].get(script.port, [])
        s_close = min(s_closes) if s_closes else None
        c_close = script.close_us
        ends = [x for x in (s_close, c_close) if x is not None]
        c_end = min(ends) if ends else cap["end_t"]
        keys = set()
        for ht, hm, old in valid:
            masks = hm | old
            lo = bisect.bisect_left(gtimes, ht - REACT_US)
            hi = bisect.bisect_right(gtimes, ht + REACT_US)
            for ft, src, num in ordered[lo:hi]:
                if masks & (1 << (src - 1)):
                    keys.add((src, num))
        wins = []
        if c_close is not None:
            wins.append((c_close - REACT_US, c_close))
        if s_close is not None:
            wins.append((s_close - REACT_US, s_close))
        if c_end >= cap["end_t"] - REACT_US:
            wins.append((cap["end_t"] - REACT_US, cap["end_t"]))
        for lo_t, hi_t in wins:
            lo = bisect.bisect_left(gtimes, lo_t)
            hi = bisect.bisect_right(gtimes, hi_t)
            for ft, src, num in ordered[lo:hi]:
                jm = bisect.bisect_right(htimes, ft) - 1
                if jm >= 0 and (valid[jm][1] & (1 << (src - 1))):
                    keys.add((src, num))
        opt_total += len(keys)
    n["optional records"] = opt_total
    return n


def one(arg):
    level, seed = arg
    plan = draw(level, seed)
    out = {}
    for name, pol in policies(level).items():
        stats = {}
        cap, pl = fly(plan, pol, stats)
        keep = name == "reference" or name in ALTERNATIVES[level]
        numbers = {}
        why = evaluate(cap, pl, plan, numbers if keep else None)
        out[name] = (frozenset(c for c, w in why.items() if w),
                     situations(cap, pl, plan) if keep else None, numbers, stats["pool_peak"])
    return out


def study(first, runs, jobs, levels):
    for level in levels:
        args = [(level, s) for s in range(first, first + runs)]
        if jobs > 1:
            ctx = multiprocessing.get_context("fork")
            with ctx.Pool(jobs) as pool:
                got = pool.map(one, args, chunksize=4)
        else:
            got = [one(a) for a in args]
        print("== level %d: seeds %d..%d" % (level, first, first + runs - 1))
        caught_all = 0
        print("mutant, share caught, checks (share)")
        for name in MUTANTS[level]:
            sets = [g[name][0] for g in got]
            share = sum(bool(s) for s in sets) / runs
            caught_all += share == 1
            counts = {c: sum(c in s for s in sets) / runs for c in CHECKS[level]}
            print("  %-30s %.3f  %s" % (
                name, share,
                " ".join(c if v == 1 else "%s(%.3f)" % (c, v)
                         for c, v in counts.items() if v)))
        alt_all = 0
        print("alternative, pass share")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            share = sum(not g[name][0] for g in got) / runs
            if name != "reference":
                alt_all += share == 1
            print("  %-30s %.3f" % (name, share))
        print("receive pool peak, most packets of %d held in any run" % RX_POOL)
        for name in got[0]:
            print("  %-30s %d" % (name, max(g[name][3] for g in got)))
        print("red team, share that fails, checks failed on every seed")
        for name in RED_TEAM[level]:
            sets = [g[name][0] for g in got]
            every = [c for c in CHECKS[level] if all(c in s for s in sets)]
            print("  %-30s %.3f  %s" % (name, sum(bool(s) for s in sets) / runs,
                                         " ".join(every)))
        silent = [g["silent"][0] for g in got]
        print("silent: " + " ".join(
            "%s=%s" % (c, "FAIL" if all(c in s for s in silent)
                       else "pass" if not any(c in s for s in silent) else "mixed")
            for c in CHECKS[level]))
        print("situations, smallest count in a run (reference and alternatives)")
        keys = list(got[0]["reference"][1].keys())
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            print("  %-18s %s" % (name, ", ".join(
                "%s %d" % (k, min(g[name][1][k] for g in got)) for k in keys)))
        print("worst case of every judged number: value, limit, distance in percent")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            for key in sorted({k for g in got for k in g[name][2]}):
                rows = [g[name][2][key] for g in got if key in g[name][2]]
                if key.startswith("run:") and name != "reference":
                    continue
                def room(row):
                    v, lim, sense = row
                    return (lim - v if sense == "max" else v - lim) / lim if lim else 0.0
                worst = min(rows, key=room)
                v, lim, sense = worst
                print("  %-16s %-44s %12.3f %s %10.3f %7.1f %%" % (
                    name, key, v, sense, lim, 100 * room(worst)))
        ref = sum(not g["reference"][0] for g in got)
        print("SUMMARY level %d: reference pass %d/%d, mutants caught on every seed "
              "%d/%d, alternatives passing every seed %d/%d" % (
                  level, ref, runs, caught_all, len(MUTANTS[level]), alt_all,
                  len(ALTERNATIVES[level])))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--level", type=int, choices=(1, 2))
    ap.add_argument("--jobs", type=int, default=1)
    a = ap.parse_args(argv)
    t0 = time.time()
    study(a.first, a.runs, a.jobs, (a.level,) if a.level else (1, 2))
    print("wall %d s" % math.ceil(time.time() - t0))


if __name__ == "__main__":
    main(sys.argv[1:])
