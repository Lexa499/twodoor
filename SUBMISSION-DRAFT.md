# TwoDoor — DoraHacks submission draft (Terminal 3 Build+Scale Agent Micro Grant)

Status: DRAFT for Lexa approval. Not submitted. Deadline 2026-12-24 22:59 WIB.
Repo: https://github.com/Lexa499/twodoor
Demo video: video/twodoor-demo.mp4 (upload at submission time)

---

## ENGLISH (final text for DoraHacks)

### Project name
TwoDoor — the agent can ask. It cannot improvise.

### One-line summary
An authorization firewall for AI agents, enforced inside a Terminal 3 TEE
contract, that proves the action bundle an agent executes is exactly —
recursively, byte-for-byte — the action the human approved.

### The problem
Every agent-authorization demo answers "may this agent call this function?"
Nobody answers the question that actually drains wallets: is the bundle the
agent is about to execute the same bundle the human was shown? This is the
display-vs-signed bug class from hardware-wallet security: one review screen
describes the headline action while accompanying actions sign silently. For
AI agents it is worse — the review screen is a chat message, and a
prompt-injected agent can describe a $50 invoice payment while its real call
bundle also moves $900 to an attacker, splits amounts to dodge caps, or
exfiltrates a sealed field. Function-level delegation stops ungranted
functions; it does not compare displayed intent against the actual bundle.

### What we built
TwoDoor layers a mandate-based policy engine on top of T3 member delegation,
enforced by a Rust→WASM contract inside the T3N enclave
(contract `z:5bc906a77329818a46cec97469b22aa3d55fd0b6:twodoor`,
contract_id 1299, live on T3N testnet):

1. **Mandate** — the owner stores allowed kinds, targets, data fields,
   per-action and daily caps, expiry, nesting/action limits, and sealed
   fields in the enclave. Scoped, expiring, revocable.
2. **Call-tree canonicalizer** — the agent proposes `{displayed, actual,
   nonce}`; the contract recursively flattens the actual tree (children get
   no free pass) and hashes canonical summaries of both sides.
3. **Policy engine** — identity check against the granted agent DID,
   display-vs-actual hash equality, allowlists, caps, daily velocity,
   expiry, nonce replay, structural limits. Any violation is rejected
   before any effect, with machine-readable reason codes.
4. **Sealed execution** — sealed values (e.g. vendor bank details) are
   injected inside the enclave only; the agent receives a decision and a
   receipt, never a value. The contract imports no HTTP egress.
5. **Hash-chained receipts** — every proposal, allowed and rejected, is
   sealed into a tamper-evident audit chain the owner can verify offline
   (`tools/verify_receipts.py`, including a tamper-detection demo).

### How it uses Terminal 3
- Org-owned agent with a `did:t3n` DID, key minted inside the TEE,
  authenticating statelessly with its own API key.
- Member delegation grants the agent exactly one function, `propose`;
  ungranted functions are refused by the node (HTTP 403) before contract
  code runs. Revocation is a full-document `grants: []` write.
- Rust→WASM TEE contract on T3N testnet controlling the sensitive action
  and rejecting unauthorized requests inside the enclave.
- Tenant maps hold mandate/state under contract-only reader/writer rules.

### Executed proof (live on T3N testnet, 2026-12-15)
Evidence in `testnet-evidence/` in the repo:
- Honest $50 bundle: allowed, executed, receipt sealed
  (displayed_hash == actual_hash).
- Prompt-injected bundle (shown $50, hidden +$900 drain): rejected with
  `DISPLAY_MISMATCH_HIDDEN_ACTION`, `TARGET_NOT_ALLOWED:…`,
  `PER_ACTION_CAP_EXCEEDED`, `DAILY_CAP_EXCEEDED` — zero new effects.
- Cap-split bundle (3 × $90): rejected, `DAILY_CAP_EXCEEDED`.
- Ungranted `get-receipt` via agent key: refused HTTP 403.
- Receipt chain (7 receipts, rejections included) verified offline;
  tampering with a rejected receipt is detected.
- After revocation, the agent's `propose` is refused HTTP 403.
Locally: 16/16 attack-corpus bundles rejected, 13 Python tests and
12 Rust tests passing, canonical hashes byte-identical across Python/Rust.

### Links
- Repo: https://github.com/Lexa499/twodoor
- Demo video: (attached)
- Contract: `z:5bc906a77329818a46cec97469b22aa3d55fd0b6:twodoor` (id 1299)

### What is next
Mandate templates per vertical (payments, bookings, data access), an MCP
server so any agent framework gets TwoDoor by configuration, a receipt
verification SDK for owners and auditors, and a public attack corpus of
display-vs-signed bundles the engine must reject. The micro-grant funds API
credits and infrastructure to harden exactly that path.

---

## INDONESIAN (faithful translation for Lexa)

### Nama proyek
TwoDoor — agen boleh meminta. Ia tidak boleh berimprovisasi.

### Ringkasan satu baris
Firewall otorisasi untuk agen AI, ditegakkan di dalam contract TEE
Terminal 3, yang membuktikan bundle aksi yang dieksekusi agen persis sama —
secara rekursif, byte-per-byte — dengan aksi yang disetujui manusia.

