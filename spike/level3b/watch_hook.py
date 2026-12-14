# yk-05 Q5: hook body. The snippet text is a plain monitor command, so this
# call and its report are tried as a command there.
def wwatch(self, addr):
    print("WATCH {:08x} new={:08x}".format(addr, addr))
