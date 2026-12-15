/** Register TwoDoor contract on T3N testnet + create its state map. */
import { createHash } from "node:crypto";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { formatTokens } from "@terminal3/t3n-sdk";
import { authenticateTenant } from "./quickstart.js";
import { makeTenantClient } from "./twodoor-client.js";

const WASM_PATH = new URL(
  "../../contract/target/wasm32-wasip2/release/twodoor_contract.wasm",
  import.meta.url,
).pathname;
const EVIDENCE_DIR = new URL("../../testnet-evidence/", import.meta.url).pathname;

async function main(): Promise<void> {
  const { client, tenantDid, baseUrl } = await authenticateTenant();
  const tenant = makeTenantClient(client, tenantDid, baseUrl);
  const balBefore = await client.getBalance();
  const wasm = readFileSync(WASM_PATH);
  const wasmSha256 = createHash("sha256").update(wasm).digest("hex");
  console.log(`wasm ${wasm.length} bytes sha256 ${wasmSha256}`);

  const reg = await tenant.contracts.register({
    tail: "twodoor",
    version: "0.1.0",
    wasm: new Uint8Array(wasm),
  });
  console.log(`registered: ${reg.name} contract_id=${reg.contract_id}`);

  let mapResult: unknown;
  try {
    mapResult = await tenant.maps.create({
      tail: "twodoor",
      visibility: "private",
      writers: { only: [reg.contract_id] },
      readers: { only: [reg.contract_id] },
    });
    console.log("map created: twodoor (private, contract-only rw)");
  } catch (err) {
    mapResult = { error: err instanceof Error ? err.message : String(err) };
    console.log(`map create result: ${JSON.stringify(mapResult)}`);
  }

  const balAfter = await client.getBalance();
  console.log(
    `balance ${formatTokens(balBefore.available)} -> ${formatTokens(balAfter.available)} credits`,
  );
  mkdirSync(EVIDENCE_DIR, { recursive: true });
  writeFileSync(
    `${EVIDENCE_DIR}register.json`,
    JSON.stringify(
      {
        step: "register contract + map",
        timestamp: new Date().toISOString(),
        tenantDid,
        contractName: reg.name,
        contractId: reg.contract_id,
        contractVersion: "0.1.0",
        wasmBytes: wasm.length,
        wasmSha256,
        map: { tail: "twodoor", visibility: "private", result: mapResult ?? "created" },
        balanceBeforeCredits: formatTokens(balBefore.available),
        balanceAfterCredits: formatTokens(balAfter.available),
      },
      null,
      2,
    ) + "\n",
  );
  console.log("evidence: testnet-evidence/register.json");
}

main().catch((err: unknown) => {
  console.error(err instanceof Error ? err.message : "register failed");
  process.exitCode = 1;
});
