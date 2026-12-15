/**
 * TwoDoor quickstart: authenticate a tenant session against T3N testnet and
 * print the tenant DID.
 *
 * Flow (against @terminal3/t3n-sdk 5.47.1 type definitions):
 *   setEnvironment("testnet") -> resolveTrustAnchor("testnet") (required;
 *   T3nClientConfig.trustAnchor has no unauthenticated default)
 *   -> loadWasmComponent() -> new T3nClient({ baseUrl, wasmComponent,
 *   trustAnchor, handlers }) -> client.handshake()
 *   -> client.authenticate(createEthAuthInput(address)) -> did.value
 *
 * The tenant DID is whatever `authenticate()` returns; it is never derived
 * locally from the key/address.
 *
 * Importing this module does not run anything. Running it directly
 * (`npm run quickstart`) executes `main()`. With `T3N_API_KEY` unset it
 * fails locally with a clear message and makes zero network calls: the key
 * is loaded before any SDK call that could touch the network.
 *
 * NOT YET RUN against testnet: no API key exists yet (claim-page identity
 * step pending). This file is typechecked only.
 */
import { pathToFileURL } from "node:url";
import {
  NODE_URLS,
  T3nClient,
  createDefaultHandlers,
  createEthAuthInput,
  loadWasmComponent,
  metamask_sign,
  resolveTrustAnchor,
  setEnvironment,
} from "@terminal3/t3n-sdk";
import { deriveAddress, loadT3nApiKey } from "./env.js";

export interface AuthenticatedTenant {
  /** Authenticated session client; keep for contract/delegation calls. */
  client: T3nClient;
  /** Tenant DID exactly as returned by `authenticate()` (`did.value`). */
  tenantDid: string;
  /** Ethereum address derived locally from the key (not the DID). */
  address: string;
  /** Node base URL the session is bound to. */
  baseUrl: string;
}

export async function authenticateTenant(): Promise<AuthenticatedTenant> {
  // Key first: the no-key path must fail before any network activity.
  const privateKey = loadT3nApiKey();
  const address = deriveAddress(privateKey);

  setEnvironment("testnet");
  const baseUrl = NODE_URLS.testnet;
  // Required by T3nClientConfig. Note: resolveTrustAnchor may return the
  // explicit { unsafe_trust_server: true } opt-out for environments the SDK
  // build has not provisioned with an operator key; fetchTrustedManifest()
  // is the stricter alternative that never returns an unverified anchor.
  // Which one testnet yields is pending-key verification (see README).
  const trustAnchor = await resolveTrustAnchor("testnet");
  const wasmComponent = await loadWasmComponent();

  const client = new T3nClient({
    baseUrl,
    wasmComponent,
    trustAnchor,
    handlers: {
      // createDefaultHandlers supplies MlKemPublicKey + Random; the SDK
      // README example passes only EthSign, but the handshake guest also
      // requests those two, so merge defaults and override EthSign.
      ...createDefaultHandlers(baseUrl, trustAnchor),
      EthSign: metamask_sign(address, undefined, privateKey),
    },
  });

  await client.handshake();
  const did = await client.authenticate(createEthAuthInput(address));
  return { client, tenantDid: did.value, address, baseUrl };
}

async function main(): Promise<void> {
  const { tenantDid, address } = await authenticateTenant();
  console.log(`address:   ${address}`);
  console.log(`tenantDid: ${tenantDid}`);
}

const invokedDirectly =
  process.argv[1] !== undefined &&
  import.meta.url === pathToFileURL(process.argv[1]).href;

if (invokedDirectly) {
  main().catch((err: unknown) => {
    // Message only: never print env, key material, or a raw error object
    // that might embed request data.
    console.error(err instanceof Error ? err.message : "quickstart failed");
    process.exitCode = 1;
  });
}
