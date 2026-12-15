//! Decode the Sierra embedded in the emitted contract, without recompiling it.
use cairo_lang_starknet_classes::contract_class::ContractClass;

fn main() {
    let bytes = std::fs::read(std::env::args().nth(1).expect("contract class path")).unwrap();
    let class: ContractClass = serde_json::from_slice(&bytes).unwrap();
    let extracted = class.extract_sierra_program(false).unwrap();
    serde_json::to_writer(std::io::stdout(), &extracted.program).unwrap();
}
