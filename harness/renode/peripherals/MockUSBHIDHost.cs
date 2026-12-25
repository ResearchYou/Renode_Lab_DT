using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Peripherals.Bus;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    // The mock USB HID host. It presents the 64-byte requests of a script file one at a time
    // and logs every answer byte for byte. It judges nothing: harness/judge.py does that from
    // the log. After a request marked for a power cut the host goes quiet until the machine
    // is reset, and presents the next request after it.
    public class MockUSBHIDHost : IDoubleWordPeripheral, IKnownSize, IPeripheral
    {
        private const int ReportSize = 64;

        private const long StatusOffset = 0x00;
        private const long ControlOffset = 0x04;
        private const long OutBase = 0x100;
        private const long InBase = 0x200;

        private const uint StatusOutReady = 1u << 0;
        private const uint StatusTouchPresent = 1u << 2;
        private const uint StatusDone = 1u << 3;

        private const uint ControlAckOut = 1u << 0;
        private const uint ControlSendIn = 1u << 1;

        private readonly byte[] outReport = new byte[ReportSize];
        private readonly byte[] inReport = new byte[ReportSize];
        private readonly List<ScriptedRequest> script = new List<ScriptedRequest>();

        private int index;
        private bool outReady;
        // A request has been presented and not answered yet; only then is an answer taken.
        private bool waiting;
        private bool holding;
        private bool done;
        // The token has touched the control register since power-on.
        private bool started;
        // The power was cut before the token had answered: no further request is sent.
        private bool stopped;

        private readonly IMachine machine;

        public MockUSBHIDHost(IMachine machine)
        {
            this.machine = machine;
        }

        public long Size => 0x300;

        // One request per line: LABEL TOUCH CUT_AFTER FRAME, the frame as 128 hex digits.
        public void LoadScript(string path)
        {
            script.Clear();
            foreach(var line in File.ReadAllLines(path))
            {
                var part = line.Split(' ');
                if(part.Length != 4 || part[3].Length != 2 * ReportSize)
                {
                    throw new ArgumentException("bad script line: " + line);
                }
                var frame = new byte[ReportSize];
                for(var i = 0; i < ReportSize; i++)
                {
                    frame[i] = byte.Parse(part[3].Substring(2 * i, 2), NumberStyles.HexNumber,
                        CultureInfo.InvariantCulture);
                }
                script.Add(new ScriptedRequest(part[0], part[1] == "1", part[2] == "1", frame));
            }
            index = 0;
            Report("SCRIPT rows={0}", script.Count);
            Present();
        }

        // The script of the run calls this when the planned time is over, whatever the token did.
        public void Finish()
        {
            Report("END");
        }

        public uint ReadDoubleWord(long offset)
        {
            if(offset == StatusOffset)
            {
                var status = 0u;
                if(outReady)
                {
                    status |= StatusOutReady;
                }
                if(done)
                {
                    status |= StatusDone;
                }
                // The touch bit stays set until the request has been answered.
                if(waiting && script[index].Touch)
                {
                    status |= StatusTouchPresent;
                }
                return status;
            }
            if(offset >= OutBase && offset < OutBase + ReportSize)
            {
                return ReadWord(outReport, (int)(offset - OutBase));
            }
            if(offset >= InBase && offset < InBase + ReportSize)
            {
                return ReadWord(inReport, (int)(offset - InBase));
            }
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if(offset == ControlOffset)
            {
                started = true;
                if((value & ControlAckOut) != 0)
                {
                    outReady = false;
                }
                if((value & ControlSendIn) != 0)
                {
                    TakeAnswer();
                }
                return;
            }
            if(offset >= InBase && offset < InBase + ReportSize)
            {
                var at = (int)(offset - InBase);
                for(var i = 0; i < 4; i++)
                {
                    inReport[at + i] = (byte)(value >> (8 * i));
                }
            }
        }

        public void Reset()
        {
            if(holding)
            {
                holding = false;
                started = false;
                Report("RESUME row={0} label={1}", index + 1,
                    script[index].Label);
                Present();
                return;
            }
            if(script.Count == 0 || done || stopped)
            {
                return;
            }
            if(started)
            {
                stopped = true;
                waiting = false;
                outReady = false;
                Report("LATE row={0} label={1}", index + 1,
                    script[index].Label);
                return;
            }
            Present();
        }

        private void TakeAnswer()
        {
            if(!waiting)
            {
                Report("UNASKED frame={0}", Hex(inReport));
                return;
            }
            Report("IN row={0} label={1} frame={2}", index + 1,
                script[index].Label, Hex(inReport));

            var cut = script[index].CutAfter;
            waiting = false;
            outReady = false;
            Array.Clear(outReport, 0, ReportSize);
            Array.Clear(inReport, 0, ReportSize);
            index++;
            if(index >= script.Count)
            {
                done = true;
                Report("SCRIPT_DONE");
                return;
            }
            if(cut)
            {
                // The next request stays invisible until the power is back.
                holding = true;
                Report("HOLD after={0}", index);
                return;
            }
            Present();
        }

        private void Present()
        {
            var request = script[index];
            Array.Copy(request.Frame, outReport, ReportSize);
            Array.Clear(inReport, 0, ReportSize);
            outReady = true;
            waiting = true;
            Report("OUT row={0} label={1} touch={2} frame={3}",
                index + 1, request.Label, request.Touch ? 1 : 0, Hex(outReport));
        }

        // Every line ends with the virtual time in microseconds.
        private void Report(string format, params object[] args)
        {
            var us = (long)Math.Round(machine.ElapsedVirtualTime.TimeElapsed.TotalMilliseconds * 1000.0);
            this.Log(LogLevel.Info, "MOCK_USB_HOST: {0} t={1}",
                string.Format(CultureInfo.InvariantCulture, format, args), us);
        }

        private static uint ReadWord(byte[] buffer, int at)
        {
            return (uint)(buffer[at] | (buffer[at + 1] << 8) | (buffer[at + 2] << 16) |
                          (buffer[at + 3] << 24));
        }

        private static string Hex(byte[] buffer)
        {
            var builder = new StringBuilder(buffer.Length * 2);
            foreach(var value in buffer)
            {
                builder.Append(value.ToString("X2"));
            }
            return builder.ToString();
        }

        private struct ScriptedRequest
        {
            public ScriptedRequest(string label, bool touch, bool cutAfter, byte[] frame)
            {
                Label = label;
                Touch = touch;
                CutAfter = cutAfter;
                Frame = frame;
            }

            public readonly string Label;
            public readonly bool Touch;
            public readonly bool CutAfter;
            public readonly byte[] Frame;
        }
    }
}
