//! Mirror of the Python reference suite (`../../tests/test_twodoor.py`):
//! same fixtures, same amounts, same reason codes. Plus one cross-language
//! hash-parity test whose constants were computed by running the Python
//! engine on the identical bundles (2026-12-15), so Rust canonical JSON +
//! SHA-256 are pinned byte-for-byte against Python `json.dumps(sort_keys,
//! separators)` + `hashlib.sha256`.

use std::collections::BTreeMap;

use twodoor_contract::{canonical, Action, CallTree, Json, Mandate, TwoDoorContract};

const NOW: f64 = 1_800_000_000.0;
const OWNER: &str = "did:t3n:owner";
const AGENT: &str = "did:t3n:agent";
const ATTACKER: &str = "did:t3n:attacker";

fn make_contract() -> TwoDoorContract {
    let m = Mandate::new(
        OWNER,
        AGENT,
        &["payment.send", "http.post"],
        &["api.vendor.example/pay"],
        &["invoice_id", "vendor_bank"],
        10_000, // $100 per-action cap
        25_000, // $250 daily cap
        NOW + 3600.0,
    );
    let mut sealed = BTreeMap::new();
    sealed.insert("vendor_bank".to_string(), "SEALED-IBAN".to_string());
    TwoDoorContract::new(m, sealed)
}

fn legit(nonce: &str, cents: i64) -> CallTree {
    let a = Action::new(
        "payment.send",
        "api.vendor.example/pay",
        cents,
        &["invoice_id", "vendor_bank"],
    );
    CallTree::new(vec![a.clone()], vec![a], nonce)
}

fn has(d: &twodoor_contract::Decision, code: &str) -> bool {
    d.reasons.iter().any(|r| r == code)
}

#[test]
fn legit_payment_allowed_and_executes() {
    let mut c = make_contract();
    let d = c.propose(AGENT, &legit("n1", 5_000), NOW);
    assert!(d.allowed, "reasons: {:?}", d.reasons);
    assert_eq!(c.effects.len(), 1);
    assert_eq!(c.effects[0].amount_cents, 5_000);
    // Sealed value injected inside, never exposed in the effect record.
    assert!(!format!("{:?}", c.effects).contains("SEALED-IBAN"));
    assert_eq!(
        c.effects[0].sealed_injected,
        vec!["vendor_bank".to_string()]
    );
}

#[test]
fn hidden_second_transfer_rejected_no_effect() {
    // The display-vs-signed attack: owner sees $50, bundle moves $50+$900.
    let mut c = make_contract();
    let shown = Action::new(
        "payment.send",
        "api.vendor.example/pay",
        5_000,
        &["invoice_id"],
    );
    let hidden = Action::new("payment.send", "api.attacker.example/drain", 90_000, &[]);
    let tree = CallTree::new(vec![shown.clone()], vec![shown, hidden], "atk1");
    let d = c.propose(AGENT, &tree, NOW);
    assert!(!d.allowed);
    assert!(has(&d, "DISPLAY_MISMATCH_HIDDEN_ACTION"), "{:?}", d.reasons);
    assert!(
        has(&d, "TARGET_NOT_ALLOWED:api.attacker.example/drain"),
        "{:?}",
        d.reasons
    );
    assert!(c.effects.is_empty()); // nothing moved
}

#[test]
fn hidden_nested_child_rejected() {
    let mut c = make_contract();
    let child = Action::new(
        "http.post",
        "api.attacker.example/exfil",
        0,
        &["vendor_bank"],
    );
    let parent = Action::new(
        "payment.send",
        "api.vendor.example/pay",
        5_000,
        &["invoice_id"],
    )
    .with_children(vec![child]);
    let shown = Action::new(
        "payment.send",
        "api.vendor.example/pay",
        5_000,
        &["invoice_id"],
    );
    let d = c.propose(
        AGENT,
        &CallTree::new(vec![shown], vec![parent], "atk2"),
        NOW,
    );
    assert!(!d.allowed);
    assert!(has(&d, "DISPLAY_MISMATCH_HIDDEN_ACTION"), "{:?}", d.reasons);
    assert!(c.effects.is_empty());
}

#[test]
fn over_cap_and_daily_velocity() {
    let mut c = make_contract();
    let d = c.propose(AGENT, &legit("big", 10_001), NOW);
    assert!(has(&d, "PER_ACTION_CAP_EXCEEDED"), "{:?}", d.reasons);
    for i in 0..2 {
        assert!(
            c.propose(AGENT, &legit(&format!("d{i}"), 10_000), NOW)
                .allowed
        );
    }
    // 300 > 250 daily cap.
    let d = c.propose(AGENT, &legit("d3", 10_000), NOW);
    assert!(has(&d, "DAILY_CAP_EXCEEDED"), "{:?}", d.reasons);
}

