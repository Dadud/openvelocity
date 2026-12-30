// Seed Thumb analysis of an archived ARM component image imported at its verified base,
// including every handler in the first 48 vectors that points into the image.
// Args: reset address (with Thumb bit), initial stack pointer. Offline only.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import java.math.BigInteger;

public class SeedArmImage extends GhidraScript {
    @Override protected void run() throws Exception {
        var args = getScriptArgs();
        if (args.length != 2) throw new IllegalArgumentException("usage: reset sp");
        var base = currentProgram.getMinAddress();
        long reset = Long.decode(args[0]);
        long sp = Long.decode(args[1]);
        if (base.getOffset() < 0x08000000L || base.getOffset() >= 0x08100000L)
            throw new IllegalArgumentException("unexpected import base");
        if (Long.decode(args[1]) == 0)
            throw new IllegalArgumentException("missing stack pointer");
        if ((reset & 1) == 0) throw new IllegalArgumentException("reset must carry the Thumb bit");
        var memory = currentProgram.getMemory();
        if (memory.getInt(base) != (int) sp)
            throw new IllegalArgumentException("vector[0] stack pointer mismatch");
        if (memory.getInt(base.add(4)) != (int) reset)
            throw new IllegalArgumentException("vector[1] reset mismatch");
        var tMode = currentProgram.getRegister("TMode");
        if (tMode == null) throw new IllegalArgumentException("no TMode register");
        currentProgram.getProgramContext().setValue(tMode, base, currentProgram.getMaxAddress(), BigInteger.ONE);
        var entry = toAddr(reset & ~1L);
        disassemble(entry);
        if (getInstructionAt(entry) == null) throw new IllegalArgumentException("no Thumb instruction at reset");
        if (getFunctionAt(entry) == null) createFunction(entry, "reset_handler");
        currentProgram.getSymbolTable().addExternalEntryPoint(entry);
        int handlers = 0;
        for (int i = 2; i < 48; i++) {
            long vector = memory.getInt(base.add(4L * i)) & 0xffffffffL;
            if ((vector & 1) == 0 || !memory.contains(toAddr(vector & ~1L))) continue;
            var handler = toAddr(vector & ~1L);
            disassemble(handler);
            if (getInstructionAt(handler) != null && getFunctionAt(handler) == null) {
                createFunction(handler, "vector_" + i);
                handlers++;
            }
        }
        println("ARM_IMAGE_SEEDED " + entry + " handlers " + handlers);
    }
}
