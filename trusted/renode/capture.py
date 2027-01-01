# Included by run.resc (Renode's IronPython). Every frame on the switch with Renode's time and
# the machine that sent it (s or p), a STAMP line for each 100 ms passed, and END when the script
# calls sg_end() after the run.
from Antmicro.Renode.Core import EmulationManager

sg_emulation = EmulationManager.Instance.CurrentEmulation
sg_log = open("@LOG@", "w")
sg_next = [100000]
sg_senders = []


SG_MACS = {"02:00:00:00:00:01": "p", "02:00:00:00:00:02": "s"}


def sg_ethernet(machine):
    for getter in (lambda: machine["sysbus.ethernet"], lambda: machine["ethernet"],
                   lambda: machine.GetPeripheralByName("sysbus.ethernet")):
        try:
            found = getter()
            if found is not None:
                return found
        except Exception:
            pass
    return None


for sg_machine in sg_emulation.Machines:
    sg_eth = sg_ethernet(sg_machine)
    if sg_eth is not None:
        sg_senders.append((sg_eth, str(sg_machine)))


def sg_sender(iface):
    for sg_eth, sg_name in sg_senders:
        try:
            if sg_eth is iface or sg_eth.Equals(iface):
                return sg_name
        except Exception:
            pass
    try:
        sg_mac = iface.MAC.ToString()
    except Exception:
        sg_mac = None
    if sg_mac is not None:
        for sg_eth, sg_name in sg_senders:
            try:
                if sg_eth.MAC.ToString() == sg_mac:
                    return sg_name
            except Exception:
                pass
        if sg_mac in SG_MACS:
            return SG_MACS[sg_mac]
    return "?"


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
    who = sg_sender(args[1]) if len(args) > 2 else "?"
    sg_log.write("%d %s len=%d %s\n" % (now, who, len(data), "".join("%02x" % b for b in data)))


def sg_end():
    now = sg_now()
    sg_stamp(now)
    sg_log.write("END %d\n" % now)
    sg_log.close()


for sg_switch in [e for e in sg_emulation.ExternalsManager.Externals if e.GetType().Name == "Switch"]:
    sg_switch.FrameProcessed += sg_frame