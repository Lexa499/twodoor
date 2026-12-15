/**
 * Provision org + org-owned agent on T3N testnet (step 2).
 * Agent apiKey (shown once) is appended directly to ../.env (mode 600)
 * as T3N_AGENT_API_KEY and never printed. Evidence JSON has no secrets.
 */
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { formatTokens, toBaseUnits } from "@terminal3/t3n-sdk";
import { authenticateTenant } from "./quickstart.js";

const ENV_PATH = new URL("../../.env", import.meta.url).pathname;
const EVIDENCE_DIR = new URL("../../testnet-evidence/", import.meta.url).pathname;
const FUND_CREDITS = 500;

async function main(): Promise<void> {
  const envText = existsSync(ENV_PATH) ? readFileSync(ENV_PATH, "utf8") : "";
  if (/^T3N_AGENT_API_KEY=.+/m.test(envText)) {
    console.log("T3N_AGENT_API_KEY already present in .env; skipping provisioning");
    return;
  }
  const { client, tenantDid } = await authenticateTenant();
  const balBefore = await client.getBalance();
  console.log(`tenantDid: ${tenantDid}`);
  console.log(`balance before: ${formatTokens(balBefore.available)} credits`);

  const existing = await client.myOrgs();
  let orgDid: string;
  if (existing.length > 0) {
    orgDid = existing[0]!.value;
    console.log(`reusing existing org: ${orgDid}`);
  } else {
    orgDid = (await client.createOrganisation("TwoDoor")).value;
    console.log(`org created: ${orgDid}`);
  }

  const agent = await client.createAgent(orgDid, "twodoor-agent");
  const agentDid = agent.agentDid.value;
  // Store the one-time key immediately, before anything else can fail.
  appendFileSync(ENV_PATH, `T3N_AGENT_API_KEY=${agent.apiKey}\n`, { mode: 0o600 });
  console.log(`agent created: ${agentDid} (keyId ${agent.keyId}, key stored in .env)`);

  const fund = await client.fundAgent(agentDid, toBaseUnits(FUND_CREDITS), {
    note: "twodoor testnet agent funding",
  });
  console.log(`agent funded ${FUND_CREDITS} credits, ledger seq ${fund.seqNo}`);

  const balAfter = await client.getBalance();
  console.log(`balance after: ${formatTokens(balAfter.available)} credits`);

  mkdirSync(EVIDENCE_DIR, { recursive: true });
  const evidence = {
    step: "provision org + agent",
    timestamp: new Date().toISOString(),
    tenantDid,
    orgDid,
    agentDid,
    agentKeyId: agent.keyId,
    fundCredits: FUND_CREDITS,
    fundLedgerSeq: fund.seqNo,
    balanceBeforeCredits: formatTokens(balBefore.available),
    balanceAfterCredits: formatTokens(balAfter.available),
  };
  writeFileSync(`${EVIDENCE_DIR}provision.json`, JSON.stringify(evidence, null, 2) + "\n");
  console.log("evidence: testnet-evidence/provision.json");
}

main().catch((err: unknown) => {
  console.error(err instanceof Error ? err.message : "provision failed");
  process.exitCode = 1;
});
