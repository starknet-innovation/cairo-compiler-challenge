//! Check actual VM division witnesses on a full unmodified account test program.
use std::collections::BTreeMap;
use std::path::Path;

use cairo_lang_casm::hints::{CoreHint, CoreHintBase, Hint};
use cairo_lang_casm::operand::{CellRef, Register, ResOperand};
use cairo_lang_compiler::db::RootDatabase;
use cairo_lang_compiler::diagnostics::DiagnosticsReporter;
use cairo_lang_compiler::project::setup_project;
use cairo_lang_filesystem::cfg::{Cfg, CfgSet};
use cairo_lang_runnable_utils::builder::RunnableBuilder;
use cairo_lang_runner::{RunResultValue, SierraCasmRunner, casm_run, initialize_vm};
use cairo_lang_sierra::program::Statement;
use cairo_lang_sierra_generator::replace_ids::replace_sierra_ids_in_program;
use cairo_lang_sierra_to_casm::metadata::MetadataComputationConfig;
use cairo_lang_starknet::starknet_plugin_suite;
use cairo_lang_test_plugin::{TestsCompilationConfig, compile_test_prepared_db, test_plugin_suite};
use serde_json::json;

fn main() {
    let args: Vec<_> = std::env::args().collect();
    let flags = [Cfg::name("test"), Cfg::kv("target", "test")];
    let mut db = RootDatabase::builder()
        .detect_corelib()
        .with_cfg(CfgSet::from_iter(flags))
        .with_default_plugin_suite(test_plugin_suite())
        .with_default_plugin_suite(starknet_plugin_suite())
        .build()
        .unwrap();
    let inputs = setup_project(&mut db, Path::new(&args[1])).unwrap();
    let c = compile_test_prepared_db(
        &db,
        TestsCompilationConfig {
            starknet: true,
            contract_declarations: None,
            contract_crate_ids: None,
            executable_crate_ids: None,
            add_statements_functions: false,
            add_statements_code_locations: false,
            add_functions_debug_info: false,
            add_type_names: false,
            replace_ids: false,
        },
        inputs.clone(),
        DiagnosticsReporter::stderr()
            .with_crates(&inputs)
            .allow_warnings(),
    )
    .unwrap();
    let meta = || {
        Some(MetadataComputationConfig {
            function_set_costs: c.metadata.function_set_costs.clone(),
            linear_gas_solver: true,
            linear_ap_change_solver: true,
            skip_non_linear_solver_comparisons: false,
            compute_runtime_costs: false,
        })
    };
    let program = &c.sierra_program.program;
    let named = replace_sierra_ids_in_program(&db, program);
    let runner = SierraCasmRunner::new(
        program.clone(),
        meta(),
        c.metadata.contracts_info.clone(),
        None,
    )
    .unwrap();
    let builder = RunnableBuilder::new(program.clone(), meta()).unwrap();
    let casm = builder.casm_program();
    let debug = &casm.debug_info.sierra_statement_info;
    let mut sites = BTreeMap::new();
    let mut checks = BTreeMap::new();
    for (idx, f) in named.funcs.iter().enumerate() {
        let fname = f.id.to_string();
        if !fname.starts_with("pqbench_ntt::") {
            continue;
        }
        let end = named
            .funcs
            .get(idx + 1)
            .map_or(named.statements.len(), |g| g.entry_point.0);
        for i in f.entry_point.0..end {
            let Statement::Invocation(inv) = &named.statements[i] else {
                continue;
            };
            let lib = inv.libfunc_id.to_string();
            if lib != "u128_safe_divmod" && !lib.starts_with("bounded_int_div_rem<") {
                continue;
            }
            let start = &debug[i];
            let stop = debug.get(i + 1).unwrap().instruction_idx;
            let instructions = &casm.instructions[start.instruction_idx..stop];
            let mut pc = start.start_offset;
            for ins in instructions {
                for hint in &ins.hints {
                    if let Hint::Core(CoreHintBase::Core(CoreHint::DivMod {
                        lhs,
                        rhs,
                        quotient,
                        remainder,
                    })) = hint
                    {
                        assert!(checks.insert(pc, (lhs, rhs, quotient, remainder)).is_none());
                        sites.insert(pc,json!({"sierra":lib,"func":fname,"instructions":instructions.iter().map(ToString::to_string).collect::<Vec<_>>()}));
                    }
                }
                pc += ins.body.op_size();
            }
            assert_eq!(pc, start.end_offset);
        }
    }
    let mut result = BTreeMap::new();
    for (name, t) in &c.metadata.named_tests {
        if !name.starts_with("probe::full_") {
            continue;
        }
        let f = runner.find_function_by_name(name).unwrap();
        let run = runner
            .run_function_with_starknet_context(f, vec![], t.available_gas, Default::default())
            .unwrap();
        assert!(matches!(run.value, RunResultValue::Success(_)));
        let (mut hp, ctx) = runner
            .prepare_starknet_context(f, vec![], t.available_gas, Default::default())
            .unwrap();
        let data = casm_run::run_function(
            ctx.bytecode.iter(),
            ctx.builtins,
            |vm| initialize_vm(vm, ctx.bytecode.len()),
            &mut hp,
            ctx.hints_dict,
        )
        .unwrap();
        let offset = data.relocated_trace.last().unwrap().pc + 1;
        let mut rows = Vec::new();
        for e in &data.relocated_trace {
            let Some(pc) = e.pc.checked_sub(offset) else {
                continue;
            };
            let Some(&(lhs, rhs, q, r)) = checks.get(&pc) else {
                continue;
            };
            let read = |c: &CellRef| {
                let addr = match c.register {
                    Register::AP => e.ap,
                    Register::FP => e.fp,
                }
                .checked_add_signed(c.offset.into())
                .unwrap();
                u128::try_from(data.memory[addr].unwrap()).unwrap()
            };
            let arg = |v: &ResOperand| match v {
                ResOperand::Deref(c) => read(c),
                ResOperand::Immediate(i) => u128::try_from(&i.value).unwrap(),
                _ => panic!("Unexpected division operand"),
            };
            let (x, d) = (arg(lhs), arg(rhs));
            if d != 12289 {
                continue;
            }
            assert_eq!((read(q), read(r)), (x / d, x % d));
            rows.push(json!([
                pc,
                x.to_string(),
                read(q).to_string(),
                read(r).to_string()
            ]));
        }
        result.insert(
            name,
            json!({"steps":run.used_resources.basic_resources.n_steps,"witnesses":rows}),
        );
    }
    println!("{}", json!({"sites":sites,"tests":result}));
}
