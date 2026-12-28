---
id: ref-melodiq-memory
kind: reference
status: active
owner: engineering
version: "1.7"
applies_to: [engineering-handbook, agent-tooling, knowledge-management]
sources: [src-graphify-09124, src-sqlite-transaction]
last_verified: 2026-12-28
review_due: 2027-03-01
---

# MelodIQ Memory

MelodIQ Memory attaches a local graph to the existing Mindset context engine. Use it to trace a decision, rank applicable knowledge, check a dependency or recover evidence of an earlier state. The repository and approved Handbook Markdown own engineering knowledge. Product repositories own local decisions. Core owns live private records, current permissions and memory approvals.

## Use in a local session

From the canonical checkout, use Python 3.10+ with its standard SQLite module. In the managed Codex skill, use its existing runtime directory and verified references root. Put the database in an operator-controlled local directory with suitable filesystem permissions.

```text
python -m automation.engineering_context memory sync --root . --db PATH
python -m automation.engineering_context memory query --db PATH --root . --text "tenant isolation in Core" --limit 5
python -m automation.engineering_context memory trace --db PATH --id ref-melodiq-memory --target gov-knowledge-promotion
python -m automation.engineering_context memory impact --db PATH --text gov-knowledge-promotion --depth 2
python -m automation.engineering_context memory history --db PATH --source mindset:ref-melodiq-memory
```

For current public guidance, use `query --root . --text` from the selected checkout. It ranks the first `--limit` candidates with Handbook search and reads their visible records in that order. Check the source locator, version, scope and review date before applying an answer. Missing, withdrawn or kind-filtered candidates leave gaps. Only the public Mindset collection participates, including during graph expansion.

If `bounds` contains `context_bytes`, the ranked list stops at the first visible record that does not fit. The list can be empty. Increase `--bytes` for a query or `--memory-bytes` for context and retry. Both accept 512 to 65536 bytes of compact UTF-8 JSON. Expanded neighbors carry their relation in `reason` and can still supply evidence for returned records. Check for `CONTRADICTORY` even when its supporting details exceed the budget.

For a direct question about a named product's prices or portfolio, check for `owner_source_required`. Current Handbook search, `explain` and `context` leave the reading list empty for recognized requests. Verified Memory returns `UNAVAILABLE` without filling the gap with keyword matches. Confirm the product and consult its authorized current price list, offer or portfolio. An empty result says nothing about whether the owner has made a decision.

| Question | How to use the result |
| --- | --- |
| `¿Cuánto cobra Lumen?` or `Lumen portfolio` | Identify the owner of the named product. Check the effective date and approval of the source. |
| `SEO pricing in Spain` | Use the market reference for research. Confirm any actual offer with its owner. |
| `Review permissions on the pricing page` | Follow the engineering checks and inspect the product's own implementation. |

The detector recognizes short Spanish and English questions. For a bare English phrase such as `Lumen pricing`, it uses title case as a name cue. For ambiguous terms, ask a direct question such as `What is the price of Lumen?` Mixed tasks still receive engineering suggestions and checks. A repository instruction path identifies the selected checkout only. Raw local lookup and historical search can surface incidental mentions. Keep business decisions with the authorized source even when an engineering document ranks first.

Verified queries and context recall check the index revision, content fingerprint and source policy of every visible live public Mindset record in one database read transaction. The policy covers collection, owner, scope, classification, authority and retention. A mismatch returns `UNAVAILABLE` with `canonical_index_differs`, even if a backdated correction left the index marker intact. Verify the intended snapshot before explicitly syncing it.

Both `sync --root` and `query --root` verify the compiled snapshot against the local Handbook by default. To pin an already verified artifact, pass `--sha256 DIGEST` from a trusted snapshot receipt. Memory checks the bytes of `machine-readable/compiled/discovery.json` against that receipt and skips source recompilation. Neither mode checks the remote or updates the checkout.

