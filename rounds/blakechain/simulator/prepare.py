"""Generate an isolated, test-only execution client. Leaves the Cargo registry and live VM intact."""
import hashlib
import json
from pathlib import Path
import sys
import tarfile

def prepare(archive, root):
    if hashlib.sha256(archive.read_bytes()).hexdigest()!='48f446081a0d89517067597db438c04d1a97b58c77f26d665dca55f63e3635df':
        raise ValueError('expected cairo-vm 4.0.0 from the pinned Cargo.lock')
    root.mkdir()
    with tarfile.open(archive) as t:
        t.extractall(root,filter='data')
    vm=root/'cairo-vm-4.0.0'
    def edit(file,before,after):
        p=vm/'src'/file
        src=p.read_text()
        if src.count(before)!=1: raise ValueError(before)
        p.write_text(src.replace(before,after))
    edit('types/instruction.rs','    BlakeFinalize,','    BlakeFinalize,\n    BlakeChain,')
    edit('vm/runners/builtin_runner/range_check.rs','((digit >> (i * INNER_RC_BOUND_SHIFT)) & INNER_RC_BOUND_MASK)','(digit >> (i * INNER_RC_BOUND_SHIFT)) & INNER_RC_BOUND_MASK')
    dec='vm/decoding/decoder.rs'
    edit(dec,'3 => OpcodeExtension::QM31Operation,','3 => OpcodeExtension::QM31Operation,\n        4 => OpcodeExtension::BlakeChain,')
    edit(dec,'    let qm31_operation_flags_valid', '''    if opcode_extension == OpcodeExtension::BlakeChain && (!blake_flags_valid || ap_update_num != 2) {
        return Err(VirtualMachineError::InvalidBlake2sFlags(flags & 0x7FFF));
    }
    let qm31_operation_flags_valid''')
    edit(dec,'OpcodeExtension::Blake | OpcodeExtension::BlakeFinalize,',
         'OpcodeExtension::Blake | OpcodeExtension::BlakeFinalize | OpcodeExtension::BlakeChain,')
    edit('vm/vm_core.rs','        self.update_registers(instruction, &operands)?;', '''        if instruction.opcode_extension == OpcodeExtension::BlakeChain {
            self.simulate_chain(&operands_addresses)?;
        }
        self.update_registers(instruction, &operands)?;''')
    marker='    fn decode_current_instruction('
    edit('vm/vm_core.rs',marker,Path(__file__).with_name('chain.rs').read_text()+'\n'+marker)
    (root/'patch.toml').write_text('[patch.crates-io]\ncairo-vm = { path = '+json.dumps(str(vm.resolve()))+' }\n')

if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))
