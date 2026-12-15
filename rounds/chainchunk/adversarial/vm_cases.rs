//! Run unmodified CASM chunks with deliberately forged DivMod outputs.
use cairo_vm::Felt252;
use cairo_vm::types::relocatable::{MaybeRelocatable, Relocatable};
use cairo_vm::vm::errors::{memory_errors::MemoryError, vm_errors::VirtualMachineError};
use cairo_vm::vm::runners::builtin_runner::RangeCheckBuiltinRunner;
use cairo_vm::vm::vm_core::VirtualMachine;
use serde_json::{Value, json};
use std::collections::BTreeMap;

const IV: [u32; 8] = [
    0x6b08e647, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
];

fn idx(x: &Value) -> usize {
    x.as_u64().unwrap().try_into().unwrap()
}
fn field(x: &Value) -> Felt252 {
    Felt252::from_hex(x.as_str().unwrap()).unwrap()
}
fn cell(ap: Relocatable, binding: &Value) -> Relocatable {
    assert_eq!(binding["register"], "AP");
    let offset = binding["offset"].as_i64().unwrap();
    (ap + i32::try_from(offset).unwrap()).unwrap()
}
fn check_words(vm: &VirtualMachine, base: Relocatable, words: &Value) {
    for (offset, x) in words.as_array().unwrap().iter().enumerate() {
        let got = *vm.get_integer((base + offset).unwrap()).unwrap();
        assert_eq!(got, Felt252::from(x.as_u64().unwrap()));
    }
}