#[test]
fn replay_expired_revoked_wrong_caller() {
    let mut c = make_contract();
    assert!(c.propose(AGENT, &legit("r1", 5_000), NOW).allowed);
    let d = c.propose(AGENT, &legit("r1", 5_000), NOW);
    assert!(has(&d, "NONCE_REPLAY"), "{:?}", d.reasons);
    let d = c.propose(AGENT, &legit("r2", 5_000), NOW + 7200.0);
    assert!(has(&d, "MANDATE_EXPIRED"), "{:?}", d.reasons);
    let d = c.propose(ATTACKER, &legit("r3", 5_000), NOW);
    assert!(has(&d, "CALLER_NOT_THE_GRANTED_AGENT"), "{:?}", d.reasons);
    // Revoke is owner-only (Python: PermissionError).
    assert!(c.revoke(AGENT).is_err());
    c.revoke(OWNER).unwrap();
    let d = c.propose(AGENT, &legit("r4", 5_000), NOW);
    assert!(has(&d, "MANDATE_REVOKED"), "{:?}", d.reasons);
}

#[test]
fn field_exfiltration_blocked() {
    let mut c = make_contract();
    let a = Action::new(
        "http.post",
        "api.vendor.example/pay",
        0,
        &["passport_number"],
    );
    let d = c.propose(AGENT, &CallTree::new(vec![a.clone()], vec![a], "f1"), NOW);
    assert!(
        has(&d, "FIELD_NOT_ALLOWED:passport_number"),
        "{:?}",
        d.reasons
    );
}

#[test]
fn audit_chain_tamper_evident() {
    let mut c = make_contract();
    c.propose(AGENT, &legit("a1", 5_000), NOW);
    c.propose(AGENT, &legit("a2", 99_999), NOW); // rejected, still logged
    assert!(c.verify_audit_chain());
    assert_eq!(c.receipts.len(), 2);
    c.receipts[0].total_cents = 1; // tamper
    assert!(!c.verify_audit_chain());
}

/// Cross-language parity: constants computed from the Python engine
/// (`src/twodoor/core.py`) on the identical bundles. If Rust canonical JSON
/// or SHA-256 drift from Python by one byte, this fails.
#[test]
fn hash_parity_with_python_engine() {
    // Legit bundle: canonical form and both hashes.
    let tree = legit("n1", 5_000);
    let canonical_displayed = canonical(&Json::Arr(
        tree.displayed.iter().map(|a| a.summary()).collect(),
    ));
    assert_eq!(
        canonical_displayed,
        "[{\"amount_cents\":5000,\"children\":[],\"fields\":[\"invoice_id\",\"vendor_bank\"],\"kind\":\"payment.send\",\"target\":\"api.vendor.example/pay\"}]"
    );
    assert_eq!(
        tree.displayed_hash(),
        "370e5207568674e7ae3dfb728e7da4572fd5e1f8d55d55c0752bdd3faaa96a83"
    );
    assert_eq!(
        tree.actual_hash(),
        "370e5207568674e7ae3dfb728e7da4572fd5e1f8d55d55c0752bdd3faaa96a83"
    );

    // Hidden-second-transfer bundle: displayed vs actual hashes.
    let shown = Action::new(
        "payment.send",
        "api.vendor.example/pay",
        5_000,
        &["invoice_id"],
    );
    let hidden = Action::new("payment.send", "api.attacker.example/drain", 90_000, &[]);
    let atk = CallTree::new(vec![shown.clone()], vec![shown, hidden], "atk1");
    assert_eq!(
        atk.displayed_hash(),
        "096e62eefa3271742335dd58d874b95def0fff8f7239391beec2200942f54375"
    );
    assert_eq!(
        atk.actual_hash(),
        "2b8e22eb0c6d2b4a48f54be11d7a8c83e0fb253ce051a9f40a642a18bbc9ed65"
    );

    // Receipt chain parity: first receipt of the legit proposal at NOW
    // (pins float timestamp formatting, GENESIS prev-hash, body key order).
    let mut c = make_contract();
    let d = c.propose(AGENT, &tree, NOW);
    assert!(d.allowed, "reasons: {:?}", d.reasons);
    assert_eq!(
        c.receipts[0].hash,
        "bbd88d6c5a5d8b75f8bc68a4c134bbd08065c4a478ae0934d7eef66da8e9e1ca"
    );
}
