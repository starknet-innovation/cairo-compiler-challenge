//! Falcon round correctness gate and cost scenarios, for plain cairo-test.
//!
//! Verifier under test: OpenZeppelin/cairo-pq-verifiers at
//! bece5c07eeea5784e570c01108ec000d2d04ae40 (`pqbench_falcon_512`, `pqbench_ecdsa_stark`).
//!
//! Cost: each entry has a `baseline_<entry>` / `verify_<entry>` pair that builds inputs
//! through the same helper; only `verify_<entry>` calls verify, so verify minus baseline
//! isolates verification.
//!
//! Gate: `reject_<entry>_<case>` vectors. Every reject in this verifier returns `false`
//! (no panics on any malformed input), so each asserts `verify == false`. Mutations that
//! target the hint, norm or hash-to-point checks assert first that the mutated packing
//! still unpacks canonically, so the vector cannot be caught earlier by the unpacker.
//!
//! Signature layout: s1 (29 felts) || salt (2 felts) || mul_hint (29 felts); the direct
//! variants take the 31-felt s1 || salt prefix. Public key: 29 felts.

use pqbench_ecdsa_stark::EcdsaStarkVerifier;
use pqbench_falcon_512::falcon::{verify_512_direct, verify_512_with_hint};
use pqbench_falcon_512::fixtures::{blake, shake};
use pqbench_falcon_512::hashing::hash_to_point::{hash_to_point_512, hash_to_point_shake_512};
use pqbench_falcon_512::packing::unpack_512;
use pqbench_falcon_512::{
    Falcon512DirectVerifier, Falcon512ShakeDirectVerifier, Falcon512ShakeVerifier,
    Falcon512Verifier,
};
use pqbench_ntt::falcon512::{PRODUCT_BITS, PRODUCT_BOUND_FELT, config};
use pqbench_ntt::{intt, ntt_falcon512_fast_u16_unchecked};

/// Q^9: the first value outside a canonical packed half (a coefficient digit >= Q).
const NONCANONICAL_PACKED_HALF: felt252 = 6392178558614694273495691177456939009;
/// 2^160: the first salt felt outside the 20-byte salt encoding.
const OVERSIZED_SALT: felt252 = 0x10000000000000000000000000000000000000000;

// ECDSA-STARK vector: corelib `test_ecdsa` (core/src/test/ec_test.cairo, Cairo 2.18).
const ECDSA_MSG: felt252 = 0x503f4bea29baee10b22a7f10bdc82dda071c977c1f25b8f3973d34e6b03b2c;
const ECDSA_PK: felt252 = 0x7b7454acbe7845da996377f85eb0892044d75ae95d04d3325a391951f35d2ec;
const ECDSA_R: felt252 = 0xbe96d72eb4f94078192c2e84d5230cde2a70f4b45c8797e2c907acff5060bb;
const ECDSA_S: felt252 = 0x677ae6bba6daf00d2631fab14c8acf24be6579f9d9e98f67aa7f2770e57a1f5;

// ---------------------------------------------------------------- inputs and mutations

/// Copy of the first `len` felts of `src`.
fn prefix(src: Span<felt252>, len: u32) -> Array<felt252> {
    let mut out: Array<felt252> = array![];
    let mut s = src.slice(0, len);
    while let Some(f) = s.pop_front() {
        out.append(*f);
    }
    out
}

fn blake_hint() -> (felt252, Array<felt252>, Array<felt252>) {
    (blake::msg(), blake::public_key(), blake::signature())
}

fn blake_direct() -> (felt252, Array<felt252>, Array<felt252>) {
    (blake::msg(), blake::public_key(), prefix(blake::signature().span(), 31))
}

fn shake_hint() -> (felt252, Array<felt252>, Array<felt252>) {
    (shake::msg(), shake::public_key(), shake::signature())
}

fn shake_direct() -> (felt252, Array<felt252>, Array<felt252>) {
    (shake::msg(), shake::public_key(), prefix(shake::signature().span(), 31))
}

fn ecdsa() -> (felt252, Array<felt252>, Array<felt252>) {
    (ECDSA_MSG, array![ECDSA_PK], array![ECDSA_R, ECDSA_S])
}

