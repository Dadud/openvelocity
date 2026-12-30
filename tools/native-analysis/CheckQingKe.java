import ghidra.app.script.GhidraScript;
import ghidra.program.model.pcode.PcodeOp;

public class CheckQingKe extends GhidraScript {
    @Override protected void run() throws Exception {
        String[] names = {"lbu", "lhu", "sb", "sh", "lbusp", "lhusp", "sbsp", "shsp"};
        int[] widths = {1,2,1,2,1,2,1,2};
        var start = currentProgram.getMinAddress();
        for (int i = 0; i < names.length; i++) {
            var address = start.add(i * 2);
            disassemble(address);
            var ins = getInstructionAt(address);
            if (ins == null || !ins.getMnemonicString().equalsIgnoreCase("qk.c." + names[i]))
                throw new IllegalStateException("bad mnemonic at " + address + ": " + ins);
            int op = names[i].startsWith("l") ? PcodeOp.LOAD : PcodeOp.STORE;
            boolean correct = false;
            for (var p : ins.getPcode()) {
                if (p.getOpcode() == op && (op == PcodeOp.LOAD ? p.getOutput().getSize() : p.getInput(2).getSize()) == widths[i]) correct = true;
            }
            if (!correct) throw new IllegalStateException("bad memory width at " + address);
            println("VECTOR " + ins);
        }
        println("VERIFIED 8 QingKe instructions and p-code widths");
    }
}
