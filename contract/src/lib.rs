//! `z:<tenant>:twodoor` — authorization firewall for AI agents.
//!
//! The agent can ask. It cannot improvise. The pure policy engine lives in
//! [`logic`] (dependency-free, native-tested, hash-identical to the Python
//! reference); this file is the thin WIT glue: identity from the host
//! `tenant-context` imports (never from input), state in the `twodoor`
//! tenant map keyed by owner DID, clock from `cluster_timestamp_secs`.
//!
//! Map (create before first use, read/write for this contract only):
//! - `twodoor`: `hex(owner DID):mandate` -> mandate JSON
//!              `hex(owner DID):state`   -> nonces/spend/receipts/effects JSON

extern crate alloc;

pub mod logic;

pub use logic::{
    canonical, sha256, sha256_hex, Action, CallTree, ContractState, Decision, Effect, Json,
    Mandate, Receipt, RevokeError, TwoDoorContract,
};

#[cfg(target_arch = "wasm32")]
mod guest {
    use alloc::collections::{BTreeMap, BTreeSet};
    use alloc::format;
    use alloc::string::{String, ToString};
    use alloc::vec::Vec;

    use serde_json::{json, Value};

    use super::logic::{
        Action, CallTree, ContractState, Effect, Mandate, Receipt, TwoDoorContract,
    };

    wit_bindgen::generate!({
        world: "twodoor",
        path: "wit",
        generate_all,
    });

    use exports::z::twodoor::contracts::{GenericInput, Guest};
    use host::interfaces::{kv_store, logging};
    use host::tenant::tenant_context;

    const MAP_TAIL: &str = "twodoor";

    fn map_name() -> String {
        format!("z:{}:{}", hex::encode(tenant_context::tenant_did()), MAP_TAIL)
    }

    fn did_string(raw: Option<Vec<u8>>) -> Result<String, String> {
        let bytes = raw.ok_or_else(|| "missing caller DID".to_string())?;
        Ok(format!("did:t3n:{}", hex::encode(bytes)))
    }

    fn owner_did() -> Result<String, String> {
        did_string(tenant_context::calling_user_did())
    }

    fn owner_key(owner: &str, part: &str) -> Vec<u8> {
        format!("{}:{}", owner.trim_start_matches("did:t3n:"), part).into_bytes()
    }

    fn input_json(req: &GenericInput) -> Result<Value, String> {
        let bytes = req.input.as_deref().ok_or("missing input")?;
        serde_json::from_slice(bytes).map_err(|e| format!("invalid JSON input: {e}"))
    }

    fn reply(value: Value) -> Result<Vec<u8>, String> {
        serde_json::to_vec(&value).map_err(|e| e.to_string())
    }

    fn str_list(v: &Value, field: &str) -> Result<Vec<String>, String> {
        let arr = v
            .get(field)
            .and_then(Value::as_array)
            .ok_or_else(|| format!("missing array field: {field}"))?;
        arr.iter()
            .map(|x| {
                x.as_str()
                    .map(ToString::to_string)
                    .ok_or_else(|| format!("field {field} must be strings"))
            })
            .collect()
    }

    fn parse_action(v: &Value) -> Result<Action, String> {
        let children = match v.get("children") {
            Some(Value::Array(items)) => items
                .iter()
                .map(parse_action)
                .collect::<Result<Vec<_>, _>>()?,
            _ => Vec::new(),
        };
        Ok(Action {
            kind: v
                .get("kind")
                .and_then(Value::as_str)
                .ok_or("action.kind missing")?
                .to_string(),
            target: v
                .get("target")
                .and_then(Value::as_str)
                .ok_or("action.target missing")?
                .to_string(),
            amount_cents: v
                .get("amount_cents")
                .and_then(Value::as_i64)
                .ok_or("action.amount_cents missing")?,
            fields: str_list(v, "fields").unwrap_or_default(),
            children,
        })
    }