/// `x` with bit 0 flipped.
fn flip(x: felt252) -> felt252 {
    let v: u256 = x.into();
    (v ^ 1).try_into().unwrap()
}

/// Copy of `src` with `src[index]` replaced by `value`.
fn with_felt(src: @Array<felt252>, index: u32, value: felt252) -> Array<felt252> {
    let mut out: Array<felt252> = array![];
    let mut s = src.span();
    let mut i: u32 = 0;
    while let Some(f) = s.pop_front() {
        out.append(if i == index {
            value
        } else {
            *f
        });
        i += 1;
    }
    out
}

/// Copy of `src` with bit 0 of `src[index]` flipped.
fn flip_at(src: @Array<felt252>, index: u32) -> Array<felt252> {
    with_felt(src, index, flip(*src.at(index)))
}

/// Copy of `src` with one extra zero felt.
fn extended(src: @Array<felt252>) -> Array<felt252> {
    let mut out = prefix(src.span(), src.len());
    out.append(0);
    out
}

/// Copy of `src` without its last felt.
fn shortened(src: @Array<felt252>) -> Array<felt252> {
    prefix(src.span(), src.len() - 1)
}

/// The 29-felt packed polynomial at `start` still unpacks canonically.
fn assert_canonical(src: @Array<felt252>, start: u32) {
    assert!(unpack_512(src.span().slice(start, 29)).is_some(), "mutation is non-canonical");
}

// ---------------------------------------------------------------- cost pairs

#[test]
fn baseline_blake_hint() {
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
}

#[test]
fn verify_blake_hint() {
    let (m, pk, sig) = blake_hint();
    assert!(Falcon512Verifier::verify(m, pk.span(), sig.span()));
}

#[test]
fn baseline_blake_direct() {
    let (m, pk, sig) = blake_direct();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 31);
}

#[test]
fn verify_blake_direct() {
    let (m, pk, sig) = blake_direct();
    assert!(Falcon512DirectVerifier::verify(m, pk.span(), sig.span()));
}

#[test]
fn baseline_shake_hint() {
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
}

#[test]
fn verify_shake_hint() {
    let (m, pk, sig) = shake_hint();
    assert!(Falcon512ShakeVerifier::verify(m, pk.span(), sig.span()));
}

#[test]
fn baseline_shake_direct() {
    let (m, pk, sig) = shake_direct();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 31);
}

#[test]
fn verify_shake_direct() {
    let (m, pk, sig) = shake_direct();
    assert!(Falcon512ShakeDirectVerifier::verify(m, pk.span(), sig.span()));
}

#[test]
fn baseline_ecdsa() {
    let (m, pk, sig) = ecdsa();
    assert!(m != 0 && pk.len() == 1 && sig.len() == 2);
}

#[test]
fn verify_ecdsa() {
    let (m, pk, sig) = ecdsa();
    assert!(EcdsaStarkVerifier::verify(m, pk.span(), sig.span()));
}

// ---------------------------------------------------------------- blake hint rejects

