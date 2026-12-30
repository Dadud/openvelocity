// Retry previously failed functions in the PC/Xbox base lab project, without saving changes.
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileOptions;
import ghidra.app.script.GhidraScript;
import java.nio.file.Files;
import java.nio.file.Path;

public class RetryBaseFunctions extends GhidraScript {
    @Override protected void run() throws Exception {
        var args = getScriptArgs();
        Path output = Path.of(args[0]);
        Files.createDirectories(output);
        try (var log = Files.newBufferedWriter(output.resolve("retry.tsv"))) {
            log.write("entry\tstatus\tdiagnostic\n");
            var d = new DecompInterface();
            try {
                if (!d.openProgram(currentProgram)) throw new IllegalStateException(d.getLastMessage());
                var limits = new DecompileOptions();
                limits.setMaxJumpTableEntries(16);
                d.setOptions(limits);
                d.toggleJumpLoads(false);
                for (int i = 1; i < args.length; i++) {
                    var pc = toAddr(Long.decode(args[i]));
                    var f = getFunctionAt(pc);
                    if (f == null) throw new IllegalArgumentException("no baseline function at " + pc);
                    var r = d.decompileFunction(f, 25, monitor);
                    var text = r.getDecompiledFunction();
                    var ok = r.decompileCompleted() && text != null;
                    var message = r.getErrorMessage().replaceAll("[\\t\\r\\n]+", " ");
                    if (ok) Files.writeString(output.resolve(pc.toString().replace(':','_') + ".c"), text.getC());
                    log.write(pc + "\t" + (ok ? "ok" : "failed") + "\t" + message + "\n");
                    log.flush();
                    println("BASE_RETRY " + pc + " " + (ok ? "ok" : "failed"));
                }
            } finally { d.dispose(); }
        }
    }
}
