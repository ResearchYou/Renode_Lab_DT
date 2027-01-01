# Included by run.resc (Renode's IronPython). Every frame on the switch with Renode's time, a STAMP
# line for each 100 ms passed, and END when the script calls sg_end() after the run.
from Antmicro.Renode.Core import EmulationManager

sg_emulation = EmulationManager.Instance.CurrentEmulation
sg_log = open("@LOG@", "w")
sg_next = [100000]


def sg_now():
    return int(round(sg_emulation.MasterTimeSource.ElapsedVirtualTime.TotalSeconds * 1000000))


def sg_stamp(now):
    while sg_next[0] <= now:
        sg_log.write("STAMP %d\n" % sg_next[0])
        sg_next[0] += 100000


def sg_frame(*args):
    frame = args[-1]
    data = frame.Bytes if hasattr(frame, "Bytes") else frame
    now = sg_now()
    sg_stamp(now)
    sg_log.write("%d len=%d %s\n" % (now, len(data), "".join("%02x" % b for b in data)))


def sg_end():
    now = sg_now()
    sg_stamp(now)
    sg_log.write("END %d\n" % now)
    sg_log.close()


for sg_switch in [e for e in sg_emulation.ExternalsManager.Externals if e.GetType().Name == "Switch"]:
    sg_switch.FrameProcessed += sg_frame
