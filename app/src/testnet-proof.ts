/**
 * Live T3N testnet proof (steps 4-6): mandate, propose-only delegation,
 * legit + attack bundles via the agent's stateless key, ungranted-function
 * refusal, receipt read, then grants:[] revocation refusal.
 * Evidence JSON contains no secrets.
 */
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { formatTokens, invoke } from "@terminal3/t3n-sdk";
import { authenticateTenant } from "./quickstart.js";
import { TwoDoorClient, type CallBundle } from "./twodoor-client.js";

const EVIDENCE_DIR = new URL("../../testnet-evidence/", import.meta.url).pathname;
const CONTRACT_VERSION = "0.1.0";
const VENDOR = "api.vendor.example/pay";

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
    step: "delegation + live propose + revocation",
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
    writeFileSync(`${EVIDENCE_DIR}testnet-proof.json`, JSON.stringify(results, null, 2) + "\n");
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

  // 1. Owner stores the mandate (owner session, not delegated).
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
  console.log("set-mandate:", JSON.stringify(results.setMandate));
  save();

  // 2. Grant the agent ONLY propose.
  const td = new TwoDoorClient({ client, contractId, contractVersion: CONTRACT_VERSION });
  results.grantProposeOnly = await td.grantProposeOnly({ agentDid });
  results.delegationAfterGrant = await client.getMemberDelegation();
  console.log("grant propose-only done:", JSON.stringify(results.delegationAfterGrant));
  save();

  // 3. Legit bundle via agent key: displayed == actual, $50.
  const legit: CallBundle = {
    displayed: [pay(5_000, VENDOR, ["invoice_id", "vendor_bank"])],
    actual: [pay(5_000, VENDOR, ["invoice_id", "vendor_bank"])],
    nonce: `live-legit-${Date.now()}`,
  };
  results.legitPropose = await agentCall("propose", legit);
  console.log("legit propose:", JSON.stringify(results.legitPropose));
  save();

  // 4. Hidden-second-action attack: shown $50, actual also drains $900.
  const shown = pay(5_000);
  const hidden: CallBundle = {
    displayed: [shown],
    actual: [shown, pay(90_000, "api.attacker.example/drain", [])],
    nonce: `live-hidden-${Date.now()}`,
  };
  results.hiddenAttackPropose = await agentCall("propose", hidden);
  console.log("hidden attack:", JSON.stringify(results.hiddenAttackPropose));
  save();

  // 5. Cap-split attack: 3 x $90 under per-action cap, over daily cap.
  const splitActions = [pay(9_000), pay(9_000), pay(9_000)];
  const split: CallBundle = {
    displayed: splitActions,
    actual: splitActions,
    nonce: `live-split-${Date.now()}`,
  };
  results.capSplitPropose = await agentCall("propose", split);
  console.log("cap-split:", JSON.stringify(results.capSplitPropose));
  save();

  // 6. Ungranted function via agent key must be refused by the node.
  try {
    results.ungrantedGetReceipt = { refused: false, result: await agentCall("get-receipt", { seq: 0 }) };
  } catch (err) {
    results.ungrantedGetReceipt = { refused: true, error: errInfo(err) };
  }
  console.log("ungranted get-receipt:", JSON.stringify(results.ungrantedGetReceipt));
  save();

  // 7. Owner reads receipt 0 + chain validity.
  results.ownerGetReceipt0 = await ownerCall("get-receipt", { seq: 0 });
  console.log("owner get-receipt 0:", JSON.stringify(results.ownerGetReceipt0));
  save();

  // 8. Revoke all delegation, then agent propose must be refused.
  await td.revokeAll();
  results.delegationAfterRevoke = await client.getMemberDelegation();
  console.log("revoked:", JSON.stringify(results.delegationAfterRevoke));
  try {
    results.proposeAfterRevoke = {
      refused: false,
      result: await agentCall("propose", { ...legit, nonce: `live-after-revoke-${Date.now()}` }),
    };
  } catch (err) {
    results.proposeAfterRevoke = { refused: true, error: errInfo(err) };
  }
  console.log("propose after revoke:", JSON.stringify(results.proposeAfterRevoke));

  const balAfter = await client.getBalance();
  results.balanceAfterCredits = formatTokens(balAfter.available);
  results.usage = await client.getUsage({ limit: 30 });
  save();
  console.log(
    `balance ${results.balanceBeforeCredits} -> ${results.balanceAfterCredits} credits`,
  );
  console.log("evidence: testnet-evidence/testnet-proof.json");
}

main().catch((err: unknown) => {
  console.error(err instanceof Error ? err.message : "testnet proof failed");
  process.exitCode = 1;
});