fn execute(
    program: &[MaybeRelocatable],
    hints: &BTreeMap<usize, &Value>,
    group: &Value,
    case: &Value,
    fault: Option<&Value>,
) -> Value {
    let mut vm = VirtualMachine::default();
    let entry = vm.add_memory_segment();
    let stack = vm.add_memory_segment();
    vm.load_data(entry, program).unwrap();
    vm.set_ap(1024);
    vm.set_fp(512);
    // Immediate loads conventionally use the saved return PC as an unused op0.
    vm.insert_value((stack + 511usize).unwrap(), entry).unwrap();
    let mut rc = RangeCheckBuiltinRunner::<8>::new(None, true);
    rc.initialize_segments(&mut vm.segments);
    rc.add_validation_rule(&mut vm.segments.memory);
    let rc_base = Relocatable::from((rc.base() as isize, 0));
    vm.insert_value((stack + idx(&group["rc"])).unwrap(), rc_base)
        .unwrap();
    let iv = vm.add_memory_segment();
    vm.insert_value((stack + idx(&group["iv"])).unwrap(), iv)
        .unwrap();
    for (i, x) in IV.iter().enumerate() {
        vm.insert_value((iv + i).unwrap(), Felt252::from(*x))
            .unwrap();
    }
    for (i, address) in group["inputs"].as_array().unwrap().iter().enumerate() {
        vm.insert_value(
            (stack + idx(address)).unwrap(),
            Felt252::from(case["vals"][i].as_u64().unwrap()),
        )
        .unwrap();
    }
    let start = idx(&group["start"]);
    let positions = group["positions"].as_array().unwrap();
    let mut hashes = 0;
    let mut splits = 0;
    let mut buffer = None;
    let mut result = None;
    let mut modified = false;
    let mut prior_pc = None;
    while vm.get_pc().offset < program.len() {
        let pc = start + vm.get_pc().offset;
        assert_eq!(vm.get_pc().segment_index, entry.segment_index);
        assert!(prior_pc.is_none_or(|p| p < pc));
        prior_pc = Some(pc);
        let ap = vm.get_ap();
        let mut digest = None;
        if let Some(hint) = hints.get(&pc) {
            if let Some(alloc) = hint.get("AllocConstantSize") {
                let ptr = vm.add_memory_segment();
                vm.insert_value(cell(ap, &alloc["dst"]), ptr).unwrap();
                match alloc["size"]["Immediate"].as_str().unwrap() {
                    "0x10" => buffer = Some(ptr),
                    "0x8" => {
                        check_words(&vm, buffer.take().unwrap(), &case["rows"][hashes]["msg"]);
                        digest = Some(ptr);
                    }
                    "0x5" => result = Some(ptr),
                    _ => panic!("unexpected allocation"),
                }
            } else {
                let hint = &hint["DivMod"];
                let lhs = *vm.get_integer(cell(ap, &hint["lhs"]["Deref"])).unwrap();
                let x = case["rows"][splits / 3]["x"][splits % 3].as_u64().unwrap();
                assert_eq!(lhs, Felt252::from(x));
                let m = [1u64 << 25, 135, 128][splits % 3];
                assert_eq!(field(&hint["rhs"]["Immediate"]), Felt252::from(m));
                let (q, r) = match fault {
                    Some(bad) if idx(&bad["pc"]) == pc => {
                        assert!(!modified);
                        modified = true;
                        (field(&bad["q"]), field(&bad["r"]))
                    }
                    _ => (Felt252::from(x / m), Felt252::from(x % m)),
                };
                vm.insert_value(cell(ap, &hint["quotient"]), q).unwrap();
                vm.insert_value(cell(ap, &hint["remainder"]), r).unwrap();
                splits += 1;
            }
        }
        if let Err(err) = vm.step_instruction() {
            let bad = fault.unwrap_or_else(|| panic!("unexpected error at {pc}: {err:?}"));
            assert!(modified);
            let offset = idx(&bad["offset"]);
            assert_eq!(pc, idx(&bad["pc"]) + offset, "{err:?}");
            let reason = match (offset, err) {
                (7, VirtualMachineError::DiffAssertValues(_)) => "identity",
                (
                    0 | 1 | 4,
                    VirtualMachineError::Memory(MemoryError::RangeCheckNumOutOfBounds(_)),
                ) => "range_check",
                (_, err) => panic!("unexpected failure at {pc}: {err:?}"),
            };
            return json!({"n":positions.len(),"kind":bad["name"],"hint_pc":bad["pc"],"failed_pc":pc,"reason":reason});
        }
        if let Some(ptr) = digest {
            check_words(&vm, ptr, &case["rows"][hashes]["words"]);
            hashes += 1;
        }
    }
    assert!(fault.is_none(), "forged witness accepted: {fault:?}");
    assert_eq!(vm.get_pc().offset, program.len());
    assert_eq!(vm.get_ap().offset, 1024 + 27 * positions.len() + 2);
    assert_eq!(hashes, positions.len());
    assert_eq!(splits, 3 * hashes);
    check_words(&vm, result.unwrap(), &case["output"]);
    // The builtin range-check segment must contain every triple of proof values.
    for i in 0..splits {
        let x = case["rows"][i / 3]["x"][i % 3].as_u64().unwrap();
        let m = [1u64 << 25, 135, 128][i % 3];
        let expected = [
            Felt252::from(x / m),
            Felt252::from(x % m),
            Felt252::from(u128::MAX - u128::from(m - 1 - x % m)),
        ];
        for (k, v) in expected.iter().enumerate() {
            let at = (rc_base + (idx(&group["rc_offset"]) + 3 * i + k)).unwrap();
            assert_eq!(*vm.get_integer(at).unwrap(), *v);
        }
    }
    json!({"kind":"honest","n":hashes,"seed":case["vals"][6],"end_pc":start+program.len()})
}

fn main() {
    let args: Vec<_> = std::env::args().collect();
    let read = |name: &str| serde_json::from_slice::<Value>(&std::fs::read(name).unwrap()).unwrap();
    let class = read(&args[1]);
    let plan = read(&args[2]);
    let hints: BTreeMap<_, _> = class["hints"]
        .as_array()
        .unwrap()
        .iter()
        .map(|pair| (idx(&pair[0]), &pair[1][0]))
        .collect();
    for group in plan.as_array().unwrap() {
        let code = &class["bytecode"].as_array().unwrap()[idx(&group["start"])..idx(&group["end"])];
        let program: Vec<_> = code
            .iter()
            .map(|v| MaybeRelocatable::from(field(v)))
            .collect();
        for case in group["cases"].as_array().unwrap() {
            println!("{}", execute(&program, &hints, group, case, None));
            for forged in case["bad"].as_array().unwrap() {
                println!("{}", execute(&program, &hints, group, case, Some(forged)));
            }
        }
    }
}
