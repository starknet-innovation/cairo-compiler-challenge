// Cross-check the compiled class hashes emitted by starknet.js with Cairo's Rust implementation.
use cairo_lang_starknet_classes::casm_contract_class::CasmContractClass;

fn main() {
    for path in std::env::args().skip(1) {
        let data = std::fs::read(&path).expect("read compiled contract");
        let class: CasmContractClass =
            serde_json::from_slice(&data).expect("parse compiled contract");
        println!(
            "{:#x} {:#x}",
            class.compiled_class_hash(),
            class.legacy_compiled_class_hash(),
        );
    }
}
