"""Opt-in commands for MelodIQ Memory and the existing context router."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path

from .canonical import canonical_json, load_json_with_unique_members, stable_hash
from .memory_contract import Access, MEMORY_KINDS, RELATIONS, now, when

PROPOSAL_SCHEMA = "melodiq-memory/proposal/v1"
PROMOTION_OWNER = "governance/knowledge-promotion.md"


def _time_option(values: list[str] | None) -> str | None:
    """Validate every occurrence and preserve the CLI's last-value precedence."""
    selected = None
    for value in values or ():
        selected = when(value)
    return selected


def _pin_option(values: list[str] | None, *, document: bool = False) -> str | None:
    """A repeated selection must identify the same input every time."""
    if values is None:
        return None
    from .memory_sources import HEX

    flag = "--document-sha256" if document else "--sha256"
    prefix = "sha256:" if document else ""
    if len(set(values)) != 1:
        raise ValueError(f"Provide one consistent value for {flag}.")
    value = values[0]
    if not value.startswith(prefix) or not HEX.fullmatch(value[len(prefix):]):
        raise ValueError(f"Provide {flag} as {prefix}<64 lowercase hex digits>.")
    return value


def _sync(args) -> dict:
    from .memory_sources import GENESIS, MINDSET, genesis_projections, mindset_index, mindset_projections
    from .memory_store import MemoryStore

    observed = now()
    effective = _time_option(args.effective_at) or observed
    if args.root:
        entries = mindset_projections(mindset_index(args.root, expected=args.sha256),
                                      observed=observed, effective=effective)
        collection = MINDSET
    else:
        if not args.sha256:
            raise ValueError("an explicit SHA-256 is required for imported evidence")
        if args.genesis:
            entries = genesis_projections(args.genesis, args.sha256, observed=observed, effective=effective)
            collection = GENESIS
        else:
            from .memory_graphify import graphify_projections

            if not args.project:
                raise ValueError("select a local project scope for code evidence")
            entries = graphify_projections(args.graphify, args.sha256, args.project,
                                           observed=observed, effective=effective)
            collection = "code." + args.project
    with MemoryStore(args.db, writable=True) as db:
        return {"schema": "melodiq-memory/sync/v1", "collection": collection, "input_sha256": args.sha256,
                **db.sync(entries, collection=collection, effective_at=effective)}


def _export(args) -> dict:
    if args.memory_command == "public-catalog":
        from .memory_sources import mindset_index, public_catalog

        payload = public_catalog(mindset_index(args.root))
    else:
        from .memory_graphify import INPUT_LIMIT, bind_graphify

        payload = bind_graphify(args.graphify, args.source_root, args.output, args.sha256, args.project)
    raw = canonical_json(payload).encode("utf-8")
    if args.memory_command == "bind-graphify" and len(raw) > INPUT_LIMIT:
        raise ValueError("Graphify envelope exceeds its byte budget")
    with args.output.open("xb") as stream:
        stream.write(raw)
    return {"schema": payload["schema"], "scope": payload["scope"], "sha256": sha256(raw).hexdigest(),
            "bytes": len(raw)}


def _access(args) -> Access:
    # Local-only scopes select data already accessible through the operator's DB
    # file. The flags never represent a remote identity or grant Core access.
    from .memory_graphify import PROJECT
    from .memory_sources import GENESIS_SCOPE

    scopes = {GENESIS_SCOPE} if args.local_genesis else set()
    for project in args.code_scope:
        if not PROJECT.fullmatch(project):
            raise ValueError("invalid local code scope")
        scopes.add("code." + project)
    return Access(frozenset(scopes))


def _public_projection(index: dict) -> dict:
    from .memory_sources import MINDSET, MINDSET_INDEX_SOURCE, mindset_projections

    timestamp = now()
    entries = mindset_projections(index, observed=timestamp, effective=timestamp)
    return {"collections": (MINDSET,), "required_revision": (MINDSET_INDEX_SOURCE, index["index_hash"]),
            "expected_fingerprints": {entry.source: entry.fingerprint() for entry in entries},
            "expected_policies": {entry.source: entry.policy() for entry in entries}}


