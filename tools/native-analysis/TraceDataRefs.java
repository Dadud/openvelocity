// Offline diagnostic: Ghidra's recorded references are not a complete alias analysis.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.symbol.Reference;

public class TraceDataRefs extends GhidraScript {
    @Override protected void run() throws Exception {
        for (String input : getScriptArgs()) {
            Address target = toAddr(Long.parseUnsignedLong(input.replaceFirst("^0x", ""), 16));
            int count = 0;
            var refs = currentProgram.getReferenceManager().getReferencesTo(target);
            while (refs.hasNext() && !monitor.isCancelled()) {
                Reference ref = refs.next();
                var from = ref.getFromAddress();
                var fn = getFunctionContaining(from);
                println("XREF\t" + target + "\t" + from + "\t" + ref.getReferenceType()
                        + "\t" + (fn == null ? "-" : fn.getEntryPoint()));
                count++;
            }
            println("TOTAL\t" + target + "\t" + count);
        }
    }
}
