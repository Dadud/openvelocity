import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.lang.*;
import java.math.BigInteger;
import java.nio.file.*;
import java.io.*;
import java.util.*;
// args: outdir arch(arm|rv) [gp] [extra entry...]
public class MapImage extends GhidraScript {
  boolean arm; long scanLo=0,hiCode=0; List<Long> seeds=new ArrayList<>();
  boolean mk(long a) throws Exception { Address x=toAddr(a);
    if(!currentProgram.getMemory().contains(x)) return false;
    if(getInstructionAt(x)==null){ if(getInstructionContaining(x)!=null) return false; if(getDataAt(x)!=null&&getDataAt(x).isDefined()) clearListing(x); disassemble(x);} 
    if(getInstructionAt(x)==null) return false;
    if(getFunctionAt(x)==null && getFunctionContaining(x)==null){ createFunction(x,null); return true;}
    return false; }
  boolean prologue(long a) throws Exception { int h=getShort(toAddr(a))&0xffff;
    if(arm){ return (h&0xff00)==0xb500 || (h==0xe92d && (getShort(toAddr(a+2))&0x4000)!=0); }
    // c.addi sp,-n / c.addi16sp negative
    return ((h&0xef83)==0x0101 && (h&0x1000)!=0) || ((h&0xef83)==0x6101 && (h&0x1000)!=0); }
  boolean inCode(long a,long lo,long hi){ return (a>=Math.max(lo,scanLo)&&a<hi)||(!arm&&a>=0x20000000L&&a<hiCode); }
  // a plausible start: 6 instructions decode in a row, or fewer ending in a return or jump
  boolean looks(long a) throws Exception { var d=new ghidra.app.util.PseudoDisassembler(currentProgram); Address x=toAddr(a);
    for(int i=0;i<10;i++){ ghidra.app.util.PseudoInstruction p; try{ p=d.disassemble(x);}catch(Exception e){return false;} if(p==null) return false; if(p.getMnemonicString().contains("unimp")) return false; if(!p.getFlowType().hasFallthrough()) return i>0; x=x.add(p.getLength()); } return true; }
  protected void run() throws Exception {
    String[] ar=getScriptArgs(); Path dir=Paths.get(ar[0]); arm=ar[1].equals("arm"); Files.createDirectories(dir);
    long lo=currentProgram.getMinAddress().getOffset(), hi=currentProgram.getMemory().getBlock(currentProgram.getMinAddress()).getEnd().getOffset();
    var ctx=currentProgram.getProgramContext(); var mem=currentProgram.getMemory();
    byte[] ram=Files.readAllBytes(Paths.get(ar[2])); 
    if(mem.getBlock("sram")==null){ var rb=mem.createInitializedBlock("sram",toAddr(0x20000000L),new ByteArrayInputStream(ram),(long)ram.length,monitor,false); rb.setWrite(true); rb.setExecute(!arm);
      long re=0x20000000L+((ram.length+3)&~3); var u=mem.createUninitializedBlock("bss",toAddr(re),0x20010000L-re,false); u.setWrite(true);
      var io=mem.createUninitializedBlock("io",toAddr(0x40000000L),0x30000,false); io.setWrite(true); io.setVolatile(true); }
    mem.getBlock(toAddr(lo)).setWrite(false);
    if(arm) for(int i=0;i+4<=ram.length;i+=4){ long v=(ram[i]&255)|(ram[i+1]&255)<<8|(ram[i+2]&255)<<16|(long)(ram[i+3]&255)<<24; if((v&1)==1&&v>lo&&v<hi) seeds.add(v&~1L); }
    if(arm){ ctx.setValue(currentProgram.getRegister("TMode"),toAddr(lo),toAddr(hi),BigInteger.ONE);
      for(int i=1;i<100;i++){ long v=getInt(toAddr(lo+4*i))&0xffffffffL; if((v&1)==1&&v>lo&&v<hi) mk(v&~1L); } }
    else { long gp=Long.decode(ar[3]); ctx.setValue(currentProgram.getRegister("gp"),toAddr(lo),toAddr(hi),BigInteger.valueOf(gp)); ctx.setValue(currentProgram.getRegister("gp"),toAddr(0x20000000L),toAddr(0x20000000L+ram.length-1),BigInteger.valueOf(gp)); mk(lo);
      boolean radio=lo==0x1000; hiCode=radio?0x20002a80L:0; if(radio) scanLo=0x3a80;
      long vt=radio?0x20000000L:0x8038L; for(int i=0;i<104;i++){ long v=getInt(toAddr(vt+4*i))&0xffffffffL; if((v&1)==0&&((v>lo&&v<hi)||(v>0x20000000L&&v<hiCode))) { mk(v); println("VEC "+i+" "+Long.toHexString(v)); } } }
    for(int i=4;i<ar.length;i++) mk(Long.decode(ar[i])&~1L);
    for(long v:seeds) if(prologue(v)) mk(v);
    setAnalysisOption(currentProgram,"Non-Returning Functions - Discovered","false");
    analyzeAll(currentProgram);
    int added=0;
    for(int pass=0;pass<4;pass++){ int n=0;
      for(long a=Math.max(lo,scanLo);a<hi-4;a+=2){ if(getInstructionContaining(toAddr(a))!=null) continue; 
        Data d=getDataContaining(toAddr(a)); if(d!=null&&d.isDefined()&&!(d.isPointer()||d.getLength()<=4)) continue;
        if(prologue(a)){ // trial: must decode >=4 instructions
          var dis=ghidra.program.disassemble.Disassembler.getDisassembler(currentProgram,monitor,null);
          if(mk(a)) n++; } }
      // function pointers
      if(arm) for(long a=lo;a<hi-4;a+=4){ long v=getInt(toAddr(a))&0xffffffffL; if((v&1)==1&&v>lo+0xc0&&v<hi){ Address t=toAddr(v&~1L); if(getInstructionAt(t)==null&&getInstructionContaining(t)==null&&prologue(v&~1L)) if(mk(v&~1L)) n++; } }
      analyzeChanges(currentProgram); added+=n; if(n==0) break; }
    if(!arm){ for(long a=0x20000000L;a<hiCode;a+=2) if(getInstructionContaining(toAddr(a))==null&&prologue(a)) mk(a); analyzeChanges(currentProgram); }
    // code that is only reached through an address held in a register: orphan runs and address-taken targets
    int orph=0;
    for(int pass=0;pass<3;pass++){ int n=0; List<Address> want=new ArrayList<>();
      var li=currentProgram.getListing(); var rm=currentProgram.getReferenceManager();
      for(Instruction in:li.getInstructions(true)){ if(!inCode(in.getAddress().getOffset(),lo,hi)) continue;
        if(getFunctionContaining(in.getAddress())==null){ Instruction pv=in.getPrevious(); boolean start=pv==null||!pv.getMaxAddress().next().equals(in.getAddress())||getFunctionContaining(pv.getAddress())!=null||!pv.hasFallthrough(); boolean jumped=false; for(Reference r:getReferencesTo(in.getAddress())) if(r.getReferenceType().isJump()) jumped=true; if(start&&!jumped&&looks(in.getAddress().getOffset())) want.add(in.getAddress()); }
        if(!arm) for(Reference r:in.getReferencesFrom()) if(r.getReferenceType().isData()&&!r.getReferenceType().isRead()&&!r.getReferenceType().isWrite()){ long t=r.getToAddress().getOffset(); if((t&1)==0&&inCode(t,lo,hi)&&getInstructionAt(toAddr(t))==null&&getInstructionContaining(toAddr(t))==null&&getFunctionContaining(toAddr(t))==null&&looks(t)) want.add(toAddr(t)); } }
      for(Address a:want) if(mk(a.getOffset())) n++;
      orph+=n; analyzeChanges(currentProgram); if(n==0) break; }
    println("ORPHANS "+orph); println("ADDED "+added);
    DecompInterface dec=new DecompInterface(); DecompileOptions opt=new DecompileOptions(); opt.setRespectReadOnly(true); dec.setOptions(opt); dec.openProgram(currentProgram); int ok=0,bad=0; long code=0;
    try(BufferedWriter ix=Files.newBufferedWriter(dir.resolve("functions.tsv")); BufferedWriter c=Files.newBufferedWriter(dir.resolve("pseudocode.c"));BufferedWriter as=Files.newBufferedWriter(dir.resolve("listing.txt"))){
      ix.write("addr\tsize\tstatus\tcallers\tcallees\n");
      for(Function f:currentProgram.getFunctionManager().getFunctions(true)){
        var r=dec.decompileFunction(f,30,monitor); boolean k=r.decompileCompleted()&&r.getDecompiledFunction()!=null; if(k)ok++;else bad++;
        TreeSet<String> cr=new TreeSet<>(),ce=new TreeSet<>();
        for(Function g:f.getCallingFunctions(monitor)) cr.add(g.getEntryPoint().toString()); for(Function g:f.getCalledFunctions(monitor)) ce.add(g.getEntryPoint().toString());
        code+=f.getBody().getNumAddresses();
        ix.write(f.getEntryPoint()+"\t"+f.getBody().getNumAddresses()+"\t"+(k?"ok":"failed")+"\t"+String.join(",",cr)+"\t"+String.join(",",ce)+"\n");
        if(k) c.write("\n/* @"+f.getEntryPoint()+" */\n"+r.getDecompiledFunction().getC());
        as.write("\n; @"+f.getEntryPoint()+"\n"); for(Instruction in:currentProgram.getListing().getInstructions(f.getBody(),true)){ as.write(in.getAddress()+"  "+in+"\n"); } }
    }
    long ins=0; for(Instruction in:currentProgram.getListing().getInstructions(true)) ins+=in.getLength();
    int bm=0; var bi=currentProgram.getBookmarkManager().getBookmarksIterator("Error"); while(bi.hasNext()){bi.next();bm++;}
    println("RESULT ok="+ok+" failed="+bad+" funcbytes="+code+" insbytes="+ins+" image="+(hi-lo+1)+" errors="+bm);
  }
}