def _public_recall(db, text: str, index: dict, *, reading: list[dict] | None = None, **options) -> dict:
    from .discovery import search
    from .discovery_rules import owner_record_lookup

    # Context can supplement a selected reading, but cannot undo a public search miss.
    # Neither route can supply current product records from the public graph.
    needs_owner = owner_record_lookup(text)
    if reading is None:
        reading = search(index, text, limit=options["limit"])
        text = ""
    seeds = () if needs_owner else tuple(row["id"] for row in reading)
    result = db.query(text if seeds else "", seeds=seeds, **_public_projection(index), **options)
    if needs_owner and "reason" not in result:
        result["reason"] = "owner_source_required"
    return result


def _verified_query(db, args, text: str, **options) -> dict:
    from .memory_contract import IDENTIFIER
    from .memory_sources import mindset_index, public_catalog
    from .memory_store import MAX_QUERY_BYTES

    if args.code_scope or args.local_genesis or args.historical or args.as_of is not None or args.known_at is not None:
        raise ValueError("Use --root for current public Mindset documents only.")
    if len(text.encode("utf-8")) > MAX_QUERY_BYTES or not 1 <= args.limit <= 20:
        raise ValueError("memory query exceeds its input or traversal limits")
    if args.identity is None:
        return _public_recall(db, text, mindset_index(args.root, expected=args.sha256), **options)

    if not IDENTIFIER.fullmatch(text) or args.document_sha256 is None:
        raise ValueError("Provide the public catalog ID and its --document-sha256 sha256:<64 lowercase hex digits>.")
    if args.depth or args.relation or args.direction != "out":
        raise ValueError("Resolve one document without graph traversal, then use trace or impact separately.")
    index = mindset_index(args.root, expected=args.sha256)
    record = public_catalog(index)["records"].get(text)
    matches = record is not None and record["sha256"] == args.document_sha256
    # Even on a miss, check the selected snapshot before reporting a document mismatch.
    result = db.query(text if matches else "", exact_only=True, **_public_projection(index), **options)
    if not matches and "reason" not in result:
        result["reason"] = "document_reference_differs"
    return result


def _recall(args) -> dict:
    from .memory_store import MemoryStore

    as_of = _time_option(getattr(args, "as_of", None))
    known_at = _time_option(getattr(args, "known_at", None))
    with MemoryStore(args.db) as db:
        if args.memory_command == "history":
            return db.history(args.source, access=_access(args), limit=args.limit, byte_budget=args.bytes)
        text = args.identity if args.identity is not None else args.text
        if not text.strip():
            raise ValueError("Provide a non-empty identifier or query text.")
        options = dict(limit=args.limit, depth=args.depth, direction=args.direction,
                       relations=tuple(args.relation), kind=args.kind, byte_budget=args.bytes)
        if args.memory_command == "query":
            if args.sha256 is not None and args.root is None:
                raise ValueError("Provide --root and a trusted discovery digest together.")
            if args.document_sha256 is not None and (args.root is None or args.identity is None):
                raise ValueError("Use --document-sha256 with --root and --id together.")
            if args.root is not None:
                return _verified_query(db, args, text, **options)
        return db.query(text, access=_access(args), as_of=as_of, known_at=known_at,
                        historical=args.historical, target=getattr(args, "target", None),
                        exact_only=args.identity is not None, **options)


def contextual_recall(db_path: Path, text: str, index: dict, reading: list[dict], budget: int) -> dict:
    import sqlite3

    from .memory_store import RESULT_SCHEMA, MemoryStore

    try:
        with MemoryStore(db_path) as db:
            return _public_recall(db, text, index, reading=reading, limit=5, depth=1, byte_budget=budget)
    except (OSError, sqlite3.Error, ValueError):
        return {"schema": RESULT_SCHEMA, "status": "UNAVAILABLE", "reason": "local_projection_unavailable"}


