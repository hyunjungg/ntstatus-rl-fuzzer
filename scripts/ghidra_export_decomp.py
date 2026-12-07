# Ghidra (Jython) post-script: decompile named functions and export each C line with the
# RVA ranges of its tokens (for line-level coverage colouring). args: <out.json> <func> [func...]
#@category Fuzzing
import json
from ghidra.app.decompiler import DecompInterface
from ghidra.app.decompiler.component import DecompilerUtils
args = getScriptArgs(); out, names = args[0], args[1:]
base = currentProgram.getImageBase().getOffset()
di = DecompInterface(); di.openProgram(currentProgram)
res = {}
for name in names:
    fns = getGlobalFunctions(name)
    if not fns: print("not found " + name); continue
    r = di.decompileFunction(fns[0], 300, monitor)
    lines = []
    for ln in DecompilerUtils.toLines(r.getCCodeMarkup()):
        txt = ""; rngs = []
        for t in ln.getAllTokens():
            txt += t.toString()
            a, b = t.getMinAddress(), t.getMaxAddress()
            if a is not None and b is not None:
                rngs.append([a.getOffset() - base, b.getOffset() - base])
        lines.append({"indent": ln.getIndent(), "text": txt, "r": rngs})
    res[name] = lines
    print("%s: %d lines" % (name, len(lines)))
f = open(out, "w"); json.dump(res, f); f.close()
