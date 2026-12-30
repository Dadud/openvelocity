// Seed Thumb analysis of the verified ARM container slice, not a flash/write tool.
import ghidra.app.script.GhidraScript;
import java.math.BigInteger;

public class SeedBaseArm extends GhidraScript {
    @Override protected void run() throws Exception {
        var base = currentProgram.getMinAddress();
        var tMode = currentProgram.getRegister("TMode");
        if (base.getOffset() != 0x08010000 || tMode == null ||
                currentProgram.getMemory().getInt(base.add(4)) != 0x08022c69)
            throw new IllegalArgumentException("unexpected ARM image or load address");
        currentProgram.getProgramContext().setValue(tMode, base, currentProgram.getMaxAddress(), BigInteger.ONE);
        for (String entry : getScriptArgs()) {
            var at = toAddr(Long.decode(entry));
            disassemble(at);
            if (getInstructionAt(at) == null) throw new IllegalArgumentException("no Thumb instruction at " + at);
            if (getFunctionAt(at) == null) createFunction(at, null);
            currentProgram.getSymbolTable().addExternalEntryPoint(at);
            println("THUMB_SEED " + at);
        }
    }
}