def _maintenance(args) -> dict:
    from .memory_store import MemoryStore

    effective = _time_option(args.effective_at) if args.memory_command == "withdraw" else None
    with MemoryStore(args.db, writable=args.memory_command != "check") as db:
        if args.memory_command == "check":
            return db.integrity()
        if args.memory_command == "reindex":
            return {"rebuilt_terms": db.reindex()}
        if args.memory_command == "withdraw":
            return {"withdrawn": db.withdraw(args.source, effective_at=effective or now())}
        return {"purged": db.purge(args.source)}


def _subject(db, identity: str, access: Access) -> dict | None:
    result = db.query(identity, limit=1, access=access, exact_only=True)
    return next((row for row in result["nodes"] if row["id"] == identity and row["reason"] == "exact_id"), None)


def _proposal(args) -> dict:
    from .memory_store import MemoryStore

    if not args.text.strip() or len(args.text.encode("utf-8")) > 1800:
        raise ValueError("provide a bounded memory proposal")
    with MemoryStore(args.db) as db:
        selected = _subject(db, args.subject, _access(args))
    if not selected:
        return {"schema": PROPOSAL_SCHEMA, "status": "UNAVAILABLE"}
    draft = {"schema": PROPOSAL_SCHEMA, "status": "OWNER_REVIEW_REQUIRED",
             "subject": args.subject, "proposal": args.text, "source": selected["provenance"]["source"],
             "revision": selected["provenance"]["revision"], "evidence": selected["locator"],
             "review_at": PROMOTION_OWNER}
    draft["digest"] = stable_hash(draft)
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(canonical_json(draft))
    return draft


def _review(args) -> dict:
    from .memory_store import MemoryStore

    with args.input.open("rb") as stream:
        raw = stream.read(8193)
    if len(raw) > 8192:
        raise ValueError("memory proposal exceeds the review input limit")
    draft = load_json_with_unique_members(raw.decode("utf-8"), label="memory proposal")
    fingerprint = draft.pop("digest")
    if (draft.get("schema") != PROPOSAL_SCHEMA or draft.get("status") != "OWNER_REVIEW_REQUIRED"
            or stable_hash(draft) != fingerprint):
        raise ValueError("memory proposal identity or review status differs")
    with MemoryStore(args.db) as db:
        selected = _subject(db, draft["subject"], _access(args))
    current = bool(selected and (selected["provenance"]["source"], selected["provenance"]["revision"], selected["locator"]) ==
                   (draft["source"], draft["revision"], draft["evidence"]))
    return {"schema": PROPOSAL_SCHEMA, "status": "OWNER_REVIEW_REQUIRED" if current else "UNAVAILABLE",
            "digest": fingerprint, "review_at": PROMOTION_OWNER}


def _run(args, emit) -> int:
    import sqlite3

    functions = {"sync": _sync, "query": _recall, "trace": _recall, "impact": _recall, "history": _recall,
                 "propose": _proposal, "review": _review, "public-catalog": _export, "bind-graphify": _export}
    try:
        if args.memory_command in {"query", "sync", "bind-graphify"}:
            # Keep the original parsed options available for retries.
            args = argparse.Namespace(**vars(args))
            args.sha256 = _pin_option(args.sha256)
        if args.memory_command == "query":
            args.document_sha256 = _pin_option(args.document_sha256, document=True)
        result = functions.get(args.memory_command, _maintenance)(args)
    except (OSError, sqlite3.Error):
        emit({"ok": False, "status": "UNAVAILABLE", "reason": "Memory storage or input is unavailable."}, args.pretty)
        return 2
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        reason = str(error) if isinstance(error, ValueError) else "Memory input does not match the selected contract."
        emit({"ok": False, "status": "UNAVAILABLE", "reason": reason}, args.pretty)
        return 2
    emit(result, args.pretty)
    return 0 if result.get("ok", True) else 1