    fn parse_actions(v: &Value, field: &str) -> Result<Vec<Action>, String> {
        v.get(field)
            .and_then(Value::as_array)
            .ok_or_else(|| format!("missing array field: {field}"))?
            .iter()
            .map(parse_action)
            .collect()
    }

    fn mandate_to_json(m: &Mandate, sealed_fields: &[String]) -> Value {
        json!({
            "owner_did": m.owner_did,
            "agent_did": m.agent_did,
            "allowed_kinds": m.allowed_kinds.iter().collect::<Vec<_>>(),
            "allowed_targets": m.allowed_targets.iter().collect::<Vec<_>>(),
            "allowed_fields": m.allowed_fields.iter().collect::<Vec<_>>(),
            "per_action_cap_cents": m.per_action_cap_cents,
            "daily_cap_cents": m.daily_cap_cents,
            "expires_at": m.expires_at,
            "max_depth": m.max_depth,
            "max_actions": m.max_actions,
            "revoked": m.revoked,
            "sealed_fields": sealed_fields,
        })
    }

    fn mandate_from_json(v: &Value, owner: &str) -> Result<(Mandate, Vec<String>), String> {
        let mut m = Mandate::new(
            owner,
            v.get("agent_did")
                .and_then(Value::as_str)
                .ok_or("agent_did missing")?,
            &[],
            &[],
            &[],
            v.get("per_action_cap_cents")
                .and_then(Value::as_i64)
                .ok_or("per_action_cap_cents missing")?,
            v.get("daily_cap_cents")
                .and_then(Value::as_i64)
                .ok_or("daily_cap_cents missing")?,
            v.get("expires_at")
                .and_then(Value::as_f64)
                .ok_or("expires_at missing")?,
        );
        m.allowed_kinds = str_list(v, "allowed_kinds")?.into_iter().collect();
        m.allowed_targets = str_list(v, "allowed_targets")?.into_iter().collect();
        m.allowed_fields = str_list(v, "allowed_fields")?.into_iter().collect();
        if let Some(d) = v.get("max_depth").and_then(Value::as_u64) {
            m.max_depth = d as usize;
        }
        if let Some(n) = v.get("max_actions").and_then(Value::as_u64) {
            m.max_actions = n as usize;
        }
        m.revoked = v.get("revoked").and_then(Value::as_bool).unwrap_or(false);
        let sealed_fields = str_list(v, "sealed_fields").unwrap_or_default();
        Ok((m, sealed_fields))
    }

    fn receipt_to_json(r: &Receipt) -> Value {
        json!({
            "seq": r.seq, "ts": r.ts, "agent_did": r.agent_did,
            "allowed": r.allowed, "reasons": r.reasons,
            "total_cents": r.total_cents,
            "displayed_hash": r.displayed_hash, "actual_hash": r.actual_hash,
            "prev_hash": r.prev_hash, "hash": r.hash,
        })
    }

    fn receipt_from_json(v: &Value) -> Result<Receipt, String> {
        Ok(Receipt {
            seq: v.get("seq").and_then(Value::as_u64).ok_or("receipt.seq")?,
            ts: v.get("ts").and_then(Value::as_f64).ok_or("receipt.ts")?,
            agent_did: v
                .get("agent_did")
                .and_then(Value::as_str)
                .ok_or("receipt.agent_did")?
                .to_string(),
            allowed: v
                .get("allowed")
                .and_then(Value::as_bool)
                .ok_or("receipt.allowed")?,
            reasons: str_list(v, "reasons")?,
            total_cents: v
                .get("total_cents")
                .and_then(Value::as_i64)
                .ok_or("receipt.total_cents")?,
            displayed_hash: v
                .get("displayed_hash")
                .and_then(Value::as_str)
                .ok_or("receipt.displayed_hash")?
                .to_string(),
            actual_hash: v
                .get("actual_hash")
                .and_then(Value::as_str)
                .ok_or("receipt.actual_hash")?
                .to_string(),
            prev_hash: v
                .get("prev_hash")
                .and_then(Value::as_str)
                .ok_or("receipt.prev_hash")?
                .to_string(),
            hash: v
                .get("hash")
                .and_then(Value::as_str)
                .ok_or("receipt.hash")?
                .to_string(),
        })
    }