### Masalahnya
Semua demo otorisasi agen menjawab "bolehkah agen ini memanggil fungsi
ini?" Tidak ada yang menjawab pertanyaan yang benar-benar menguras wallet:
apakah bundle yang akan dieksekusi agen sama dengan bundle yang ditunjukkan
ke manusia? Ini kelas bug display-vs-signed dari keamanan hardware wallet:
satu layar review menjelaskan aksi utama sementara aksi pendamping ikut
tertanda tangan diam-diam. Untuk agen AI lebih parah — layar review-nya
adalah pesan chat, dan agen yang kena prompt injection bisa menjelaskan
pembayaran invoice $50 sementara bundle aslinya juga memindahkan $900 ke
penyerang, memecah nominal untuk menghindari cap, atau mengeluarkan field
tersegel. Delegasi level fungsi menghentikan fungsi yang tidak diberikan;
ia tidak membandingkan intent yang ditampilkan dengan bundle sebenarnya.

### Yang kami bangun
TwoDoor melapisi mesin kebijakan berbasis mandat di atas member delegation
T3, ditegakkan oleh contract Rust→WASM di dalam enclave T3N
(contract `z:5bc906a77329818a46cec97469b22aa3d55fd0b6:twodoor`,
contract_id 1299, hidup di testnet T3N):

1. **Mandat** — pemilik menyimpan jenis aksi, target, field data yang
   diizinkan, cap per aksi dan harian, expiry, batas nesting/jumlah aksi,
   dan field tersegel di enclave. Terbatas cakupan, kedaluwarsa, bisa dicabut.
2. **Canonicalizer call-tree** — agen mengusulkan `{displayed, actual,
   nonce}`; contract meratakan pohon aktual secara rekursif (anak aksi tidak
   dapat jalan bebas) dan meng-hash ringkasan kanonis kedua sisi.
3. **Mesin kebijakan** — cek identitas terhadap DID agen yang diberi izin,
   kesamaan hash displayed-vs-actual, allowlist, cap, velocity harian,
   expiry, replay nonce, batas struktural. Pelanggaran apa pun ditolak
   sebelum efek apa pun, dengan kode alasan yang bisa dibaca mesin.
4. **Eksekusi tersegel** — nilai tersegel (mis. detail bank vendor)
   disuntikkan hanya di dalam enclave; agen menerima keputusan dan receipt,
   tidak pernah nilainya. Contract tidak mengimpor egress HTTP.
5. **Receipt berantai hash** — setiap usulan, yang diizinkan dan yang
   ditolak, disegel ke rantai audit anti-tamper yang bisa diverifikasi
   pemilik secara offline (`tools/verify_receipts.py`, termasuk demo
   deteksi tamper).

### Cara memakai Terminal 3
- Agen milik organisasi dengan DID `did:t3n`, key dibuat di dalam TEE,
  autentikasi stateless dengan API key-nya sendiri.
- Member delegation memberi agen tepat satu fungsi, `propose`; fungsi yang
  tidak diberikan ditolak node (HTTP 403) sebelum kode contract jalan.
  Revokasi adalah penulisan dokumen penuh `grants: []`.
- Contract TEE Rust→WASM di testnet T3N mengontrol aksi sensitif dan
  menolak permintaan tak berwenang di dalam enclave.
- Tenant map menyimpan mandat/state dengan aturan reader/writer khusus
  contract.

### Bukti yang sudah dieksekusi (live di testnet T3N, 2026-12-15)
Bukti di `testnet-evidence/` di repo:
- Bundle jujur $50: diizinkan, tereksekusi, receipt tersegel
  (displayed_hash == actual_hash).
- Bundle hasil prompt injection (tampilan $50, drain tersembunyi +$900):
  ditolak dengan `DISPLAY_MISMATCH_HIDDEN_ACTION`, `TARGET_NOT_ALLOWED:…`,
  `PER_ACTION_CAP_EXCEEDED`, `DAILY_CAP_EXCEEDED` — nol efek baru.
- Bundle cap-split (3 × $90): ditolak, `DAILY_CAP_EXCEEDED`.
- `get-receipt` tanpa izin via key agen: ditolak HTTP 403.
- Rantai receipt (7 receipt, penolakan termasuk) terverifikasi offline;
  mengubah receipt yang ditolak terdeteksi.
- Setelah revokasi, `propose` agen ditolak HTTP 403.
Lokal: 16/16 bundle korpus serangan ditolak, 13 tes Python dan 12 tes Rust
lulus, hash kanonis identik byte-per-byte antara Python/Rust.

### Tautan
- Repo: https://github.com/Lexa499/twodoor
- Video demo: (terlampir)
- Contract: `z:5bc906a77329818a46cec97469b22aa3d55fd0b6:twodoor` (id 1299)

### Selanjutnya
Template mandat per vertikal (pembayaran, booking, akses data), server MCP
agar framework agen apa pun mendapat TwoDoor lewat konfigurasi, SDK
verifikasi receipt untuk pemilik dan auditor, dan korpus serangan publik
berisi bundle display-vs-signed yang wajib ditolak mesin. Micro-grant ini
mendanai kredit API dan infrastruktur untuk memperkuat jalur itu.
