# Ghidra (Jython) post-script: export the basic-block CFG of named functions as RVAs (JSON).
# args: <out.json> <func1> [func2 ...]
#@category Fuzzing
import json
from ghidra.program.model.block import BasicBlockModel
args = getScriptArgs()
out, names = args[0], args[1:]
base = currentProgram.getImageBase().getOffset()
bbm = BasicBlockModel(currentProgram)
listing = currentProgram.getListing()
res = {}
for name in names:
    fns = getGlobalFunctions(name)
    if not fns:
        print("not found: " + name); continue
    fn = fns[0]
    body = fn.getBody()
    blocks = []
    it = bbm.getCodeBlocksContaining(body, monitor)
    while it.hasNext():
        b = it.next()
        s = b.getMinAddress().getOffset() - base; e = b.getMaxAddress().getOffset() - base
        succ = []
        di = b.getDestinations(monitor)
        while di.hasNext():
            r = di.next()
            if r.getFlowType().isCall():
                continue
            d = r.getDestinationAddress()
            if body.contains(d):
                succ.append([d.getOffset() - base, str(r.getFlowType())])
        ins = listing.getInstructions(b, True)
        n = 0; last = ""; calls = []
        while ins.hasNext():
            i = ins.next(); n += 1; last = i.getMnemonicString()
            if i.getFlowType().isCall():
                for ref in i.getReferencesFrom():
                    f2 = getFunctionAt(ref.getToAddress())
                    if f2: calls.append(f2.getName())
        blocks.append({"s": s, "e": e, "n": n, "succ": succ, "last": last, "calls": calls})
    res[name] = {"entry": fn.getEntryPoint().getOffset() - base, "blocks": blocks}
    print("%s: %d blocks" % (name, len(blocks)))
f = open(out, "w"); json.dump(res, f); f.close()