    fn effect_to_json(e: &Effect) -> Value {
        json!({
            "kind": e.kind, "target": e.target, "amount_cents": e.amount_cents,
            "fields": e.fields, "sealed_injected": e.sealed_injected,
        })
    }

    fn effect_from_json(v: &Value) -> Result<Effect, String> {
        Ok(Effect {
            kind: v.get("kind").and_then(Value::as_str).ok_or("effect.kind")?.to_string(),
            target: v.get("target").and_then(Value::as_str).ok_or("effect.target")?.to_string(),
            amount_cents: v
                .get("amount_cents")
                .and_then(Value::as_i64)
                .ok_or("effect.amount_cents")?,
            fields: str_list(v, "fields")?,
            sealed_injected: str_list(v, "sealed_injected")?,
        })
    }

    fn state_to_json(s: &ContractState) -> Value {
        json!({
            "spent_by_day": s.spent_by_day,
            "seen_nonces": s.seen_nonces.iter().collect::<Vec<_>>(),
            "receipts": s.receipts.iter().map(receipt_to_json).collect::<Vec<_>>(),
            "effects": s.effects.iter().map(effect_to_json).collect::<Vec<_>>(),
        })
    }

    fn state_from_json(v: &Value) -> Result<ContractState, String> {
        let mut spent_by_day = BTreeMap::new();
        if let Some(obj) = v.get("spent_by_day").and_then(Value::as_object) {
            for (k, val) in obj {
                spent_by_day.insert(
                    k.clone(),
                    val.as_i64().ok_or("state.spent_by_day value")?,
                );
            }
        }
        let seen_nonces: BTreeSet<String> =
            str_list(v, "seen_nonces")?.into_iter().collect();
        let receipts = v
            .get("receipts")
            .and_then(Value::as_array)
            .ok_or("state.receipts")?
            .iter()
            .map(receipt_from_json)
            .collect::<Result<Vec<_>, _>>()?;
        let effects = v
            .get("effects")
            .and_then(Value::as_array)
            .ok_or("state.effects")?
            .iter()
            .map(effect_from_json)
            .collect::<Result<Vec<_>, _>>()?;
        Ok(ContractState {
            spent_by_day,
            seen_nonces,
            receipts,
            effects,
        })
    }

    fn load_mandate(owner: &str) -> Result<(Mandate, Vec<String>), String> {
        let bytes = kv_store::get(&map_name(), &owner_key(owner, "mandate"))?
            .ok_or("no mandate stored for owner")?;
        let v: Value = serde_json::from_slice(&bytes).map_err(|e| e.to_string())?;
        mandate_from_json(&v, owner)
    }

    fn load_state(owner: &str) -> Result<ContractState, String> {
        match kv_store::get(&map_name(), &owner_key(owner, "state"))? {
            Some(bytes) => {
                let v: Value = serde_json::from_slice(&bytes).map_err(|e| e.to_string())?;
                state_from_json(&v)
            }
            None => Ok(ContractState::default()),
        }
    }

    fn save_state(owner: &str, state: &ContractState) -> Result<(), String> {
        let bytes = serde_json::to_vec(&state_to_json(state)).map_err(|e| e.to_string())?;
        kv_store::put(&map_name(), &owner_key(owner, "state"), &bytes)
    }

    fn refuse_delegated(what: &str) -> Result<(), String> {
        if tenant_context::is_delegated() {
            return Err(format!("{what} refused on delegated call"));
        }
        Ok(())
    }

    struct Component;

