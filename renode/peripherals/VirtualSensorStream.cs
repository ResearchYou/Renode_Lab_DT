using Antmicro.Renode.Core;
using Antmicro.Renode.Logging;

namespace Antmicro.Renode.Peripherals.I2C
{
    public class VirtualSensorStream : II2CPeripheral
    {
        public VirtualSensorStream()
        {
            samples = DefaultSamples;
            Reset();
        }

        // Comma-separated decimal int16 values, e.g. "500,506,612". Replaces the stream.
        // A bad list is logged and leaves the current samples in place.
        public string SampleList
        {
            get
            {
                var parts = new string[samples.Length];
                for(var i = 0; i < samples.Length; i++)
                {
                    parts[i] = samples[i].ToString();
                }
                return string.Join(",", parts);
            }
            set
            {
                if(!TryParseSampleList(value, out var parsed, out var error))
                {
                    this.Log(LogLevel.Error, "SampleList '{0}' rejected: {1}; keeping {2} samples",
                        value, error, samples.Length);
                    return;
                }
                samples = parsed;
                this.Log(LogLevel.Info, "SampleList set to {0} samples: {1}", samples.Length, SampleList);
                Reset();
            }
        }

        public void Reset()
        {
            selectedRegister = RegisterNextSample;
            sampleIndex = 0;
            readOffset = 0;
            frameActive = false;
        }

        public void Write(byte[] data)
        {
            if(data.Length > 0)
            {
                selectedRegister = data[0];
                readOffset = 0;
                frameActive = false;
            }
        }

        public byte[] Read(int count = 1)
        {
            if(selectedRegister != RegisterNextSample)
            {
                return new byte[count];
            }

            if(!frameActive)
            {
                LoadFrame();
            }

            var result = new byte[count];
            for(var i = 0; i < count; i++)
            {
                result[i] = currentFrame[readOffset];
                readOffset++;
                if(readOffset >= currentFrame.Length)
                {
                    AdvanceSample();
                    if(i + 1 < count)
                    {
                        LoadFrame();
                    }
                }
            }

            return result;
        }

        public void FinishTransmission()
        {
        }

        private static bool TryParseSampleList(string list, out short[] parsed, out string error)
        {
            parsed = null;
            error = null;
            if(string.IsNullOrWhiteSpace(list))
            {
                error = "empty list";
                return false;
            }

            var parts = list.Split(',');
            if(parts.Length > MaxSamples)
            {
                error = string.Format("more than {0} values", MaxSamples);
                return false;
            }

            var result = new short[parts.Length];
            for(var i = 0; i < parts.Length; i++)
            {
                if(!short.TryParse(parts[i].Trim(), System.Globalization.NumberStyles.Integer,
                        System.Globalization.CultureInfo.InvariantCulture, out result[i]))
                {
                    error = string.Format("'{0}' is not a decimal int16", parts[i].Trim());
                    return false;
                }
            }

            parsed = result;
            return true;
        }

        private void LoadFrame()
        {
            var index = sampleIndex;
            if(index >= samples.Length)
            {
                index = samples.Length - 1;
            }

            var value = samples[index];
            currentFrame[0] = (byte)(index >> 8);
            currentFrame[1] = (byte)index;
            currentFrame[2] = (byte)(value >> 8);
            currentFrame[3] = (byte)value;
            readOffset = 0;
            frameActive = true;
        }

        private void AdvanceSample()
        {
            if(sampleIndex < samples.Length)
            {
                sampleIndex++;
            }
            readOffset = 0;
            frameActive = false;
        }

        private const byte RegisterNextSample = 0x00;
        private const int MaxSamples = 64;

        private static readonly short[] DefaultSamples =
        {
            500, 506, 612, 520, 785, 532, 340, 650, 545, 498,
        };

        private short[] samples;
        private byte selectedRegister;
        private int sampleIndex;
        private int readOffset;
        private bool frameActive;
        private readonly byte[] currentFrame = new byte[4];
    }
}