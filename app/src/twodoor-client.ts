/**
 * TwoDoor client stubs wired to the real @terminal3/t3n-sdk 5.47.1 surface.
 *
 * Every method is fully typed against the installed `.d.ts`, but none has
 * been executed against testnet yet (no API key / no deployed contract).
 * Methods that need an authenticated session, a registered contract, or an
 * agent API key throw {@link NotYetWiredError} when that prerequisite is
 * absent instead of faking success. Supplying the prerequisite runs the
 * documented SDK call; whether the node accepts it is pending-key
 * verification (see README "Pending key").
 *
 * Bundle/decision/receipt shapes mirror the local Python model in
 * `../../src/twodoor/core.py` (Action / CallTree / Decision / Receipt),
 * which is the spec the Rust->WASM contract implements.
 */
import {
  TenantClient,
  fanOutGrant,
  invoke,
  type BoundGrant,
  type ContractRegisterResult,
  type InvokeRequest,
  type T3nClient,
  type Validity,
  type WireScope,
} from "@terminal3/t3n-sdk";

/** Thrown when a stub's live prerequisite (session/key/contract) is absent. */
export class NotYetWiredError extends Error {
  constructor(what: string, missing: string) {
    super(
      `${what} is not wired yet: ${missing}. ` +
        "This path is typechecked against the SDK but has not been run " +
        "against T3N testnet (pending API key). No call was made.",
    );
    this.name = "NotYetWiredError";
  }
}

// ---------------------------------------------------------------------------
// TwoDoor domain types (mirror src/twodoor/core.py)
// ---------------------------------------------------------------------------

/** One concrete effect an agent wants; children are nested sub-actions. */
export interface TwoDoorAction {
  kind: string;
  target: string;
  amount_cents: number;
  fields: string[];
  children: TwoDoorAction[];
}

/** What the agent proposes: displayed intent vs the actual bundle. */
export interface CallBundle {
  displayed: TwoDoorAction[];
  actual: TwoDoorAction[];
  nonce: string;
}

/** Machine-readable rejection codes from the policy engine. */
export type ReasonCode =
  | "CALLER_NOT_THE_GRANTED_AGENT"
  | "MANDATE_REVOKED"
  | "MANDATE_EXPIRED"
  | "NONCE_REPLAY"
  | "DISPLAY_MISMATCH_HIDDEN_ACTION"
  | "TOO_MANY_ACTIONS"
  | "NESTING_TOO_DEEP"
  | "PER_ACTION_CAP_EXCEEDED"
  | "NEGATIVE_AMOUNT"
  | "DAILY_CAP_EXCEEDED"
  | `KIND_NOT_ALLOWED:${string}`
  | `TARGET_NOT_ALLOWED:${string}`
  | `FIELD_NOT_ALLOWED:${string}`;

export interface Decision {
  allowed: boolean;
  reasons: ReasonCode[];
  total_cents: number;
  displayed_hash: string;
  actual_hash: string;
}

export interface Receipt {
  seq: number;
  ts: number;
  agent_did: string;
  allowed: boolean;
  reasons: ReasonCode[];
  total_cents: number;
  displayed_hash: string;
  actual_hash: string;
  prev_hash: string;
  hash: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function parseDecision(value: unknown): Decision {
  if (
    !isRecord(value) ||
    typeof value.allowed !== "boolean" ||
    !Array.isArray(value.reasons) ||
    !value.reasons.every((r) => typeof r === "string") ||
    typeof value.total_cents !== "number" ||
    typeof value.displayed_hash !== "string" ||
    typeof value.actual_hash !== "string"
  ) {
    throw new Error("propose: contract response is not a TwoDoor Decision");
  }
  return value as unknown as Decision;
}

function parseReceipt(value: unknown): Receipt {
  if (
    !isRecord(value) ||
    typeof value.seq !== "number" ||
    typeof value.allowed !== "boolean" ||
    typeof value.hash !== "string" ||
    typeof value.prev_hash !== "string"
  ) {
    throw new Error("get-receipt: contract response is not a TwoDoor Receipt");
  }
  return value as unknown as Receipt;
}

// ---------------------------------------------------------------------------
// Client
// ---------------------------------------------------------------------------

export interface TwoDoorClientOptions {
  /** Authenticated session client from quickstart.authenticateTenant(). */
  client?: T3nClient;
  /** Tenant control-plane client (see makeTenantClient). */
  tenant?: TenantClient;
  /** Canonical contract id, e.g. "z:<tid>:twodoor", once registered. */
  contractId?: string;
  /** Registered contract version (semver). Required by execute/invoke. */
  contractVersion?: string;
  /**
   * Org-owned agent's opaque API key (`t3n_key_<id>.<secret>`, shown once at
   * provisioning) for the stateless invoke path. Passed in memory only;
   * never read from a file here and never logged.
   */
  agentApiKey?: string;
  /** Node base URL for the stateless invoke path (https). */
  baseUrl?: string;
}

/** Build the tenant control-plane client over an authenticated session. */
export function makeTenantClient(
  client: T3nClient,
  tenantDid: string,
  baseUrl: string,
): TenantClient {
  return new TenantClient({
    t3n: client,
    tenantDid,
    environment: "testnet",
    baseUrl,
  });
}

export class TwoDoorClient {
  readonly #opts: TwoDoorClientOptions;

  constructor(opts: TwoDoorClientOptions = {}) {
    this.#opts = opts;
  }

  #requireSession(what: string): T3nClient {
    if (!this.#opts.client) {
      throw new NotYetWiredError(
        what,
        "no authenticated T3nClient session (run quickstart first, pending API key)",
      );
    }
    return this.#opts.client;
  }

