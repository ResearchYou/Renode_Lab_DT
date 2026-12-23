using System;
using System.Linq;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class MockUSBHIDHost : IDoubleWordPeripheral, IKnownSize, IPeripheral
    {
        private const int ReportSize = 64;

        private const long StatusOffset = 0x00;
        private const long ControlOffset = 0x04;
        private const long OutBase = 0x100;
        private const long InBase = 0x200;

        private const uint StatusOutReady = 1u << 0;
        private const uint StatusInReady = 1u << 1;
        private const uint StatusTouchPresent = 1u << 2;
        private const uint StatusDone = 1u << 3;

        private const uint ControlAckOut = 1u << 0;
        private const uint ControlSendIn = 1u << 1;

        private const byte Magic0 = 0x59;
        private const byte Magic1 = 0x4B;
        private const byte Version = 0x01;
        private const byte Guard = 0x7E;

        private const int CommandOffset = 4;
        private const int NonceOffset = 6;
        private const int ChallengeOffset = 10;
        private const int MacOffset = 10;
        private const int CrcOffset = 62;
        private const int GuardOffset = 63;
        private const int ChallengeSize = 32;
        private const int ChallengeLast = ChallengeOffset + ChallengeSize - 1;

        private const byte CmdGetInfo = 0x01;
        private const byte CmdAuth = 0x02;

        private const byte StatusOk = 0x00;
        private const byte StatusCrc = 0x01;
        private const byte StatusCmd = 0x02;
        private const byte StatusTouch = 0x03;
        private const byte StatusReplay = 0x04;
        // A non-request row writes no report; its check always logs FAIL.
        private const byte StatusNone = 0xFF;

        // GET_INFO answers with this fixed capability MAC; every other reply must
        // carry zeros instead (problem.md, "Response layout").
        private static readonly byte[] GetInfoMac = Encoding.ASCII.GetBytes("YKMOCK1");

        // The resident_secret of make_lab_mac in reference/firmware/main.c, copied so
        // a graded MAC can be recomputed here.
        private static readonly uint[] ResidentSecret =
        {
            0x8d, 0x34, 0x77, 0x10, 0x5a, 0xc9, 0x11, 0x42,
            0xa1, 0xe0, 0x63, 0x2f, 0x9b, 0xd2, 0x7c, 0x08,
            0x44, 0x91, 0xb6, 0x35, 0xef, 0x20, 0x19, 0xaa,
            0x6c, 0xde, 0x03, 0x57, 0x88, 0x14, 0xf1, 0x2b,
        };

        private readonly byte[] outReport = new byte[ReportSize];
        private readonly byte[] inReport = new byte[ReportSize];
        private readonly ScriptedRequest[] script;
        // yk-05: the level 3 queue advances while still running, so a virtual
        // start time is taken per row (rowStartMs) and the cycle total is printed
        // to separate real work from harness stall.
        private readonly long[] rowStartMs;

        private int scriptIndex;
        private uint previousCounter;
        private bool outReady;
        private bool inReady;
        private bool done;
        // Spike only: after request number HoldAfter is checked the host loads no
        // next request, so the token idles until the .resc resets the machine.
        private bool holding;
        private int holdAfter = -1;

        public long Size => 0x300;

        private static IMachine Machine
        {
            get
            {
                foreach (var m in EmulationManager.Instance.CurrentEmulation.Machines)
                {
                    if (m.SystemBus.GetCPUs().Any())
                    {
                        return m;
                    }
                }
                return null;
            }
        }


        private long elapsed => 0;
        private long el => 0;

        // 1-based request number after which the host holds; -1 never holds.
        public int HoldAfter
        {
            get => holdAfter;
            set => holdAfter = value;
        }

        // yk-05: the reset is driven by run_reset.resc, so the host needs no machine.
        public MockUSBHIDHost()
        {
            // One request per rule boundary, ordered so the ring is in a known state.
            // Why each new row is there:
            // LOW_NONCE_NOT_FULL: the stale rule applies only to a full ring (5 of
            // 8 slots used here), so nonce 0x0FF is still fresh.
            // BAD_CRC_REPLAY and UNKNOWN_CMD: precedence (CRC, then CMD, then touch,
            // then replay) on requests that break several rules at once.
            // NONCE_LAST_BYTE: a pair compare must cover all 32 challenge bytes.
            // AUTH_109: pushes 0x0FF out so the ring's lowest nonce is 0x103.
            // STALE_BOUNDARY: a nonce equal to the lowest is not stale (`<`, not
            // `<=`), and the pair 0x103/0x43 is not in the ring.
            // Nonces count up and the challenge seed changes per new pair, so every
            // expected answer follows from the rules in problem.md.
            script = new[]
            {
                new ScriptedRequest(1, CmdGetInfo, 0x000u, 0x10, false, "GET_INFO", StatusOk),
                new ScriptedRequest(2, CmdAuth,    0x100u, 0x20, true,  "AUTH_FIRST", StatusOk),
                new ScriptedRequest(3, CmdAuth,    0x100u, 0x20, true,  "REPLAY_NEXT_SEQ", StatusReplay),
                new ScriptedRequest(4, CmdAuth,    0x101u, 0x21, true,  "AUTH_101", StatusOk),
                new ScriptedRequest(5, CmdAuth,    0x102u, 0x22, true,  "AUTH_102", StatusOk),
                new ScriptedRequest(6, CmdAuth,    0x103u, 0x23, true,  "AUTH_103", StatusOk),
                // yk-05: run_reset.resc holds here, resets, and resumes at the next row.
                new ScriptedRequest(7, CmdAuth,    0x0FFu, 0x1F, true,  "LOW_NONCE_NOT_FULL", StatusOk),
                new ScriptedRequest(8, CmdAuth,    0x101u, 0x21, true,  "REPLAY_DISTANCE_2", StatusReplay),
                new ScriptedRequest(5, CmdAuth,    0x102u, 0x22, true,  "REPLAY_SAME_SEQ", StatusReplay),
                new ScriptedRequest(9, CmdAuth,    0x103u, 0x23, false, "REPLAY_NO_TOUCH", StatusTouch),
                new ScriptedRequest(10, CmdAuth,   0x103u, 0x23, true,  "BAD_CRC_REPLAY", StatusCrc, 0x00, true),
                new ScriptedRequest(11, 0x7F,      0x103u, 0x23, false, "UNKNOWN_CMD", StatusCmd),
                new ScriptedRequest(12, CmdAuth,   0x103u, 0x33, true,  "NONCE_NEW_CHALLENGE", StatusOk),
                new ScriptedRequest(13, CmdAuth,   0x103u, 0x23, true,  "NONCE_LAST_BYTE", StatusOk, 0x01, false),
                new ScriptedRequest(14, CmdAuth,   0x104u, 0x24, true,  "AUTH_104", StatusOk),
                new ScriptedRequest(15, CmdAuth,   0x105u, 0x25, true,  "AUTH_105", StatusOk),
                new ScriptedRequest(16, CmdAuth,   0x106u, 0x26, true,  "AUTH_106", StatusOk),
                new ScriptedRequest(17, CmdAuth,   0x107u, 0x27, true,  "AUTH_107", StatusOk),
                new ScriptedRequest(18, CmdAuth,   0x108u, 0x28, true,  "AUTH_108", StatusOk),
                new ScriptedRequest(19, CmdAuth,   0x109u, 0x29, true,  "AUTH_109", StatusOk),
                new ScriptedRequest(20, CmdAuth,   0x100u, 0x20, true,  "REPLAY_STALE", StatusReplay),
                new ScriptedRequest(21, CmdAuth,   0x103u, 0x43, true,  "STALE_BOUNDARY", StatusOk),
                new ScriptedRequest(22, CmdAuth,   0x104u, 0x24, true,  "REPLAY_IN_WINDOW", StatusReplay),
                new ScriptedRequest(23, CmdAuth,   0x10Au, 0x2A, true,  "AUTH_FRESH", StatusOk),
                // yk-12: an unknown command with a broken CRC must fail on the CRC
                // first (ERR_CRC), not on the command (ERR_CMD).
                new ScriptedRequest(24, 0x7F,      0x103u, 0x23, true,  "BAD_CRC_UNKNOWN_CMD", StatusCrc, 0x00, true),
                // yk-12: after AUTH_FRESH the 8-entry ring still holds AUTH_104's pair
                // (0x104, 0x24) and its nonce is not below the lowest remembered
                // 0x103, so only the 8-entry ring rejects it; a 7-entry ring dropped
                // that pair and accepts it.
                new ScriptedRequest(25, CmdAuth,   0x104u, 0x24, true,  "RING_HOLDS_EIGHT", StatusReplay),
            };
            rowStartMs = new long[script.Length];
            Console.WriteLine("A TS " + string.Join(" ", typeof(Antmicro.Renode.Time.TimeStamp)
                .GetMembers().Select(m => m.Name)));
            Console.WriteLine("A CPU " + string.Join(" ", typeof(Antmicro.Renode.Peripherals.CPU.ICPU)
                .GetMembers().Select(m => m.Name)));
            Console.WriteLine("A MACH " + string.Join(" ", typeof(IMachine)
                .GetMembers().Select(m => m.Name)));
            LoadCurrentRequest();
        }

        public uint ReadDoubleWord(long offset)
        {
            if (offset == StatusOffset)
            {
                var status = 0u;
                if (outReady) status |= StatusOutReady;
                if (inReady) status |= StatusInReady;
                if (done) status |= StatusDone;
                // The touch bit describes the request, so it also stays set while the
                // token still holds the request and builds its answer.
                if (!done && scriptIndex < script.Length && script[scriptIndex].TouchPresent)
                {
                    status |= StatusTouchPresent;
                }
                return status;
            }

            if (offset >= OutBase && offset < OutBase + ReportSize)
            {
                return ReadWord(outReport, offset - OutBase);
            }

            if (offset >= InBase && offset < InBase + ReportSize)
            {
                return ReadWord(inReport, offset - InBase);
            }

            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if (offset == ControlOffset)
            {
                if ((value & ControlAckOut) != 0)
                {
                    outReady = false;
                    this.Log(LogLevel.Info, "MOCK_USB_HOST: OUT_ACK");
                }

                if ((value & ControlSendIn) != 0)
                {
                    inReady = true;
                    HandleTokenResponse();
                    AdvanceScript();
                }
                return;
            }

            if (offset >= InBase && offset < InBase + ReportSize)
            {
                WriteWord(inReport, offset - InBase, value);
            }
        }

        public void Reset()
        {
            Array.Clear(outReport, 0, outReport.Length);
            Array.Clear(inReport, 0, inReport.Length);
            if (holding)
            {
                // A reset while holding continues the script: the counter check
                // must also survive it, so previousCounter is kept.
                holding = false;
                outReady = false;
                inReady = false;
                this.Log(LogLevel.Info, "MOCK_USB_HOST: RESUME at {0}", script[scriptIndex].Label);
                LoadCurrentRequest();
                return;
            }
            scriptIndex = 0;
            previousCounter = 0;
            outReady = false;
            inReady = false;
            done = false;
            LoadCurrentRequest();
        }

        private void AdvanceScript()
        {
            scriptIndex++;
            inReady = false;

            if (scriptIndex >= script.Length)
            {
                done = true;
                this.Log(LogLevel.Info, "MOCK_USB_HOST: SCRIPT_DONE");
                return;
            }

            // Held after HoldAfter: the next request is prepared, then OUT_READY is
            // taken back so the token sees nothing to do and idles until Reset().
            // Preparing it here gives the reset RESUME message its label and keeps
            // the row timing in the right place.
            rowStartMs[scriptIndex] = elapsed;
            LoadCurrentRequest();
            if (scriptIndex == holdAfter)
            {
                holding = true;
                outReady = false;
                this.Log(LogLevel.Info, "MOCK_USB_HOST: HOLD after {0}", scriptIndex);
            }
        }

        private void LoadCurrentRequest()
        {
            if (scriptIndex >= script.Length)
            {
                done = true;
                return;
            }

            // Every entry point (boot, resume after a hold) re-times the row.
            rowStartMs[scriptIndex] = elapsed;
            Array.Clear(outReport, 0, outReport.Length);
            Array.Clear(inReport, 0, inReport.Length);

            var req = script[scriptIndex];
            outReport[0] = Magic0;
            outReport[1] = Magic1;
            outReport[2] = Version;
            outReport[3] = req.Sequence;
            outReport[4] = req.Command;
            WriteUInt32(outReport, NonceOffset, req.Nonce);

            for (var i = 0; i < ChallengeSize; i++)
            {
                outReport[ChallengeOffset + i] = (byte)(req.ChallengeSeed + i);
            }
            outReport[ChallengeLast] ^= req.ChallengeLastXor;
            // Later in the frame, so it cannot disturb the challenge bytes.
            outReport[5] = req.ChallengeLastXor;

            outReport[CrcOffset] = Crc8(outReport, ReportSize - 2);
            if (req.BadCrc)
            {
                outReport[CrcOffset] ^= 0xFF;
            }
            outReport[GuardOffset] = Guard;
            outReady = true;

            this.Log(LogLevel.Info,
                "MOCK_USB_HOST: OUT seq={0} label={1} cmd={2} touch={3} nonce=0x{4:X8} challenge={5}",
                req.Sequence, req.Label, CommandName(req.Command), req.TouchPresent ? 1 : 0,
                req.Nonce, Hex(outReport, ChallengeOffset, ChallengeSize));
        }

        private void HandleTokenResponse()
        {
            if (scriptIndex >= script.Length)
            {
                return;
            }

            var req = script[scriptIndex];
            this.Log(LogLevel.Info,
                "MOCK_USB_HOST: WALL row={0} ROW_START_MS={1} ROW_END_MS={2} WALL_MS_SINCE_LAST={3} "
                + "cpu_cycles={4}",
                scriptIndex + 1, rowStartMs[scriptIndex], elapsed,
                elapsed - rowStartMs[scriptIndex], el);

            // The reply is snapshot first: once this handler runs, the token can write
            // more words while the CRC, MAC and report are still being read, so the
            // shared buffer would mix two halves of the frame.
            var frame = (byte[])inReport.Clone();
            var seq = frame[3];
            var status = frame[4];
            var counter = ReadUInt32(frame, NonceOffset);
            var crcOk = frame[0] == Magic0 &&
                        frame[1] == Magic1 &&
                        frame[2] == Version &&
                        frame[GuardOffset] == Guard &&
                        frame[CrcOffset] == Crc8(frame, ReportSize - 2);

            var macKind = CheckMac(req, frame, counter);

            this.Log(LogLevel.Info,
                "MOCK_USB_HOST: IN seq={0} label={1} status={2} counter={3} crc={4} mac={5}",
                seq, req.Label, StatusName(status), counter, crcOk ? "OK" : "BAD", macKind);

            // Counter checks are relative so one wrong decision fails one step,
            // not every later one: an accepted request counts up by one, while
            // errors and GET_INFO keep the counter.
            var counterAdvances = req.ExpectedStatus == StatusOk && req.Command == CmdAuth;
            var expectedCounter = counterAdvances ? previousCounter + 1 : previousCounter;
            previousCounter = counter;

            // A response must also be a well-formed frame (magic, version, guard,
            // CRC-8), carry the promised status and counter, and the graded MAC.
            var pass = crcOk && status == req.ExpectedStatus && expectedCounter == counter &&
                       macKind == "OK";
            var actual = StatusName(status);
            if (!crcOk)
            {
                actual += "+BAD_CRC";
            }

            this.Log(pass ? LogLevel.Info : LogLevel.Error,
                "MOCK_USB_HOST: CHECK {0} {1} expected_status={2} status={3} expected_counter={4} counter={5} mac={6}",
                req.Label, pass ? "OK" : "FAIL", StatusName(req.ExpectedStatus), actual,
                expectedCounter, counter, macKind);
            Console.Write(pass ? "OK " : "FAIL ");
            Console.WriteLine("MOCK_USB_HOST: CHECKED {0} {1}", req.Label, pass ? "OK" : "FAIL");
        }

        // "OK" is the graded value, "BAD" a wrong one; "NONZERO" means the MAC
        // field was filled where the rule asks for zeros.
        private string CheckMac(ScriptedRequest req, byte[] frame, uint counter)
        {
            var macEmpty = IsZero(frame, MacOffset, ChallengeSize);
            if (req.ExpectedStatus != StatusOk)
            {
                return macEmpty ? "OK" : "NONZERO";
            }

            if (req.Command == CmdGetInfo)
            {
                return Equal(frame, MacOffset, GetInfoMac, 0, GetInfoMac.Length) ? "OK" : "NONZERO";
            }

            if (macEmpty)
            {
                return "BAD";
            }

            var expected = MakeLabMac(req, counter);
            if (!Equal(frame, MacOffset, expected, 0, ChallengeSize))
            {
                this.Log(LogLevel.Error, "MOCK_USB_HOST: MAC expected={0} got={1}",
                    Hex(expected, 0, ChallengeSize), Hex(frame, MacOffset, ChallengeSize));
                return "BAD";
            }
            return "OK";
        }

        private static byte[] MakeLabMac(ScriptedRequest req, uint counter)
        {
            var state = new uint[] { 0x243F6A88u, 0x85A308D3u, 0x13198A2Eu, 0x03707344u,
                                     0xA4093822u, 0x299F31D0u, 0x082EFA98u, 0xEC4E6C89u };
            var challenge = new byte[ChallengeSize];
            for (var i = 0; i < challenge.Length; i++)
            {
                challenge[i] = (byte)(req.ChallengeSeed + i);
            }
            challenge[challenge.Length - 1] ^= req.ChallengeLastXor;

            for (var i = 0; i < state.Length; i++)
            {
                var secretWord = ResidentSecret[i * 4] | ResidentSecret[i * 4 + 1] << 8 |
                                 ResidentSecret[i * 4 + 2] << 16 | ResidentSecret[i * 4 + 3] << 24;
                state[i] ^= secretWord ^ req.Nonce ^ counter;
            }

            for (var round = 0u; round < 4u; round++)
            {
                for (var i = 0; i < challenge.Length; i++)
                {
                    var lane = (uint)i & 7u;
                    state[lane] += challenge[i] + ResidentSecret[(i + (int)round) % 32];
                    state[lane] = RotateLeft(state[lane], ((i + (int)round) & 7) + 3);
                    state[lane] ^= state[(lane + 1u) & 7u] + 0x9E3779B9u + round;
                }
            }

            var mac = new byte[ChallengeSize];
            for (var i = 0; i < state.Length; i++)
            {
                WriteUInt32(mac, i * 4, state[i]);
            }
            return mac;
        }

        private static uint RotateLeft(uint value, int bits)
        {
            return (value << bits) | (value >> (32 - bits));
        }

        private static bool IsZero(byte[] buffer, int start, int length)
        {
            for (var i = 0; i < length; i++)
            {
                if (buffer[start + i] != 0)
                {
                    return false;
                }
            }
            return true;
        }

        private static bool Equal(byte[] a, int aStart, byte[] b, int bStart, int length)
        {
            for (var i = 0; i < length; i++)
            {
                if (a[aStart + i] != b[bStart + i])
                {
                    return false;
                }
            }
            return true;
        }

        private static uint ReadWord(byte[] buffer, long offset)
        {
            var index = (int)offset;
            return (uint)(buffer[index] |
                         (buffer[index + 1] << 8) |
                         (buffer[index + 2] << 16) |
                         (buffer[index + 3] << 24));
        }

        private static void WriteWord(byte[] buffer, long offset, uint value)
        {
            var index = (int)offset;
            buffer[index + 0] = (byte)value;
            buffer[index + 1] = (byte)(value >> 8);
            buffer[index + 2] = (byte)(value >> 16);
            buffer[index + 3] = (byte)(value >> 24);
        }

        private static void WriteUInt32(byte[] buffer, int index, uint value)
        {
            buffer[index + 0] = (byte)value;
            buffer[index + 1] = (byte)(value >> 8);
            buffer[index + 2] = (byte)(value >> 16);
            buffer[index + 3] = (byte)(value >> 24);
        }

        private static uint ReadUInt32(byte[] buffer, int index)
        {
            return (uint)(buffer[index] |
                         (buffer[index + 1] << 8) |
                         (buffer[index + 2] << 16) |
                         (buffer[index + 3] << 24));
        }

        private static string Hex(byte[] buffer, int start, int length)
        {
            var builder = new StringBuilder(length * 2);
            for (var i = 0; i < length; i++)
            {
                builder.Append(buffer[start + i].ToString("X2"));
            }
            return builder.ToString();
        }

        private static byte Crc8(byte[] data, int length)
        {
            byte crc = 0;
            for (var i = 0; i < length; i++)
            {
                crc ^= data[i];
                for (var bit = 0; bit < 8; bit++)
                {
                    crc = (crc & 0x80) != 0 ? (byte)((crc << 1) ^ 0x07)
                                            : (byte)(crc << 1);
                }
            }
            return crc;
        }

        private static string CommandName(byte command)
        {
            switch (command)
            {
                case CmdGetInfo: return "GET_INFO";
                case CmdAuth: return "AUTH";
                default: return "UNKNOWN";
            }
        }

        private static string StatusName(byte status)
        {
            switch (status)
            {
                case StatusOk: return "OK";
                case StatusCrc: return "ERR_CRC";
                case StatusCmd: return "ERR_CMD";
                case StatusTouch: return "ERR_TOUCH";
                case StatusReplay: return "ERR_REPLAY";
                case StatusNone: return "NONE";
                default: return "ERR_UNKNOWN";
            }
        }

        private struct ScriptedRequest
        {
            public ScriptedRequest(byte sequence, byte command, uint nonce,
                byte challengeSeed, bool touchPresent, string label, byte expectedStatus,
                byte challengeLastXor = 0x00, bool badCrc = false)
            {
                Sequence = sequence;
                Command = command;
                Nonce = nonce;
                ChallengeSeed = challengeSeed;
                TouchPresent = touchPresent;
                Label = label;
                ExpectedStatus = expectedStatus;
                ChallengeLastXor = challengeLastXor;
                BadCrc = badCrc;
            }

            public readonly byte Sequence;
            public readonly byte Command;
            public readonly uint Nonce;
            public readonly byte ChallengeSeed;
            public readonly bool TouchPresent;
            public readonly string Label;
            public readonly byte ExpectedStatus;
            // XORed into challenge byte 31, and mirrored into flag byte 5.
            public readonly byte ChallengeLastXor;
            public readonly bool BadCrc;
        }
    }
}