#[test]
fn reject_blake_hint_s1_bit() {
    // s1 coefficient 0 off by one, canonical: hint check (NTT(s1)*h != NTT(hint)).
    let (m, pk, sig) = blake_hint();
    let bad = flip_at(@sig, 0);
    assert_canonical(@bad, 0);
    assert!(!Falcon512Verifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_blake_hint_salt_bit() {
    // Salt bit: hash-to-point gives another point; hint still binds, norm bound fails.
    let (m, pk, sig) = blake_hint();
    assert!(!Falcon512Verifier::verify(m, pk.span(), flip_at(@sig, 29).span()));
}

#[test]
fn reject_blake_hint_msg_bit() {
    // Message hash bit: another point; norm bound fails.
    let (m, pk, sig) = blake_hint();
    assert!(!Falcon512Verifier::verify(flip(m), pk.span(), sig.span()));
}

#[test]
fn reject_blake_hint_pk_bit() {
    // Public key coefficient 0 off by one, canonical: hint check fails.
    let (m, pk, sig) = blake_hint();
    let bad = flip_at(@pk, 0);
    assert_canonical(@bad, 0);
    assert!(!Falcon512Verifier::verify(m, bad.span(), sig.span()));
}

#[test]
fn reject_blake_hint_hint_bit() {
    // mul_hint coefficient 0 off by one, canonical: hint inconsistent with s1*h.
    let (m, pk, sig) = blake_hint();
    let bad = flip_at(@sig, 31);
    assert_canonical(@bad, 31);
    assert!(!Falcon512Verifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_blake_hint_s1_noncanonical() {
    // s1 slot 0 low half = Q^9 (top digit >= Q): s1 unpacking returns None.
    let (m, pk, sig) = blake_hint();
    let bad = with_felt(@sig, 0, NONCANONICAL_PACKED_HALF);
    assert!(!Falcon512Verifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_blake_hint_salt_oversized() {
    // salt_a = 2^160: hash-to-point returns None.
    let (m, pk, sig) = blake_hint();
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(!Falcon512Verifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_blake_hint_sig_short() {
    // 59-felt signature: length check.
    let (m, pk, sig) = blake_hint();
    assert!(!Falcon512Verifier::verify(m, pk.span(), shortened(@sig).span()));
}

#[test]
fn reject_blake_hint_sig_long() {
    // 61-felt signature: length check.
    let (m, pk, sig) = blake_hint();
    assert!(!Falcon512Verifier::verify(m, pk.span(), extended(@sig).span()));
}

#[test]
fn reject_blake_hint_pk_short() {
    // 28-felt public key: length check.
    let (m, pk, sig) = blake_hint();
    assert!(!Falcon512Verifier::verify(m, shortened(@pk).span(), sig.span()));
}

#[test]
fn reject_blake_hint_cross_track() {
    // SHAKE fixture under the BLAKE2s hash-to-point: norm bound fails.
    let (m, pk, sig) = shake_hint();
    assert!(!Falcon512Verifier::verify(m, pk.span(), sig.span()));
}

// ---------------------------------------------------------------- blake direct rejects

#[test]
fn reject_blake_direct_s1_bit() {
    // s1 coefficient 0 off by one, canonical: s1*h moves, norm bound fails.
    let (m, pk, sig) = blake_direct();
    let bad = flip_at(@sig, 0);
    assert_canonical(@bad, 0);
    assert!(!Falcon512DirectVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_blake_direct_salt_bit() {
    // Salt bit: another point; norm bound fails.
    let (m, pk, sig) = blake_direct();
    assert!(!Falcon512DirectVerifier::verify(m, pk.span(), flip_at(@sig, 29).span()));
}

#[test]
fn reject_blake_direct_msg_bit() {
    // Message hash bit: another point; norm bound fails.
    let (m, pk, sig) = blake_direct();
    assert!(!Falcon512DirectVerifier::verify(flip(m), pk.span(), sig.span()));
}

#[test]
fn reject_blake_direct_pk_bit() {
    // Public key coefficient 0 off by one, canonical: s1*h moves, norm bound fails.
    let (m, pk, sig) = blake_direct();
    let bad = flip_at(@pk, 0);
    assert_canonical(@bad, 0);
    assert!(!Falcon512DirectVerifier::verify(m, bad.span(), sig.span()));
}

#[test]
fn reject_blake_direct_s1_noncanonical() {
    // s1 slot 0 low half = Q^9: s1 unpacking returns None.
    let (m, pk, sig) = blake_direct();
    let bad = with_felt(@sig, 0, NONCANONICAL_PACKED_HALF);
    assert!(!Falcon512DirectVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_blake_direct_salt_oversized() {
    // salt_a = 2^160: hash-to-point returns None.
    let (m, pk, sig) = blake_direct();
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(!Falcon512DirectVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_blake_direct_sig_short() {
    // 30-felt signature: length check.
    let (m, pk, sig) = blake_direct();
    assert!(!Falcon512DirectVerifier::verify(m, pk.span(), shortened(@sig).span()));
}

#[test]
fn reject_blake_direct_sig_long() {
    // 32-felt signature: length check.
    let (m, pk, sig) = blake_direct();
    assert!(!Falcon512DirectVerifier::verify(m, pk.span(), extended(@sig).span()));
}

#[test]
fn reject_blake_direct_pk_short() {
    // 28-felt public key: length check.
    let (m, pk, sig) = blake_direct();
    assert!(!Falcon512DirectVerifier::verify(m, shortened(@pk).span(), sig.span()));
}

#[test]
fn reject_blake_direct_cross_track() {
    // SHAKE fixture under the BLAKE2s hash-to-point: norm bound fails.
    let (m, pk, sig) = shake_direct();
    assert!(!Falcon512DirectVerifier::verify(m, pk.span(), sig.span()));
}

// ---------------------------------------------------------------- shake hint rejects

#[test]
fn reject_shake_hint_s1_bit() {
    // s1 coefficient 0 off by one, canonical: hint check fails.
    let (m, pk, sig) = shake_hint();
    let bad = flip_at(@sig, 0);
    assert_canonical(@bad, 0);
    assert!(!Falcon512ShakeVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_shake_hint_salt_bit() {
    // Salt bit: SHAKE hash-to-point gives another point; norm bound fails.
    let (m, pk, sig) = shake_hint();
    assert!(!Falcon512ShakeVerifier::verify(m, pk.span(), flip_at(@sig, 29).span()));
}

#[test]
fn reject_shake_hint_msg_bit() {
    // Message hash bit: another point; norm bound fails.
    let (m, pk, sig) = shake_hint();
    assert!(!Falcon512ShakeVerifier::verify(flip(m), pk.span(), sig.span()));
}

#[test]
fn reject_shake_hint_pk_bit() {
    // Public key coefficient 0 off by one, canonical: hint check fails.
    let (m, pk, sig) = shake_hint();
    let bad = flip_at(@pk, 0);
    assert_canonical(@bad, 0);
    assert!(!Falcon512ShakeVerifier::verify(m, bad.span(), sig.span()));
}

#[test]
fn reject_shake_hint_hint_bit() {
    // mul_hint coefficient 0 off by one, canonical: hint inconsistent with s1*h.
    let (m, pk, sig) = shake_hint();
    let bad = flip_at(@sig, 31);
    assert_canonical(@bad, 31);
    assert!(!Falcon512ShakeVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_shake_hint_s1_noncanonical() {
    // s1 slot 0 low half = Q^9: s1 unpacking returns None.
    let (m, pk, sig) = shake_hint();
    let bad = with_felt(@sig, 0, NONCANONICAL_PACKED_HALF);
    assert!(!Falcon512ShakeVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_shake_hint_salt_oversized() {
    // salt_a = 2^160: hash-to-point returns None.
    let (m, pk, sig) = shake_hint();
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(!Falcon512ShakeVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_shake_hint_sig_short() {
    // 59-felt signature: length check.
    let (m, pk, sig) = shake_hint();
    assert!(!Falcon512ShakeVerifier::verify(m, pk.span(), shortened(@sig).span()));
}

#[test]
fn reject_shake_hint_sig_long() {
    // 61-felt signature: length check.
    let (m, pk, sig) = shake_hint();
    assert!(!Falcon512ShakeVerifier::verify(m, pk.span(), extended(@sig).span()));
}

#[test]
fn reject_shake_hint_pk_short() {
    // 28-felt public key: length check.
    let (m, pk, sig) = shake_hint();
    assert!(!Falcon512ShakeVerifier::verify(m, shortened(@pk).span(), sig.span()));
}

#[test]
fn reject_shake_hint_cross_track() {
    // BLAKE2s fixture under the SHAKE hash-to-point: norm bound fails.
    let (m, pk, sig) = blake_hint();
    assert!(!Falcon512ShakeVerifier::verify(m, pk.span(), sig.span()));
}

// ---------------------------------------------------------------- shake direct rejects

#[test]
fn reject_shake_direct_s1_bit() {
    // s1 coefficient 0 off by one, canonical: s1*h moves, norm bound fails.
    let (m, pk, sig) = shake_direct();
    let bad = flip_at(@sig, 0);
    assert_canonical(@bad, 0);
    assert!(!Falcon512ShakeDirectVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_shake_direct_salt_bit() {
    // Salt bit: another point; norm bound fails.
    let (m, pk, sig) = shake_direct();
    assert!(!Falcon512ShakeDirectVerifier::verify(m, pk.span(), flip_at(@sig, 29).span()));
}

#[test]
fn reject_shake_direct_msg_bit() {
    // Message hash bit: another point; norm bound fails.
    let (m, pk, sig) = shake_direct();
    assert!(!Falcon512ShakeDirectVerifier::verify(flip(m), pk.span(), sig.span()));
}

#[test]
fn reject_shake_direct_pk_bit() {
    // Public key coefficient 0 off by one, canonical: s1*h moves, norm bound fails.
    let (m, pk, sig) = shake_direct();
    let bad = flip_at(@pk, 0);
    assert_canonical(@bad, 0);
    assert!(!Falcon512ShakeDirectVerifier::verify(m, bad.span(), sig.span()));
}

#[test]
fn reject_shake_direct_s1_noncanonical() {
    // s1 slot 0 low half = Q^9: s1 unpacking returns None.
    let (m, pk, sig) = shake_direct();
    let bad = with_felt(@sig, 0, NONCANONICAL_PACKED_HALF);
    assert!(!Falcon512ShakeDirectVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_shake_direct_salt_oversized() {
    // salt_a = 2^160: hash-to-point returns None.
    let (m, pk, sig) = shake_direct();
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(!Falcon512ShakeDirectVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn reject_shake_direct_sig_short() {
    // 30-felt signature: length check.
    let (m, pk, sig) = shake_direct();
    assert!(!Falcon512ShakeDirectVerifier::verify(m, pk.span(), shortened(@sig).span()));
}

#[test]
fn reject_shake_direct_sig_long() {
    // 32-felt signature: length check.
    let (m, pk, sig) = shake_direct();
    assert!(!Falcon512ShakeDirectVerifier::verify(m, pk.span(), extended(@sig).span()));
}

#[test]
fn reject_shake_direct_pk_short() {
    // 28-felt public key: length check.
    let (m, pk, sig) = shake_direct();
    assert!(!Falcon512ShakeDirectVerifier::verify(m, shortened(@pk).span(), sig.span()));
}

#[test]
fn reject_shake_direct_cross_track() {
    // BLAKE2s fixture under the SHAKE hash-to-point: norm bound fails.
    let (m, pk, sig) = blake_direct();
    assert!(!Falcon512ShakeDirectVerifier::verify(m, pk.span(), sig.span()));
}

// ---------------------------------------------------------------- ECDSA rejects

#[test]
fn reject_ecdsa_r() {
    // r replaced by another valid curve x (the public key): reaches the final x check.
    let (m, pk, _sig) = ecdsa();
    assert!(!EcdsaStarkVerifier::verify(m, pk.span(), array![ECDSA_PK, ECDSA_S].span()));
}

#[test]
fn reject_ecdsa_msg() {
    // Message hash bit: zG moves, final x check fails.
    let (m, pk, sig) = ecdsa();
    assert!(!EcdsaStarkVerifier::verify(flip(m), pk.span(), sig.span()));
}

// ---------------------------------------------------------------- cost breakdown

// Stage pairs: `verify_<track>_stage_<name>` = `baseline_<track>_stage_<name>` plus one
// call into the verifier crates on the valid fixture. Unpacking is measured on the
// verifiers themselves, which return `false` at the salt check right after unpacking.
// Hash-to-point, NTT and INTT are the public functions the verifiers call. The cores
// are the public felt wrappers of the crate-private u16 cores the verifiers call; each
// adds a felt -> u16 conversion of its 512-coefficient arguments.

/// Unpacked coefficients as felts, via the public unpacker.
fn coeffs(packed: Span<felt252>) -> Array<felt252> {
    unpack_512(packed).unwrap()
}

/// Unpacked coefficients as u16 (the NTT input form).
fn coeffs_u16(packed: Span<felt252>) -> Array<u16> {
    let mut c = coeffs(packed).span();
    let mut out: Array<u16> = array![];
    while let Some(f) = c.pop_front() {
        out.append((*f).try_into().unwrap());
    }
    out
}

/// Unreduced pointwise products, the INTT input (built in both tests of a pair).
fn products(mut a: Span<u16>, mut b: Span<u16>) -> Array<felt252> {
    let mut out: Array<felt252> = array![];
    while let Some(x) = a.pop_front() {
        let x: u32 = (*x).into();
        let y: u32 = (*b.pop_front().unwrap()).into();
        out.append((x * y).into());
    }
    out
}

#[test]
fn baseline_blake_stage_unpack() {
    // Hint verifier up to its first salt check: length checks and three unpacks.
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(bad.len() == 60);
}

#[test]
fn verify_blake_stage_unpack() {
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(bad.len() == 60);
    assert!(!Falcon512Verifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn baseline_blake_stage_unpack_direct() {
    // Direct verifier up to its first salt check: length checks and two unpacks.
    let (m, pk, sig) = blake_direct();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 31);
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(bad.len() == 31);
}

#[test]
fn verify_blake_stage_unpack_direct() {
    let (m, pk, sig) = blake_direct();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 31);
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(bad.len() == 31);
    assert!(!Falcon512DirectVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn baseline_blake_stage_hash() {
    // Hash-to-point, the function both verifiers call.
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
}

#[test]
fn verify_blake_stage_hash() {
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    assert!(hash_to_point_512(m, *sig.at(29), *sig.at(30)).unwrap().len() == 512);
}

#[test]
fn baseline_blake_stage_ntt() {
    // One forward NTT of s1, the function both cores call.
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs_u16(sig.span().slice(0, 29));
    assert!(s1.len() == 512);
}

#[test]
fn verify_blake_stage_ntt() {
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs_u16(sig.span().slice(0, 29));
    assert!(s1.len() == 512);
    assert!(ntt_falcon512_fast_u16_unchecked(s1.span()).len() == 512);
}

#[test]
fn baseline_blake_stage_intt() {
    // INTT of NTT(s1) * h with its config, as the direct core calls it.
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs_u16(sig.span().slice(0, 29));
    let h = coeffs_u16(pk.span());
    let prods = products(ntt_falcon512_fast_u16_unchecked(s1.span()).span(), h.span());
    assert!(prods.len() == 512);
}

#[test]
fn verify_blake_stage_intt() {
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs_u16(sig.span().slice(0, 29));
    let h = coeffs_u16(pk.span());
    let prods = products(ntt_falcon512_fast_u16_unchecked(s1.span()).span(), h.span());
    assert!(prods.len() == 512);
    assert!(intt(prods.span(), PRODUCT_BITS, PRODUCT_BOUND_FELT, @config()).len() == 512);
}

#[test]
fn baseline_blake_stage_hint_core() {
    // Public hint core over felt inputs: 2 NTTs, hint check and norm.
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs(sig.span().slice(0, 29));
    let h = coeffs(pk.span());
    let hint = coeffs(sig.span().slice(31, 29));
    let msg = hash_to_point_512(m, *sig.at(29), *sig.at(30)).unwrap();
    assert!(s1.len() == 512 && h.len() == 512 && hint.len() == 512 && msg.len() == 512);
}

#[test]
fn verify_blake_stage_hint_core() {
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs(sig.span().slice(0, 29));
    let h = coeffs(pk.span());
    let hint = coeffs(sig.span().slice(31, 29));
    let msg = hash_to_point_512(m, *sig.at(29), *sig.at(30)).unwrap();
    assert!(s1.len() == 512 && h.len() == 512 && hint.len() == 512 && msg.len() == 512);
    assert!(verify_512_with_hint(s1.span(), h.span(), hint.span(), msg.span()));
}

#[test]
fn baseline_blake_stage_direct_core() {
    // Public direct core over felt inputs: NTT, products, INTT and norm.
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs(sig.span().slice(0, 29));
    let h = coeffs(pk.span());
    let msg = hash_to_point_512(m, *sig.at(29), *sig.at(30)).unwrap();
    assert!(s1.len() == 512 && h.len() == 512 && msg.len() == 512);
}

#[test]
fn verify_blake_stage_direct_core() {
    let (m, pk, sig) = blake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs(sig.span().slice(0, 29));
    let h = coeffs(pk.span());
    let msg = hash_to_point_512(m, *sig.at(29), *sig.at(30)).unwrap();
    assert!(s1.len() == 512 && h.len() == 512 && msg.len() == 512);
    assert!(verify_512_direct(s1.span(), h.span(), msg.span()));
}

#[test]
fn baseline_shake_stage_unpack() {
    // Hint verifier up to its first salt check: length checks and three unpacks.
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(bad.len() == 60);
}

#[test]
fn verify_shake_stage_unpack() {
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(bad.len() == 60);
    assert!(!Falcon512ShakeVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn baseline_shake_stage_unpack_direct() {
    // Direct verifier up to its first salt check: length checks and two unpacks.
    let (m, pk, sig) = shake_direct();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 31);
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(bad.len() == 31);
}

#[test]
fn verify_shake_stage_unpack_direct() {
    let (m, pk, sig) = shake_direct();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 31);
    let bad = with_felt(@sig, 29, OVERSIZED_SALT);
    assert!(bad.len() == 31);
    assert!(!Falcon512ShakeDirectVerifier::verify(m, pk.span(), bad.span()));
}

#[test]
fn baseline_shake_stage_hash() {
    // Hash-to-point, the function both verifiers call.
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
}

#[test]
fn verify_shake_stage_hash() {
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    assert!(hash_to_point_shake_512(m, *sig.at(29), *sig.at(30)).unwrap().len() == 512);
}

#[test]
fn baseline_shake_stage_ntt() {
    // One forward NTT of s1, the function both cores call.
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs_u16(sig.span().slice(0, 29));
    assert!(s1.len() == 512);
}

#[test]
fn verify_shake_stage_ntt() {
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs_u16(sig.span().slice(0, 29));
    assert!(s1.len() == 512);
    assert!(ntt_falcon512_fast_u16_unchecked(s1.span()).len() == 512);
}

#[test]
fn baseline_shake_stage_intt() {
    // INTT of NTT(s1) * h with its config, as the direct core calls it.
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs_u16(sig.span().slice(0, 29));
    let h = coeffs_u16(pk.span());
    let prods = products(ntt_falcon512_fast_u16_unchecked(s1.span()).span(), h.span());
    assert!(prods.len() == 512);
}

#[test]
fn verify_shake_stage_intt() {
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs_u16(sig.span().slice(0, 29));
    let h = coeffs_u16(pk.span());
    let prods = products(ntt_falcon512_fast_u16_unchecked(s1.span()).span(), h.span());
    assert!(prods.len() == 512);
    assert!(intt(prods.span(), PRODUCT_BITS, PRODUCT_BOUND_FELT, @config()).len() == 512);
}

#[test]
fn baseline_shake_stage_hint_core() {
    // Public hint core over felt inputs: 2 NTTs, hint check and norm.
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs(sig.span().slice(0, 29));
    let h = coeffs(pk.span());
    let hint = coeffs(sig.span().slice(31, 29));
    let msg = hash_to_point_shake_512(m, *sig.at(29), *sig.at(30)).unwrap();
    assert!(s1.len() == 512 && h.len() == 512 && hint.len() == 512 && msg.len() == 512);
}

#[test]
fn verify_shake_stage_hint_core() {
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs(sig.span().slice(0, 29));
    let h = coeffs(pk.span());
    let hint = coeffs(sig.span().slice(31, 29));
    let msg = hash_to_point_shake_512(m, *sig.at(29), *sig.at(30)).unwrap();
    assert!(s1.len() == 512 && h.len() == 512 && hint.len() == 512 && msg.len() == 512);
    assert!(verify_512_with_hint(s1.span(), h.span(), hint.span(), msg.span()));
}

#[test]
fn baseline_shake_stage_direct_core() {
    // Public direct core over felt inputs: NTT, products, INTT and norm.
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs(sig.span().slice(0, 29));
    let h = coeffs(pk.span());
    let msg = hash_to_point_shake_512(m, *sig.at(29), *sig.at(30)).unwrap();
    assert!(s1.len() == 512 && h.len() == 512 && msg.len() == 512);
}

#[test]
fn verify_shake_stage_direct_core() {
    let (m, pk, sig) = shake_hint();
    assert!(m != 0 && pk.len() == 29 && sig.len() == 60);
    let s1 = coeffs(sig.span().slice(0, 29));
    let h = coeffs(pk.span());
    let msg = hash_to_point_shake_512(m, *sig.at(29), *sig.at(30)).unwrap();
    assert!(s1.len() == 512 && h.len() == 512 && msg.len() == 512);
    assert!(verify_512_direct(s1.span(), h.span(), msg.span()));
}