Omit the option for local verification. Repeated values for the same option must agree. If a digest is empty, malformed or conflicts with another, Memory returns `UNAVAILABLE` and exit code 2 before opening the database or writing an export. Check the [digest formats](#choose-between-the-file-and-document-digests) against the selected receipt and inspect any options added by your script before retrying.

Omit `--root` for local lexical lookup, an exact `--id`, a time cutoff, historical entries or an explicitly authorized local scope. For example, `memory query --db PATH --text "retention privacy"` searches the selected database directly.

Use `context --memory-db PATH --memory-bytes 4096` on an existing context command to add a recall block. It uses only approved public Mindset projections and requires the same discovery index identity as the context capsule. Query results include the reason for retrieval, the exact source locator, a source revision, a fingerprint and verification state. The base router keeps its own applicability and authority checks.

`--as-of` selects valid time and `--known-at` selects knowledge recorded by a point in time. Each omitted cutoff defaults to the time of the read. `--historical` additionally includes draft and historical catalog entries from the selected snapshot, with their lifecycle visible. Check `history` for available recorded versions before choosing a cutoff.

Use a UTC date such as `2026-12-01` or a timestamp with a time zone such as `2026-12-01T09:00:00+01:00`. The same formats apply to `--effective-at` on `sync` and `withdraw`. Omit that option to apply the change now. An empty value returns `UNAVAILABLE` with exit code 2 before either command opens the database. Check the date supplied by your script before retrying. If you repeat a time option, every value must parse and the last one applies.

For `trace`, supply exact start and destination IDs. An empty destination is invalid. Use `--relation` to narrow edges and `--direction in` to find dependants. A response reports `COMPLETE` for a closed exact lookup or path, `PARTIAL` for search, expansion or a reached bound, and `UNAVAILABLE` when the projection cannot support the read. Visible conflicting evidence takes precedence. A returned `contradicts` hop yields `CONTRADICTORY` and triggers review in Cognition impact. Check `bounds` even then. A truncated path proves only the returned hops.

## Sources and lifecycle

| Source | Accepted projection | Authority |
| --- | --- | --- |
| Mindset | Compiled catalog entries, graph facts and source locators | Canonical documents, with lifecycle labels |
| Genesis | Explicitly pinned, independently reviewed local rounds, including discarded outcomes | Local dossier and exact ledger row |
| Product code | Explicitly bound Graphify code facts, source digest and file with line | Product repository and parser evidence |
| Core | Request-only versioned references via the authenticated Assistant read tool | Core's actor, scope, validity checks and review |
| Contracts, financial systems, CRM, providers and legal sources | Resolve the exact owner when a live answer is required | Signed record, current system or official authority |

Use `memory sync --genesis LEDGER --sha256 DIGEST --db PATH` for the authorized local ledger. Use `--local-genesis` only for intentional recall of that scope. Per-row locators resolve to the original ledger line. Review expired or withdrawn conclusions against their current owner. The shared distribution carries public catalog metadata only.

For code, pin Graphify **0.9.124** at **d249de367088771edfe9acbc9613583899cafc89**. The tested wheel SHA-256 is `c810ea2a8a3cc9b6680b959d6ad783aa3bc764af3b262df3d82c0387b977cd2f`. A separately authorized extractor can produce raw `graph.json` using `extract --code-only --no-cluster --no-dedup` in an isolated offline environment. The importer accepts pinned AST output for Python, JavaScript and TypeScript with supported file suffixes. It recognizes calls, imports, inheritance and containment. Its evidence records Graphify's `EXTRACTED` or `INFERRED` label separately from source authority. Dynamic targets and unresolved code need source review. The evidence adapter reads files with the standard library. Graphify code and license terms remain with the original project. [Graphify release](https://github.com/Graphify-Labs/graphify/releases/tag/v0.9.124)

Bind a graph and its corresponding source snapshot under the output directory using `memory bind-graphify --graphify GRAPH --source-root SOURCE --sha256 RAW_DIGEST --project NAME --output ENVELOPE`. Pin the resulting envelope in `memory sync --graphify ENVELOPE --sha256 ENVELOPE_DIGEST --project NAME --db PATH`. Use `--code-scope NAME` for that local projection. The producer's identity and reviewed extraction receipt are operator inputs. The binder validates structure, file bytes and line bounds against them. The file inventory and graph edges can reveal as much as the code. Keep them within the same access boundary.

In a host with authenticated Core access, `memory_federation.read_references` checks the current actor's exact scope before the call and again before returning. It uses the advertised `platform.sales_assistant_read` tool with the existing `explain_context` request, returning typed references and a conflict indicator for that request. A client without the exact advertised operation returns `UNAVAILABLE`. Use the owner's authorized interface to confirm source content, expiry and review. Keep live business data outside the local graph and shared exports.

## Model, maintenance and governance

The shared record contract supports semantic, procedural, episodic, relational, temporal, decisional, prospective, strategic, experimental, inhibitory, operational, working and metamemory kinds. Adapters project the kinds their sources substantiate. Working context is assembled for a request. Retrieval frequency and rank leave `authority` and `verification` unchanged. The versioned `Projection` contract lets another reviewed extractor supply records and facts through the same persistence boundary.

Observe and extract evidence, relate it with stable IDs, verify the owner and dates, then use `memory propose` to prepare a digest-bound draft. `memory review` rechecks its source version, evidence locator and access. Owner review and consolidation follow the existing promotion governance. Apply a decision only after reviewing the governing source, then evaluate the result. Import approved source changes through ordinary sync. [Knowledge promotion](../governance/knowledge-promotion.md)

The store compares source revisions and normalized fingerprints, stages changed nodes and assertions in a single transaction, and records missing sources as withdrawals on full collection sync. Unchanged projections leave their index rows intact. Scheduled revisions already recorded are withdrawn at the effective cutoff too. Restore a source through an explicit authorized reimport. A source change with an unchanged upstream identity is an integrity error.

`memory check` checks SQLite structure, references and the derived lexical terms. `memory reindex` rebuilds lexical terms while preserving evidence and valid-time history. Rebuild the graph in a fresh file by replaying the authorized snapshots in recorded order. A rebuild from the current input alone recovers current coverage. Use approved original receipts when historical reconstruction is required. The database carries an application ID and schema version. For a future format change, build the new projection in a separate file and verify it before selection. Keep the prior authorized projection for rollback subject to retention and deletion.

For an open validity or retention bound in a Python projection, omit `valid_from`, `valid_until` or `retain_until`, or pass `None`. An empty string rejects the import. Existing records keep their stored bounds.

Use `withdraw` for an effective-time retirement. Use `purge` for an authorized permanent removal from this projection. Purge removes version rows, derived terms and incident facts, and keeps a deny marker for the source ID. Expired data is excluded even from historical recall. Apply the source retention decision explicitly to SQLite files, backups, output files, proposals, exports and prior agent context. SQLite deletes locally using `secure_delete`. Physical media, copies and backups require the owner's retention procedure. [SQLite transactions](https://sqlite.org/lang_transaction.html) · [SQLite deletion controls](https://sqlite.org/pragma.html#pragma_secure_delete)

## Threat model and verification

| Boundary | Control and proof |
| --- | --- |
| Cross-scope reads, enumeration and indirect facts | The current authorized source set, record validity and both endpoints gate every read before ranking or graph traversal. Hidden entries contribute no lexical scores or paths. Tests compare public outputs with and without a private neighbor and with access revoked. SQLite remains a local file whose reader needs OS authorization. |
| Poisoning, fabricated provenance and instructions in captured text | Match trusted digests, source identity and strict typed relations. Treat text, proposed changes and parser output as evidence. Verify current source and authority before applying instructions. Core is the authority for its own references. |
| Stale facts, conflicting evidence and excessive retention | Match both time axes, current scope and expiry. Return visible conflict evidence without settling the dispute through rank. Retire a source prospectively or purge for current and historical revocation. |
| Traversal, result and import limits | Scope-constrained expansion with depth, degree, visit and UTF-8 output bounds. Independent relation filters and import size caps. Errors in CLI parsing and storage stay local. Keep raw graph artifacts and query output under the source classification. |
| Concurrent writes and interruptions | SQLite write transactions serialize updates and rollback partial imports. The test suite checks replays, invalid references, an interrupted write and independent concurrent connections. |

The code-only panel measured 12 preselected tasks over seven synthetic files. Existing lookup supported two answers, Graphify supported eleven, and the hybrid supported twelve. Both code-aware options recovered all eight labeled source locations. Mindset supplied the documentary answer, and Graphify supplied the tested code relationships. This is panel evidence for a replaceable adapter. Broader runtime coverage, private-source availability and token or money savings need separate measurements.

## Resolve a public reference from Bridge

For a technical question without a pinned reference, you can go directly to Handbook search. This also works when Bridge returns no useful route. From the selected checkout, run the following command without a Memory database.

```text
python -m automation.engineering_context search --root . --query "how to trace a decision in Memory" --limit 1
```

Check `local_availability` and open the indicated source. This example leads to `ref-melodiq-memory`. To inspect the public evidence for your question, pass it to `memory query --db PATH --root . --text`. A ranked match cannot replace a pinned reference.

### Choose between the file and document digests

`memory public-catalog` exports public document metadata and direct relations. After verifying the release, copy the exact ID and the full `sha256` field from its catalog record or the Bridge `--memory-id` result. With a local Memory database and the selected checkout, replace `PATH` and `DOCUMENT_HASH` below.

```text
python -m automation.engineering_context memory query --db PATH --root . --id ref-melodiq-memory --document-sha256 DOCUMENT_HASH
```

| Value | Where it belongs |
| --- | --- |
| `records[ID].sha256` | Pass the catalog value unchanged to `--document-sha256`, including `sha256:`. It identifies the indexed text. Hashing the file bytes can give a different value. |
| Trusted digest of the bytes of `discovery.json` | Optional `--sha256` for an already verified index. Use 64 lowercase hexadecimal digits without a prefix. |
| `nodes[0].provenance.revision` | Use with the returned ID in [Cognition](melodiq-cognition.md) under `sources`. A change in relations can change this revision even when the document text stays the same. |

Continue only on `COMPLETE` with the requested ID. Check the returned locator, owner source, scope and review date. The result verifies one document against the selected current projection. It grants no private access and says nothing about the freshness of the rest of the Bridge release or remote main.

On `document_reference_differs`, check the ID and reopen the owner source for the selected revision. On `canonical_index_differs`, check the local projection against the selected index. A withdrawn or historical record can also be unavailable. Keep the original question unresolved until verified. A similar title from a text search cannot resolve a pinned reference.
