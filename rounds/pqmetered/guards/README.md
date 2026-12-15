# Gas and ECDSA controls

Use the compiler at 5dc08c62a. Run the two [gas controls](../../spanpolicy)
and all 82 tests from the [stage comparison](../../falcon) under each
setting. Two ABBA comparisons retain identical raw output per setting.
The ECDSA control uses 187 steps, 31,475 gas, six checks and zero holes
in all arms. Direct BLAKE2s goes from 205,572 steps and 22,983,810 gas
to 177,476 and 19,939,940 by default. SHAKE goes from 413,610 and
60,337,938 to 344,823 and 51,765,168. These numbers subtract setup.
For opt-in metrics and the full set of counters, run the offline check.

```sh
python3 -B check.py
python3 -B check.py "$TREE" "$OUT/test" "$OZ" "$CORELIB_ARCHIVE" "$OUT/guards.json"
```

The second command captures a fresh comparison. Use the linked driver
built by spanpolicy/build.py, the Falcon round's pinned OpenZeppelin
repository and its corelib_imports archive. The opt-in control must fail
the two default-path expectations for the recorded gas reasons.

The [full verifier trace](profile.log.gz) comes from the stock-compatible
default CLI at the merge. Run `python3 -B attribution.py` to compare all 44
resource vectors with the linked default driver and reattribute forward and
inverse costs using falcon512/review.py. To collect the trace use the
unmodified project and the same build environment as the main benchmark.

```sh
"$TREE/target/release/cairo-test" --starknet --print-resource-usage \
    -f probe:: --run-profiler scoped "$PROJECT/test" > "$OUT/profile.log"
```
