// Export private local pseudocode and an explicit status row per discovered function.
import java.nio.file.*;
import java.io.*;
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;

public class ExportRace extends GhidraScript {
    @Override protected void run() throws Exception {
        Path dir = Paths.get(getScriptArgs()[0]);
        Files.createDirectories(dir);
        DecompInterface dec = new DecompInterface();
        try {
            dec.toggleCCode(true);
            dec.toggleSyntaxTree(false);
            if (!dec.openProgram(currentProgram)) throw new IOException(dec.getLastMessage());
            int ok = 0, failed = 0;
            try (BufferedWriter index = Files.newBufferedWriter(dir.resolve("functions.tsv"));
                 BufferedWriter dump = Files.newBufferedWriter(dir.resolve("pseudocode.c"))) {
                index.write("offset\tname\tstatus\tbody_address_count\tdiagnostic\n");
                FunctionIterator it = currentProgram.getFunctionManager().getFunctions(true);
                while (it.hasNext() && !monitor.isCancelled()) {
                    Function f = it.next();
                    DecompileResults ret = dec.decompileFunction(f, 8, monitor);
                    boolean recovered = ret.decompileCompleted() && ret.getDecompiledFunction() != null;
                    String error = recovered ? "" : String.valueOf(ret.getErrorMessage()).replaceAll("[\\r\\n\\t]+", " ");
                    index.write(f.getEntryPoint() + "\t" + f.getName() + "\t" + (recovered ? "ok" : "failed") + "\t" + f.getBody().getNumAddresses() + "\t" + error + "\n");
                    if (recovered) {
                        ++ok;
                        dump.write("\n/* file-relative " + f.getEntryPoint() + " */\n" + ret.getDecompiledFunction().getC());
                    } else ++failed;
                    if ((ok + failed) % 100 == 0) { index.flush(); dump.flush(); println("EXPORTED " + (ok + failed)); }
                }
                println("RESULT ok=" + ok + " failed=" + failed + " discovered=" + currentProgram.getFunctionManager().getFunctionCount() + " cancelled=" + monitor.isCancelled());
            }
        } finally { dec.dispose(); }
    }
}
