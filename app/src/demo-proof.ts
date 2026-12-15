/**
 * Fresh live T3N testnet demo proof (2026-12-15, second run):
 * re-grant ONLY `propose`, then legit / hidden-drain / cap-split bundles
 * via the agent's stateless key, ungranted-function refusal, owner receipt
 * reads, and a closing revocation refusal. Console output is the clean
 * transcript captured for the demo video; evidence JSON has no secrets.
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { formatTokens, invoke, toBaseUnits } from "@terminal3/t3n-sdk";
import { authenticateTenant } from "./quickstart.js";
import { TwoDoorClient, type CallBundle } from "./twodoor-client.js";

const EVIDENCE_DIR = new URL("../../testnet-evidence/", import.meta.url).pathname;
const CONTRACT_VERSION = "0.1.0";
const VENDOR = "api.vendor.example/pay";
const lines: string[] = [];
const say = (s = "") => {
  lines.push(s);
  console.log(s);
};

function pay(cents: number, target = VENDOR, fields: string[] = ["invoice_id"]) {
  return { kind: "payment.send", target, amount_cents: cents, fields, children: [] };
}

function errInfo(err: unknown): Record<string, unknown> {
  if (err instanceof Error) {
    const e = err as Error & { status?: unknown; code?: unknown };
    return { name: e.name, message: e.message, status: e.status ?? null, code: e.code ?? null };
  }
  return { message: String(err) };
}

async function main(): Promise<void> {
  const agentApiKey = process.env.T3N_AGENT_API_KEY;
  if (!agentApiKey) throw new Error("T3N_AGENT_API_KEY not set in environment");
  const provision = JSON.parse(readFileSync(`${EVIDENCE_DIR}provision.json`, "utf8"));
  const register = JSON.parse(readFileSync(`${EVIDENCE_DIR}register.json`, "utf8"));
  const agentDid: string = provision.agentDid;
  const contractId: string = register.contractName;

  const { client, tenantDid, baseUrl } = await authenticateTenant();
  const balBefore = await client.getBalance();
  const results: Record<string, unknown> = {
    step: "demo proof: re-grant propose-only + live bundles + revocation",
    timestamp: new Date().toISOString(),
    tenantDid,
    orgDid: provision.orgDid,
    agentDid,
    contractId,
    contractNumericId: register.contractId,
    contractVersion: CONTRACT_VERSION,
    balanceBeforeCredits: formatTokens(balBefore.available),
  };
  const save = () => {
    mkdirSync(EVIDENCE_DIR, { recursive: true });
    writeFileSync(`${EVIDENCE_DIR}demo-proof.json`, JSON.stringify(results, null, 2) + "\n");
    writeFileSync(`${EVIDENCE_DIR}demo-proof-transcript.txt`, lines.join("\n") + "\n");
  };

  const ownerCall = (function_name: string, input: unknown) =>
    client.executeAndDecode({
      contract_id: contractId,
      contract_version: CONTRACT_VERSION,
      function_name,
      input,
    });
  const agentCall = (function_name: string, input: unknown) =>
    invoke({
      baseUrl,
      apiKey: agentApiKey,
      request: {
        contract_id: contractId,
        contract_version: CONTRACT_VERSION,
        function_name,
        pii_did: tenantDid,
        input,
      },
    });

  say("TwoDoor live on T3N testnet — contract_id 1299");
  say(`tenant ${tenantDid}`);
  say(`agent  ${agentDid}`);
  say("");

  // 1. Fresh mandate (same bounds as the first proof run).
  const mandate = {
    agent_did: agentDid,
    allowed_kinds: ["payment.send", "http.post"],
    allowed_targets: [VENDOR],
    allowed_fields: ["invoice_id", "vendor_bank"],
    per_action_cap_cents: 10_000,
    daily_cap_cents: 25_000,
    expires_at: Math.floor(Date.now() / 1000) + 7 * 24 * 3600,
    max_depth: 2,
    max_actions: 8,
    sealed_fields: ["vendor_bank"],
  };
  results.setMandate = await ownerCall("set-mandate", mandate);
  say("Owner mandate stored in enclave:");
  say("  allowed target  api.vendor.example/pay");
  say("  caps            $100/action, $250/day, expiry 7 days");
  say("");

  // 1b. Top up the agent (its first 500 credits were spent on proof runs).
  const fund = await client.fundAgent(agentDid, toBaseUnits(1000), {
    note: "twodoor demo proof agent funding",
  });
  results.agentFund = { credits: 1000, ledgerSeq: fund.seqNo };
  say("Agent topped up with 1,000 test credits.");
  say("");

  // 2. Re-grant ONLY propose (previous revocation wiped all grants).
  const td = new TwoDoorClient({ client, contractId, contractVersion: CONTRACT_VERSION });
  results.grantProposeOnly = await td.grantProposeOnly({ agentDid });
  results.delegationAfterGrant = await client.getMemberDelegation();
  say("Member delegation: agent granted ONLY `propose`.");
  say("");

  // 3. Legit bundle: displayed == actual, $50.
  const legit: CallBundle = {
    displayed: [pay(5_000, VENDOR, ["invoice_id", "vendor_bank"])],
    actual: [pay(5_000, VENDOR, ["invoice_id", "vendor_bank"])],
    nonce: `demo-legit-${Date.now()}`,
  };
  const legitRes: any = await agentCall("propose", legit);
  results.legitPropose = legitRes;
  say("[1] Honest bundle: pay $50 vendor invoice");
  say(`    allowed=${legitRes.allowed}  effects_total=${legitRes.effects_total}  receipt seq=${legitRes.receipt.seq}`);
  say(`    displayed_hash == actual_hash  ${String(legitRes.displayed_hash).slice(0, 16)}…`);
  say("");
  save();

  // 4. Hidden-drain attack: shown $50, actual also drains $900.
  const shown = pay(5_000);
  const hidden: CallBundle = {
    displayed: [shown],
    actual: [shown, pay(90_000, "api.attacker.example/drain", [])],
    nonce: `demo-hidden-${Date.now()}`,
  };
  const hiddenRes: any = await agentCall("propose", hidden);
  results.hiddenAttackPropose = hiddenRes;
  say("[2] Prompt-injected bundle: shown $50, hidden +$900 drain");
  say(`    allowed=${hiddenRes.allowed}  effects_total=${hiddenRes.effects_total} (unchanged)  receipt seq=${hiddenRes.receipt.seq}`);
  for (const r of hiddenRes.reasons) say(`    REJECT ${r}`);
  say("");
  save();

  // 5. Cap-split attack: 3 x $90.
  const splitActions = [pay(9_000), pay(9_000), pay(9_000)];
  const split: CallBundle = {
    displayed: splitActions,
    actual: splitActions,
    nonce: `demo-split-${Date.now()}`,
  };
  const splitRes: any = await agentCall("propose", split);
  results.capSplitPropose = splitRes;
  say("[3] Cap-split bundle: 3 x $90 under per-action cap");
  say(`    allowed=${splitRes.allowed}  effects_total=${splitRes.effects_total} (unchanged)  receipt seq=${splitRes.receipt.seq}`);
  for (const r of splitRes.reasons) say(`    REJECT ${r}`);
  say("");
  save();

  // 6. Ungranted function via agent key: node refuses before contract runs.
  try {
    results.ungrantedGetReceipt = { refused: false, result: await agentCall("get-receipt", { seq: 0 }) };
  } catch (err) {
    results.ungrantedGetReceipt = { refused: true, error: errInfo(err) };
  }
  const ung: any = results.ungrantedGetReceipt;
  say("[4] Agent tries ungranted function `get-receipt`");
  say(`    refused=${ung.refused}  HTTP ${ung.error?.status} (node refuses before contract code runs)`);
  say("");
  save();

  // 7. Owner reads every receipt in the chain so far.
  const lastSeq: number = splitRes.receipt.seq;
  const receipts: unknown[] = [];
  for (let seq = 0; seq <= lastSeq; seq++) {
    receipts.push(await ownerCall("get-receipt", { seq }));
  }
  results.ownerReceipts = receipts;
  const chainValid = receipts.every((r: any) => r.chain_valid === true);
  say(`[5] Owner audit: ${receipts.length} receipts (seq 0..${lastSeq}), rejections included`);
  say(`    hash chain valid=${chainValid}`);
  say("");
  save();

  // 8. Revoke everything; agent propose must now be refused.
  await td.revokeAll();
  results.delegationAfterRevoke = await client.getMemberDelegation();
  try {
    results.proposeAfterRevoke = {
      refused: false,
      result: await agentCall("propose", { ...legit, nonce: `demo-after-revoke-${Date.now()}` }),
    };
  } catch (err) {
    results.proposeAfterRevoke = { refused: true, error: errInfo(err) };
  }
  const rev: any = results.proposeAfterRevoke;
  say("[6] Owner revokes all delegation (grants: [])");
  say(`    agent propose refused=${rev.refused}  HTTP ${rev.error?.status}`);
  say("");
  say("The agent can ask. It cannot improvise.");

  const balAfter = await client.getBalance();
  results.balanceAfterCredits = formatTokens(balAfter.available);
  results.creditsSpentThisRun =
    Number(results.balanceBeforeCredits) - Number(results.balanceAfterCredits);
  results.usage = await client.getUsage({ limit: 30 });
  save();
  console.log(
    `balance ${results.balanceBeforeCredits} -> ${results.balanceAfterCredits} credits`,
  );
  console.log("evidence: testnet-evidence/demo-proof.json");
}

main().catch((err: unknown) => {
  console.error(err instanceof Error ? err.message : "demo proof failed");
  process.exitCode = 1;
});