def add_memory_commands(sub: argparse._SubParsersAction, emit) -> None:
    memory = sub.add_parser("memory", help="Explicit local Memory import, recall and evidence")
    commands = memory.add_subparsers(dest="memory_command", required=True)

    def access(parser) -> None:
        parser.add_argument("--local-genesis", action="store_true", help="Include the operator's local Genesis projection")
        parser.add_argument("--code-scope", action="append", default=[], help="Include an explicitly selected local code projection")

    for name in ("sync", "query", "trace", "impact", "history", "check", "reindex", "withdraw", "purge", "propose", "review",
                 "public-catalog", "bind-graphify"):
        command = commands.add_parser(name)
        command.add_argument("--pretty", action="store_true")
        command.set_defaults(func=lambda args: _run(args, emit))
        if name in {"public-catalog", "bind-graphify"}:
            command.add_argument("--output", type=Path, required=True)
            if name == "public-catalog":
                command.add_argument("--root", type=Path, required=True)
            else:
                command.add_argument("--graphify", type=Path, required=True)
                command.add_argument("--source-root", type=Path, required=True)
                command.add_argument("--sha256", action="append", required=True, help="Trusted digest of the raw Graphify graph")
                command.add_argument("--project", required=True)
            continue
        command.add_argument("--db", type=Path, required=True)
        if name == "sync":
            source = command.add_mutually_exclusive_group(required=True)
            source.add_argument("--root", type=Path, help="Verified compiled Mindset source root")
            source.add_argument("--genesis", type=Path, help="Sealed local Genesis ledger")
            source.add_argument("--graphify", type=Path, help="Pinned code-only Graphify proof envelope")
            command.add_argument("--sha256", action="append")
            command.add_argument("--project", help="Code projection scope name")
            command.add_argument("--effective-at", action="append")
        elif name in {"query", "trace", "impact"}:
            lookup = command.add_mutually_exclusive_group(required=True)
            lookup.add_argument("--text", help="Stable identifier or query text")
            lookup.add_argument("--id", dest="identity", help="Stable identifier without lexical fallback")
            if name == "query":
                command.add_argument("--root", type=Path, help="Verify public Mindset search or an exact catalog reference")
                command.add_argument("--sha256", action="append", help="Trusted digest of discovery.json under --root")
                command.add_argument("--document-sha256", action="append", help="Public catalog record's sha256 value for --root and --id")
            elif name == "trace":
                command.add_argument("--target", required=True, help="Exact destination ID for a path from an exact start ID")
            access(command)
            command.add_argument("--as-of", action="append")
            command.add_argument("--known-at", action="append")
            command.add_argument("--limit", type=int, default=5)
            command.add_argument("--depth", type=int, default=0 if name == "query" else 3)
            command.add_argument("--direction", choices=("in", "out"), default="in" if name == "impact" else "out")
            command.add_argument("--relation", action="append", choices=sorted(RELATIONS), default=[])
            command.add_argument("--bytes", type=int, default=8192)
            command.add_argument("--kind", choices=sorted(MEMORY_KINDS))
            command.add_argument("--historical", action="store_true")
        elif name == "history":
            access(command)
            command.add_argument("--source", required=True, help="Exact source identity from query provenance")
            command.add_argument("--limit", type=int, default=8)
            command.add_argument("--bytes", type=int, default=8192)
        elif name in {"withdraw", "purge"}:
            command.add_argument("--source", required=True, help="Exact source identity")
            if name == "withdraw":
                command.add_argument("--effective-at", action="append")
        elif name == "propose":
            access(command)
            command.add_argument("--subject", required=True)
            command.add_argument("--text", required=True)
            command.add_argument("--output", type=Path)
        elif name == "review":
            access(command)
            command.add_argument("--input", type=Path, required=True)
