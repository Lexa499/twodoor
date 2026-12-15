/**
 * Key loading for the TwoDoor T3N client.
 *
 * `T3N_API_KEY` is the Ethereum secp256k1 private key issued by the T3 claim
 * page. It is read from `process.env` only, used locally to sign the login
 * challenge (via the SDK's EthSign handler), and is never written to a file
 * and never logged. Error messages here deliberately never echo the value.
 */
import { eth_get_address } from "@terminal3/t3n-sdk";

export class MissingApiKeyError extends Error {
  constructor() {
    super(
      "T3N_API_KEY is not set. Get a key from the T3 claim page, then export " +
        "it in your shell (export T3N_API_KEY=...) or put it in a local .env " +
        "file that you load yourself. The key is an Ethereum private key: " +
        "never commit it and never paste it into chat/logs.",
    );
    this.name = "MissingApiKeyError";
  }
}

export class InvalidApiKeyError extends Error {
  constructor() {
    // No value echoed: a malformed key is still secret material.
    super(
      "T3N_API_KEY is set but is not a 32-byte hex Ethereum private key " +
        "(expected 64 hex characters, optionally 0x-prefixed).",
    );
    this.name = "InvalidApiKeyError";
  }
}

const HEX_PRIVATE_KEY = /^(?:0x)?[0-9a-fA-F]{64}$/;

/**
 * Read and validate `T3N_API_KEY` from the environment.
 *
 * Throws {@link MissingApiKeyError} when unset/empty — callers must run this
 * before any SDK/network work so the no-key path fails locally with zero
 * network calls. Returns the key normalised to `0x`-prefixed form, which is
 * what the SDK's `eth_get_address` / `metamask_sign` document.
 */
export function loadT3nApiKey(env: NodeJS.ProcessEnv = process.env): string {
  const raw = env.T3N_API_KEY?.trim();
  if (!raw) {
    throw new MissingApiKeyError();
  }
  if (!HEX_PRIVATE_KEY.test(raw)) {
    throw new InvalidApiKeyError();
  }
  return raw.startsWith("0x") || raw.startsWith("0X")
    ? `0x${raw.slice(2).toLowerCase()}`
    : `0x${raw.toLowerCase()}`;
}

/** Derive the Ethereum address for a validated private key (local only). */
export function deriveAddress(privateKey: string): string {
  return eth_get_address(privateKey);
}