  #requireContract(what: string): { contractId: string; contractVersion: string } {
    const { contractId, contractVersion } = this.#opts;
    if (!contractId || !contractVersion) {
      throw new NotYetWiredError(
        what,
        "contractId/contractVersion not set (contract not registered yet)",
      );
    }
    return { contractId, contractVersion };
  }

  /**
   * Register (publish) the Rust->WASM TwoDoor contract under a tenant-local
   * tail. A new version at the same tail yields a new contract_id; the
   * result's `name` is the canonical `z:<tid>:<tail>` contract id to store
   * for propose/grant calls.
   */
  async registerContract(input: {
    tail: string;
    version: string;
    wasm: Uint8Array | Blob;
    sourceHash?: string;
  }): Promise<ContractRegisterResult> {
    if (!this.#opts.tenant) {
      throw new NotYetWiredError(
        "registerContract",
        "no TenantClient (needs an authenticated session, pending API key)",
      );
    }
    return this.#opts.tenant.contracts.register({
      tail: input.tail,
      version: input.version,
      wasm: input.wasm,
      ...(input.sourceHash !== undefined && { source_hash: input.sourceHash }),
    });
  }

  /**
   * Grant the agent exactly one function — `propose` — on the TwoDoor
   * contract, via member delegation. `updateMemberDelegation` performs the
   * read-merge-write, so other grants survive; one function per grant row
   * (fanOutGrant builds the row). Anything not granted is refused by the
   * node with 403 `function_not_delegated` before contract code runs.
   * Caller must be the delegating owner, authenticated as themselves.
   */
  async grantProposeOnly(input: {
    agentDid: string;
    scopes?: WireScope[];
    allowedHosts?: string[];
    window?: Validity;
    discoverDids?: string[];
  }): Promise<{ preservedRows: string[] }> {
    const client = this.#requireSession("grantProposeOnly");
    const { contractId } = this.#requireContract("grantProposeOnly");
    const rows = fanOutGrant<BoundGrant>(
      {
        grantee: input.agentDid,
        contract_id: contractId,
        scopes: input.scopes ?? [],
        ...(input.allowedHosts !== undefined && {
          allowed_hosts: input.allowedHosts,
        }),
        ...(input.window !== undefined && { window: input.window }),
      },
      ["propose"],
    );
    return client.updateMemberDelegation(rows, {
      ...(input.discoverDids !== undefined && {
        discoverDids: input.discoverDids,
      }),
    });
  }

  /**
   * Propose a bundle to the policy contract and return its Decision.
   *
   * `via: "session"` dispatches through the authenticated session
   * (`executeAndDecode`); `via: "agent-key"` uses the stateless
   * `POST /api/invoke` path (`invoke`, `X-T3N-Api-Key` header) an
   * org-owned agent authenticates with. Both send the same
   * `{contract_id, contract_version, function_name, input}` wire shape.
   * `piiDid` names the delegating owner on a delegated call.
   */
  async proposeBundle(
    bundle: CallBundle,
    opts: { via: "session" | "agent-key"; piiDid?: string },
  ): Promise<Decision> {
    const { contractId, contractVersion } = this.#requireContract("proposeBundle");
    const request: InvokeRequest = {
      contract_id: contractId,
      contract_version: contractVersion,
      function_name: "propose",
      input: bundle,
      ...(opts.piiDid !== undefined && { pii_did: opts.piiDid }),
    };
    if (opts.via === "session") {
      const client = this.#requireSession("proposeBundle");
      return client.executeAndDecode<Decision>(request, { parse: parseDecision });
    }
    const { agentApiKey, baseUrl } = this.#opts;
    if (!agentApiKey || !baseUrl) {
      throw new NotYetWiredError(
        "proposeBundle (agent-key)",
        "agentApiKey/baseUrl not set (org-owned agent not provisioned yet)",
      );
    }
    return invoke<Decision>(
      { baseUrl, apiKey: agentApiKey, request },
      { parse: parseDecision },
    );
  }

  /**
   * Revoke every member-delegation grant (`grants: []` replaces the whole
   * document). Existing `discover_dids` are read first and carried forward
   * so revocation does not silently wipe discovery grants; pass
   * `clearDiscovery: true` to wipe those too.
   */
  async revokeAll(opts: { clearDiscovery?: boolean } = {}): Promise<void> {
    const client = this.#requireSession("revokeAll");
    const discoverDids = opts.clearDiscovery
      ? []
      : (await client.getMemberDelegation()).discover_dids;
    await client.memberDelegationUpdate({
      grants: [],
      discover_dids: discoverDids,
    });
  }

  /** Fetch one hash-chained audit receipt by sequence number. */
  async fetchReceipt(seq: number): Promise<Receipt> {
    const client = this.#requireSession("fetchReceipt");
    const { contractId, contractVersion } = this.#requireContract("fetchReceipt");
    const request: InvokeRequest = {
      contract_id: contractId,
      contract_version: contractVersion,
      function_name: "get-receipt",
      input: { seq },
    };
    return client.executeAndDecode<Receipt>(request, { parse: parseReceipt });
  }

  /**
   * Org + org-owned agent provisioning is deliberately not wired: it is a
   * metered flow (createOrganisation -> createAgent -> fundAgent) and
   * createAgent returns the agent's one-time opaque apiKey, whose storage
   * needs an explicit decision before any code touches it.
   */
  async provisionOrgAgent(): Promise<never> {
    throw new NotYetWiredError(
      "provisionOrgAgent",
      "metered org/agent provisioning + one-time agent apiKey handling " +
        "need a funded claim-page key and a secret-storage decision first",
    );
  }
}
