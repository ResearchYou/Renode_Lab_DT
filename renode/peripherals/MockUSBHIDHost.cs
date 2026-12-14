using System;
using System.Text;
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

        private const byte CmdGetInfo = 0x01;
        private const byte CmdAuth = 0x02;

        private const byte StatusOk = 0x00;
        private const byte StatusTouch = 0x03;
        private const byte StatusReplay = 0x04;

        private readonly byte[] outReport = new byte[ReportSize];
        private readonly byte[] inReport = new byte[ReportSize];
        private readonly ScriptedRequest[] script;

        private int scriptIndex;
        private uint previousCounter;
        private bool outReady;
        private bool inReady;
        private bool done;

        public long Size => 0x300;

        public MockUSBHIDHost()
        {
            // Nonces count up (the honest host never reuses one) and the challenge
            // seed changes, so each expected answer follows from the replay rules
            // in problem.md. Step 8 reuses step 5's HID sequence on purpose.
            script = new[]
            {
                new ScriptedRequest(1, CmdGetInfo, 0x000u, 0x10, false, "GET_INFO", StatusOk),
                new ScriptedRequest(2, CmdAuth,    0x100u, 0x20, true,  "AUTH_FIRST", StatusOk),
                new ScriptedRequest(3, CmdAuth,    0x100u, 0x20, true,  "REPLAY_NEXT_SEQ", StatusReplay),
                new ScriptedRequest(4, CmdAuth,    0x101u, 0x21, true,  "AUTH_101", StatusOk),
                new ScriptedRequest(5, CmdAuth,    0x102u, 0x22, true,  "AUTH_102", StatusOk),
                new ScriptedRequest(6, CmdAuth,    0x103u, 0x23, true,  "AUTH_103", StatusOk),
                new ScriptedRequest(7, CmdAuth,    0x101u, 0x21, true,  "REPLAY_DISTANCE_2", StatusReplay),
                new ScriptedRequest(5, CmdAuth,    0x102u, 0x22, true,  "REPLAY_SAME_SEQ", StatusReplay),
                new ScriptedRequest(8, CmdAuth,    0x103u, 0x23, false, "REPLAY_NO_TOUCH", StatusTouch),
                new ScriptedRequest(9, CmdAuth,    0x103u, 0x33, true,  "NONCE_NEW_CHALLENGE", StatusOk),
                new ScriptedRequest(10, CmdAuth,   0x104u, 0x24, true,  "AUTH_104", StatusOk),
                new ScriptedRequest(11, CmdAuth,   0x105u, 0x25, true,  "AUTH_105", StatusOk),
                new ScriptedRequest(12, CmdAuth,   0x106u, 0x26, true,  "AUTH_106", StatusOk),
                new ScriptedRequest(13, CmdAuth,   0x107u, 0x27, true,  "AUTH_107", StatusOk),
                new ScriptedRequest(14, CmdAuth,   0x108u, 0x28, true,  "AUTH_108", StatusOk),
                new ScriptedRequest(15, CmdAuth,   0x100u, 0x20, true,  "REPLAY_STALE", StatusReplay),
                new ScriptedRequest(16, CmdAuth,   0x104u, 0x24, true,  "REPLAY_IN_WINDOW", StatusReplay),
                new ScriptedRequest(17, CmdAuth,   0x109u, 0x29, true,  "AUTH_FRESH", StatusOk),
            };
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

            LoadCurrentRequest();
        }

        private void LoadCurrentRequest()
        {
            if (scriptIndex >= script.Length)
            {
                done = true;
                return;
            }

            Array.Clear(outReport, 0, outReport.Length);
            Array.Clear(inReport, 0, inReport.Length);

            var req = script[scriptIndex];
            outReport[0] = Magic0;
            outReport[1] = Magic1;
            outReport[2] = Version;
            outReport[3] = req.Sequence;
            outReport[4] = req.Command;
            WriteUInt32(outReport, 6, req.Nonce);

            for (var i = 0; i < 32; i++)
            {
                outReport[10 + i] = (byte)(req.ChallengeSeed + i);
            }

            outReport[62] = Crc8(outReport, ReportSize - 2);
            outReport[63] = Guard;
            outReady = true;

            this.Log(LogLevel.Info,
                "MOCK_USB_HOST: OUT seq={0} label={1} cmd={2} touch={3} nonce=0x{4:X8} challenge={5}",
                req.Sequence, req.Label, CommandName(req.Command), req.TouchPresent ? 1 : 0,
                req.Nonce, Hex(outReport, 10, 32));
        }

        private void HandleTokenResponse()
        {
            if (scriptIndex >= script.Length)
            {
                return;
            }

            var req = script[scriptIndex];
            var seq = inReport[3];
            var status = inReport[4];
            var counter = ReadUInt32(inReport, 6);
            var crcOk = inReport[0] == Magic0 &&
                        inReport[1] == Magic1 &&
                        inReport[2] == Version &&
                        inReport[63] == Guard &&
                        inReport[62] == Crc8(inReport, ReportSize - 2);

            this.Log(LogLevel.Info,
                "MOCK_USB_HOST: IN seq={0} label={1} status={2} counter={3} crc={4} mac={5}",
                seq, req.Label, StatusName(status), counter, crcOk ? "OK" : "BAD",
                Hex(inReport, 10, 32));

            // Counter checks are relative so one wrong decision fails one step,
            // not every later one: an accepted request counts up by one, while
            // errors and GET_INFO keep the counter.
            var counterAdvances = req.ExpectedStatus == StatusOk && req.Command == CmdAuth;
            var expectedCounter = counterAdvances ? previousCounter + 1 : previousCounter;
            previousCounter = counter;

            // A response must also be a well-formed frame (magic, version, guard, CRC-8).
            var pass = crcOk && status == req.ExpectedStatus && expectedCounter == counter;
            var actual = StatusName(status);
            if (!crcOk)
            {
                actual += "+BAD_CRC";
            }

            this.Log(pass ? LogLevel.Info : LogLevel.Error,
                "MOCK_USB_HOST: CHECK {0} {1} expected_status={2} status={3} expected_counter={4} counter={5}",
                req.Label, pass ? "OK" : "FAIL", StatusName(req.ExpectedStatus), actual,
                expectedCounter, counter);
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
                case 0x00: return "OK";
                case 0x01: return "ERR_CRC";
                case 0x02: return "ERR_CMD";
                case 0x03: return "ERR_TOUCH";
                case 0x04: return "ERR_REPLAY";
                default: return "ERR_UNKNOWN";
            }
        }

        private struct ScriptedRequest
        {
            public ScriptedRequest(byte sequence, byte command, uint nonce,
                byte challengeSeed, bool touchPresent, string label, byte expectedStatus)
            {
                Sequence = sequence;
                Command = command;
                Nonce = nonce;
                ChallengeSeed = challengeSeed;
                TouchPresent = touchPresent;
                Label = label;
                ExpectedStatus = expectedStatus;
            }

            public readonly byte Sequence;
            public readonly byte Command;
            public readonly uint Nonce;
            public readonly byte ChallengeSeed;
            public readonly bool TouchPresent;
            public readonly string Label;
            public readonly byte ExpectedStatus;
        }
    }
}
