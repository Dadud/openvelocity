// Offline, PC/Xbox standard rim 1.02 only. Addresses are linked at 0x8000.
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashSet;
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.symbol.RefType;
import ghidra.program.model.symbol.SourceType;

public class RecoverRimSampler extends GhidraScript {
    @Override protected void run() throws Exception {
        var start = toAddr(0x1304a);
        var limit = toAddr(0x134ba);
        var table = toAddr(0x1245c);
        var dispatch = toAddr(0x1331c);
        var body = new AddressSet();
        if (currentProgram.getMinAddress().getOffset() != 0x8000 ||
            currentProgram.getMemory().getInt(table) != 0x1331e ||
            currentProgram.getMemory().getInt(table.add(44)) != 0x1347e)
            throw new IllegalArgumentException("unexpected rim image layout");
        for (var at = start; at.compareTo(limit) < 0;) {
            if (getInstructionAt(at) == null) disassemble(at);
            var instruction = getInstructionAt(at);
            if (instruction == null || instruction.getMaxAddress().compareTo(limit) >= 0)
                throw new IllegalStateException("missing sampler instruction at " + at);
            body.add(at, instruction.getMaxAddress());
            at = instruction.getMaxAddress().next();
        }
        var destinations = new HashSet<Long>();
        for (int i = 0; i < 12; i++) {
            long value = Integer.toUnsignedLong(currentProgram.getMemory().getInt(table.add(4L*i)));
            var target = toAddr(value);
            if (!body.contains(target) || getInstructionAt(target) == null)
                throw new IllegalStateException("invalid selector destination " + target);
            if (destinations.add(value)) currentProgram.getReferenceManager().addMemoryReference(
                dispatch, target, RefType.COMPUTED_JUMP, SourceType.USER_DEFINED, 0);
        }
        var function = getFunctionAt(start);
        if (function == null) function = createFunction(start, "rim_sample_candidate");
        if (function == null) throw new IllegalStateException("could not create sampler");
        function.setBody(body);
        var dec = new DecompInterface();
        try {
            if (!dec.openProgram(currentProgram)) throw new IllegalStateException(dec.getLastMessage());
            var res = dec.decompileFunction(function, 30, monitor);
            if (!res.decompileCompleted() || res.getDecompiledFunction() == null)
                throw new IllegalStateException(res.getErrorMessage());
            Files.writeString(Path.of(getScriptArgs()[0]), res.getDecompiledFunction().getC());
            println("SAMPLER_OK body_bytes=" + body.getNumAddresses() + " unique_targets=" + destinations.size());
        } finally { dec.dispose(); }
    }
}
