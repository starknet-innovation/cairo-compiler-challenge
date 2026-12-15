// Inserted after compilation in rounds/flow/signature.rs by link_audit.py.
use cairo_lang_runner::{SierraCasmRunner, initialize_vm, casm_run};
use cairo_lang_sierra_to_casm::metadata::MetadataComputationConfig;
use cairo_lang_runnable_utils::builder::RunnableBuilder;
use std::collections::BTreeMap;
let metadata = || Some(MetadataComputationConfig {
    function_set_costs: compiled.metadata.function_set_costs.clone(),
    linear_gas_solver: true,
    linear_ap_change_solver: true,
    skip_non_linear_solver_comparisons: false,
    compute_runtime_costs: false,
});
let program = &compiled.sierra_program.program;
let runner = SierraCasmRunner::new(program.clone(), metadata(), compiled.metadata.contracts_info.clone(), None).unwrap();
let builder = RunnableBuilder::new(program.clone(), metadata()).unwrap();
let mut starts = BTreeMap::new();
for f in &program.funcs {
    let start = builder.casm_program().debug_info.sierra_statement_info[f.entry_point.0].start_offset;
    starts.insert(start, f.id.to_string());
}
for (name, t) in &compiled.metadata.named_tests {
    if !name.contains("validate_blake2s_invoke") && !name.contains("verify_blake2s_message_") {continue;}
    let f = runner.find_function_by_name(name).unwrap();
    let (mut hp, ctx) = runner.prepare_starknet_context(f, vec![], t.available_gas, Default::default()).unwrap();
    let data = casm_run::run_function(ctx.bytecode.iter(), ctx.builtins,
        |vm| initialize_vm(vm, ctx.bytecode.len()), &mut hp, ctx.hints_dict).unwrap();
    let header = data.relocated_trace.last().unwrap().pc;
    let mut frames = Vec::new();
    let mut histogram = BTreeMap::<&String, usize>::new();
    let mut pcs = BTreeMap::<usize, usize>::new();
    let mut counts = [0usize;4];
    let cell = |idx: usize| u128::try_from(data.memory[idx].unwrap()).unwrap();
    for entry in &data.relocated_trace {
        if entry.pc <= header {continue;}
        let pc = entry.pc - header - 1;
        *histogram.entry(starts.range(..=pc).next_back().unwrap().1).or_default() += 1;
        let instr = cell(entry.pc);
        let ext = (instr >> 63) as usize;
        counts[ext] += 1;
        if ext != 2 {continue;}
        *pcs.entry(pc).or_default() += 1;
        let flags = (instr >> 48) & 0x7fff;
        let read = |pos: usize, fp: bool| {
            let offset = ((instr >> (16*pos)) & 65535) as isize - 32768;
            usize::try_from(cell((if fp {entry.fp} else {entry.ap}).checked_add_signed(offset).unwrap())).unwrap()
        };
        assert_eq!(read(0, flags & 1 != 0), 64);
        let iv = read(1, flags & 2 != 0);
        let mode = (flags >> 2) & 7;
        assert!(mode==2 || mode==4);
        let msg = read(2, mode==2);
        for (j, value) in [0x6b08e647,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19].into_iter().enumerate(){
            assert_eq!(cell(iv+j), value);
        }
        for j in 0..16 {frames.extend_from_slice(&u32::try_from(cell(msg+j)).unwrap().to_le_bytes());}
        let out = usize::try_from(cell(entry.ap)).unwrap();
        for j in 0..8 {frames.extend_from_slice(&u32::try_from(cell(out+j)).unwrap().to_le_bytes());}
    }
    let short = name.rsplit("::").next().unwrap();
    std::fs::write(format!("{}/{}.bin",args[5],short), frames).unwrap();
    let report = serde_json::json!({"counts":counts,"functions":histogram,"pcs":pcs});
    std::fs::write(format!("{}/{}.json",args[5],short), report.to_string()).unwrap();
}