    impl Guest for Component {
        fn set_mandate(req: GenericInput) -> Result<Vec<u8>, String> {
            refuse_delegated("set-mandate")?;
            let owner = owner_did()?;
            let v = input_json(&req)?;
            let (mandate, sealed_fields) = mandate_from_json(&v, &owner)?;
            let bytes =
                serde_json::to_vec(&mandate_to_json(&mandate, &sealed_fields))
                    .map_err(|e| e.to_string())?;
            kv_store::put(&map_name(), &owner_key(&owner, "mandate"), &bytes)?;
            logging::info("set-mandate: mandate stored")?;
            reply(json!({
                "stored": true, "owner_did": owner, "agent_did": mandate.agent_did,
                "custom": { "twodoor_op": "set-mandate" },
            }))
        }

        fn propose(req: GenericInput) -> Result<Vec<u8>, String> {
            let owner = owner_did()?;
            let caller = did_string(tenant_context::authenticated_did())?;
            let v = input_json(&req)?;
            let tree = CallTree::new(
                parse_actions(&v, "displayed")?,
                parse_actions(&v, "actual")?,
                v.get("nonce").and_then(Value::as_str).ok_or("nonce missing")?,
            );
            let (mandate, sealed_fields) = load_mandate(&owner)?;
            // Sealed VALUES are not held by this build; presence of a field
            // name marks it for placeholder injection in the egress layer.
            let sealed: BTreeMap<String, String> = sealed_fields
                .iter()
                .map(|f| (f.clone(), String::new()))
                .collect();
            let mut contract = TwoDoorContract::new(mandate, sealed);
            contract.import_state(load_state(&owner)?);
            let now = tenant_context::cluster_timestamp_secs() as f64;
            let decision = contract.propose(&caller, &tree, now);
            let state = contract.export_state();
            let receipt = state.receipts.last().cloned();
            let effects_total = state.effects.len();
            save_state(&owner, &state)?;
            logging::info(if decision.allowed {
                "propose: allowed"
            } else {
                "propose: rejected"
            })?;
            reply(json!({
                "allowed": decision.allowed,
                "reasons": decision.reasons,
                "total_cents": decision.total_cents,
                "displayed_hash": decision.displayed_hash,
                "actual_hash": decision.actual_hash,
                "receipt": receipt.as_ref().map(receipt_to_json),
                "effects_total": effects_total,
                "custom": {
                    "twodoor_op": "propose",
                    "allowed": decision.allowed.to_string(),
                },
            }))
        }

        fn get_receipt(req: GenericInput) -> Result<Vec<u8>, String> {
            let owner = owner_did()?;
            let v = input_json(&req)?;
            let seq = v.get("seq").and_then(Value::as_u64).ok_or("seq missing")?;
            let state = load_state(&owner)?;
            let receipt = state
                .receipts
                .iter()
                .find(|r| r.seq == seq)
                .ok_or("receipt not found")?;
            let receipt_json = receipt_to_json(receipt);
            let (mandate, _) = load_mandate(&owner)?;
            let mut c = TwoDoorContract::new(mandate, BTreeMap::new());
            c.import_state(state);
            let chain_valid = c.verify_audit_chain();
            reply(json!({
                "receipt": receipt_json,
                "chain_valid": chain_valid,
                "custom": { "twodoor_op": "get-receipt" },
            }))
        }

        fn revoke_mandate(_req: GenericInput) -> Result<Vec<u8>, String> {
            refuse_delegated("revoke-mandate")?;
            let owner = owner_did()?;
            let (mut mandate, sealed_fields) = load_mandate(&owner)?;
            mandate.revoked = true;
            let bytes =
                serde_json::to_vec(&mandate_to_json(&mandate, &sealed_fields))
                    .map_err(|e| e.to_string())?;
            kv_store::put(&map_name(), &owner_key(&owner, "mandate"), &bytes)?;
            logging::info("revoke-mandate: mandate revoked")?;
            reply(json!({
                "revoked": true,
                "custom": { "twodoor_op": "revoke-mandate" },
            }))
        }
    }

    export!(Component);
}
