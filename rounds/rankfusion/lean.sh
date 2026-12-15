#!/bin/sh
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export LEAN_PATH="$tmp"
check_lean() {
    elan run leanprover/lean4:v4.37.0 lean -DwarningAsError=true "$@"
}
check_lean -R ../blakechain/ranks -o "$tmp/Search.olean" ../blakechain/ranks/Search.lean
check_lean -o "$tmp/Rank.olean" Rank.lean
check_lean Composition.lean
