// Compile with the same audited libfunc constraints as starknet-compile.
use std::path::Path;

use cairo_lang_compiler::CompilerConfig;
use cairo_lang_compiler::db::RootDatabase;
use cairo_lang_compiler::diagnostics::DiagnosticsReporter;
use cairo_lang_compiler::project::setup_project;
use cairo_lang_filesystem::ids::CrateInput;
use cairo_lang_lowering::optimizations::OptimizationTarget;
use cairo_lang_lowering::optimizations::config::Optimizations;
use cairo_lang_starknet::compile::compile_contract_in_prepared_db;
use cairo_lang_starknet::starknet_plugin_suite;
use cairo_lang_starknet_classes::allowed_libfuncs::LibfuncPolicy;
use cairo_lang_starknet_classes::compiler_version::current_sierra_version_id;

fn main() {
    let args: Vec<_> = std::env::args().collect();
    let mut options = Optimizations::enabled_with_default_movable_functions(Default::default());
    match args[1].as_str() {
        "default" => {}
        "on" => options = options.with_unmetered_identity_copy_elision(true),
        _ => panic!("expected default or on"),
    }
    let mut db = RootDatabase::builder()
        .with_optimizations(options)
        .detect_corelib()
        .with_default_plugin_suite(starknet_plugin_suite())
        .build()
        .unwrap();
    let version = current_sierra_version_id();
    let policy = LibfuncPolicy::resolve(Default::default()).unwrap();
    OptimizationTarget::from_allowed(|name| policy.validate(&name.into(), version).is_ok())
        .install(&mut db);
    let inputs = setup_project(&mut db, Path::new(&args[2])).unwrap();
    let config = CompilerConfig {
        diagnostics_reporter: DiagnosticsReporter::stderr().allow_warnings().with_crates(&inputs),
        ..Default::default()
    };
    let ids = CrateInput::into_crate_ids(&db, inputs);
    let class = compile_contract_in_prepared_db(&db, Some(&args[3]), ids, config).unwrap();
    class.extract_sierra_program(false).unwrap().validate_with_policy(&policy).unwrap();
    std::fs::write(&args[4], serde_json::to_string_pretty(&class).unwrap()).unwrap();
}
