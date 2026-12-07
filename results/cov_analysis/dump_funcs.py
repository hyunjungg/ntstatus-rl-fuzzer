# Ghidra (Jython) post-script: dump every function's name and body ranges as RVAs.
#@category Fuzzing
import os
out = getScriptArgs()[0] if getScriptArgs() else "/tmp/funcs.csv"
base = currentProgram.getImageBase().getOffset()
fm = currentProgram.getFunctionManager()
f = open(out, "w")
for fn in fm.getFunctions(True):
    for rng in fn.getBody():
        f.write("%s,%x,%x\n" % (fn.getName(), rng.getMinAddress().getOffset() - base, rng.getMaxAddress().getOffset() - base))
f.close()
print("dumped functions to %s" % out)
