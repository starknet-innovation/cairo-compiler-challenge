#!/usr/bin/env bash
# Clean, offline-capable rebuild once Cargo packages and Jezero's JS deps are installed.
set -euo pipefail
: "${J:?absolute path to Jezero}" "${FORK:?absolute path to Cairo git checkout}"
B=$(cd "$(dirname "$0")" && pwd)
W=${1:?absolute path to a new scratch directory}
[[ $W == /* && $J == /* && $FORK == /* && ! -e $W ]]
mkdir "$W"
O="$W/runs/opcode"
mkdir -p "$O" "$W/receipts" "$W/exports"
export CARGO_PROFILE_RELEASE_OPT_LEVEL=1 CARGO_PROFILE_RELEASE_DEBUG=0 RAYON_NUM_THREADS=1
export CARGO_BUILD_JOBS=${CARGO_BUILD_JOBS:-2}
unset CARGO_TARGET_DIR
for arm in chainstock chaincompiler chaincasm; do
    rev=953a81ec181d48684dd4ba1b85e6357a47274213
    if [[ $arm == chainstock ]]; then rev=5972a12ede7ef3e197da187f10c5ff20ca47278b; fi
    git clone --local --no-checkout "$FORK" "$W/$arm"
    git -C "$W/$arm" checkout --detach "$rev"
done
git -C "$W/chaincasm" apply --index "$B/compiler.patch"
[[ $(git -C "$W/chaincasm" write-tree) == 475e3cb31c2a3e10f9fb27cc040d91bbb8516335 ]]
cd "$B"
python3 -B prepare_sources.py "$O" "$J"
for arm in chainstock chaincompiler chaincasm; do
    name=main
    args=()
    if [[ $arm == chainstock ]]; then name=stock; fi
    if [[ $arm == chaincasm ]]; then
        name=extension
        args=(-p cairo-lang-sierra-to-casm --features cairo-lang-sierra-to-casm/perseverance-blake-chain)
    fi
    (cd "$W/$arm" && cargo build --release --locked -p cairo-test -p starknet-compile \
        -p starknet-sierra-compile ${args[@]+"${args[@]}"})
    python3 -B link_audit.py "$W/$arm" "$O/$name"
done
python3 -B audit.py "$J" "$O" "$W/receipts/audit.json"
python3 -B portable.py "$O" "$J" "$W/receipts/portable.json"
python3 -B simulator/prepare.py "${CARGO_HOME:-$HOME/.cargo}"/registry/cache/*/cairo-vm-4.0.0.crate "$O/adapter"
mkdir "$O/adapter/client"
rsync -a --exclude=.git --exclude=target "$W/chaincasm/" "$O/adapter/client/"
(cd "$O/adapter/client" && cargo build --offline --config ../patch.toml --release \
    -p cairo-test -p cairo-lang-sierra-to-casm --features cairo-lang-sierra-to-casm/perseverance-blake-chain)
python3 -B simulator/link_sim.py "$O/adapter/client" "$O/sim"
python3 -B simulator/negative.py "$O" > "$W/receipts/negative.json"
cmp simulator/rejected.json "$W/receipts/negative.json"
for item in 'native firstrun' 'ranked rankdata' 'mix mixdata' 'paired pairdata'; do
    label=${item#* }
    python3 -B measure_chain.py "$O" "$J" "$W/receipts/$label.json" --input "${item% *}" --label "$label"
done
python3 -B bundle.py "$O" "$J" "$W/exports/shrincs-blake2s.zip"
cmp classes.json "$W/exports/shrincs-manifest.json"
