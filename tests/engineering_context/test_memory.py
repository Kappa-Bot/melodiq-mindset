from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import io
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from automation.engineering_context.canonical import canonical_json
from automation.engineering_context.memory_cli import contextual_recall
from automation.engineering_context.memory_contract import Access, Fact, Node, Projection, relation
from automation.engineering_context.memory_federation import CORE_READ_TOOL, read_references
from automation.engineering_context.memory_sources import (
    MINDSET_INDEX_SOURCE, genesis_projections, mindset_index, mindset_projections, public_catalog,
)
from automation.engineering_context.memory_store import MemoryStore

EARLY = "2026-01-03"
LATE = "2026-02-05"
FUTURE = "2026-04-04"
ALPHA = Access(frozenset({"team.alpha"}))
BETA = Access(frozenset({"team.beta"}))


def source(name, *nodes, facts=(), revision="r1", scope="public", at=EARLY, expires=None, collection="test"):
    return Projection(name, collection, revision, "synthetic", scope, "public" if scope == "public" else "scoped",
                      "owner", EARLY, at, nodes, facts, expires)


class MemoryStoreTests(unittest.TestCase):
    def setUp(self):
        area = TemporaryDirectory(prefix="melodiq-memory-")
        self.addCleanup(area.cleanup)
        self.path = Path(area.name) / "projection.sqlite"
        self.time = EARLY
        self.db = MemoryStore(self.path, writable=True, clock=lambda: self.time)
        self.addCleanup(self.db.__exit__)

    def run_memory(self, *args):
        from automation.engineering_context.cli import main

        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["memory", *args, "--db", str(self.path)])
        return code, json.loads(output.getvalue())

    def test_trace_requires_a_destination_and_never_falls_back_to_search(self):
        self.db.sync([source("a", Node("rule:a", "procedural", "Evidence"))])
        for flag, text in (("--id", "rule:a"), ("--text", "Evidence")):
            for target in ("", "   "):
                with self.subTest(flag=flag, target=target):
                    code, response = self.run_memory("trace", flag, text, "--target", target, "--depth", "0")
                    self.assertEqual((code, response["status"]), (2, "UNAVAILABLE"))
                    self.assertFalse(response.get("nodes"))
        self.assertEqual(self.db.query("rule:a", target="rule:a")["status"], "COMPLETE")
        self.assertEqual(self.db.query("rule:a", target="absent")["status"], "UNAVAILABLE")
        self.assertEqual(self.db.query("Evidence")["nodes"][0]["reason"], "lexical")

    def test_trace_reports_only_visible_conflicts_on_the_returned_path(self):
        a, b, c = (Node(key, "semantic", key) for key in ("a", "b", "c"))
        self.db.sync([source("nodes", a, b, c, facts=(relation("a", "requires", "b", "first"),)),
                      source("scoped", facts=(relation("b", "contradicts", "c", "second"),), scope="team.alpha")])
        for start, target, direction in (("a", "c", "out"), ("c", "a", "in")):
            with self.subTest(direction=direction):
                options = dict(target=target, direction=direction, depth=2)
                denied = self.db.query(start, access=BETA, **options)
                self.assertEqual((denied["status"], denied["route"]), ("UNAVAILABLE", []))
                filtered = self.db.query(start, access=ALPHA, relations=("requires",), **options)
                self.assertEqual(filtered["status"], "UNAVAILABLE")
                found = self.db.query(start, access=ALPHA, **options)
                self.assertEqual(found["status"], "CONTRADICTORY")
                self.assertEqual({edge["evidence"] for edge in found["route"]}, {"first", "second"})
                short = self.db.query(start, access=ALPHA, byte_budget=1800, **options)
                self.assertIn("context_bytes", short["bounds"])
                self.assertLessEqual(len(canonical_json(short).encode("utf-8")), 1800)
                self.assertEqual(len(short["route"]), 1)
                self.assertEqual(short["status"], "PARTIAL" if direction == "out" else "CONTRADICTORY")
        self.assertEqual(self.db.query("a", target="b", depth=1, access=ALPHA)["status"], "COMPLETE")

    def test_bounded_expansion_keeps_conflicts_only_between_included_nodes(self):
        nodes = (Node("a", "semantic", "Señal"), Node("b", "semantic", "Change"))
        conflict = relation("a", "contradicts", "b", "private.md")
        self.db.sync([source("docs", *nodes), source("detail", scope="team.alpha", facts=(conflict,))])
        for start, direction in (("a", "out"), ("b", "in")):
            with self.subTest(direction=direction):
                options = dict(direction=direction, depth=1, byte_budget=1700)
                for text, seeds in ((start, ()), ("", ("a", "b"))):
                    result = self.db.query(text, seeds=seeds, access=ALPHA, **options)
                    self.assertEqual({row["id"] for row in result["nodes"]}, {"a", "b"})
                    self.assertEqual((result["facts"], result["bounds"]), ([], ["context_bytes"]))
                    self.assertEqual(result["status"], "CONTRADICTORY")
                    self.assertLessEqual(len(canonical_json(result).encode("utf-8")), 1700)
                    denied = self.db.query(text, seeds=seeds, access=BETA, **options)
                    filtered = self.db.query(text, seeds=seeds, access=ALPHA, relations=("related",), **options)
                    self.assertEqual(denied, filtered)
                    self.assertEqual(denied["status"], "PARTIAL")
                for bound in ({"byte_budget": 1100}, {"limit": 1}):
                    short = self.db.query(start, access=ALPHA, **(options | bound))
                    self.assertEqual([row["id"] for row in short["nodes"]], [start])
                    self.assertEqual(short["status"], "PARTIAL")

    def test_trace_never_emits_an_edge_without_the_starting_node(self):
        first = Node("a", "semantic", "First", "x" * 1000)
        last = Node("b", "semantic", "Last")
        self.db.sync([source("nodes", first, last, facts=(relation("a", "contradicts", "b", "proof"),))])
        result = self.db.query("a", target="b", depth=1, byte_budget=1200)
        self.assertEqual((result["status"], result["nodes"], result["route"]), ("PARTIAL", [], []))
        self.assertIn("context_bytes", result["bounds"])

    def handbook(self, guide="Tenant isolation", other="Operations", *, units=None, status="active"):
        from automation.engineering_context.discovery import build_discovery

        root = self.path.parent
        compiled = root / "machine-readable" / "compiled"
        compiled.mkdir(parents=True, exist_ok=True)
        (root / "guide.md").write_text(f"# {guide}\n", encoding="utf-8")
        (root / "other.md").write_text(f"# {other}\n", encoding="utf-8")
        (compiled.parent / "catalog.yaml").write_text(
            "documents:\n" + "".join(f"  - id: {key}\n    kind: entrypoint\n    path: {key}.md\n"
                                      f"    status: {status}\n    applies_to: [all]\n" for key in ("guide", "other")),
            encoding="utf-8")
        index = build_discovery(root, units=units)
        raw = canonical_json(index).encode()
        (compiled / "discovery.json").write_bytes(raw)
        return index, sha256(raw).hexdigest()

    def test_memory_pin_omission_alone_selects_local_compilation(self):
        index, pin = self.handbook()
        root = self.path.parent
        with patch("automation.engineering_context.memory_sources.verified_compiled_payloads",
                   return_value=({"discovery.json": index}, [])) as compiler:
            for value in ("", " ", "not-a-digest", "0" * 64, False, 0):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    mindset_index(root, expected=value)
            self.assertEqual(mindset_index(root, expected=pin), index)
            compiler.assert_not_called()
            self.assertEqual(mindset_index(root), index)
            compiler.assert_called_once()

    def test_memory_pin_errors_stop_before_loading_or_opening_storage(self):
        root = ("--root", str(self.path.parent))
        pin = "a" * 64
        document = "sha256:" + pin
        with (
            patch("automation.engineering_context.memory_sources.mindset_index", side_effect=AssertionError),
            patch("automation.engineering_context.memory_sources.genesis_projections", side_effect=AssertionError),
            patch("automation.engineering_context.memory_graphify.graphify_projections", side_effect=AssertionError),
            patch("automation.engineering_context.memory_store.MemoryStore", side_effect=AssertionError),
        ):
            for command, option, valid in (
                (("sync", *root), "--sha256", pin),
                (("sync", "--genesis", "ledger.jsonl"), "--sha256", pin),
                (("sync", "--graphify", "graph.json", "--project", "test"), "--sha256", pin),
                (("query", *root, "--text", "isolation"), "--sha256", pin),
                (("query", *root, "--id", "guide"), "--document-sha256", document),
            ):
                for values in (("",), (" ",), ("private-input",), ("A" * 64,), ("", valid),
                               (valid, ""), (valid, valid[:-1] + "b")):
                    args = [arg for value in values for arg in (option, value)]
                    with self.subTest(command=command[0], option=option, values=values):
                        code, result = self.run_memory(*command, *args)
                        self.assertEqual((code, result["status"]), (2, "UNAVAILABLE"))
                        self.assertIn(option, result["reason"])
                        self.assertNotIn("private-input", result["reason"])

    def test_memory_pin_conflict_stops_graphify_before_export(self):
        from automation.engineering_context.cli import main

        path = self.path.parent / "envelope.json"
        output = io.StringIO()
        with patch("automation.engineering_context.memory_graphify.bind_graphify", side_effect=AssertionError), \
                redirect_stdout(output):
            code = main(["memory", "bind-graphify", "--graphify", "graph.json", "--source-root", ".",
                         "--output", str(path), "--project", "test", "--sha256", "a" * 64, "--sha256", "b" * 64])
        self.assertEqual((code, json.loads(output.getvalue())["status"]), (2, "UNAVAILABLE"))
        self.assertFalse(path.exists())

    def test_memory_pin_identical_repeats_keep_the_original_receipt_and_reference(self):
        from automation.engineering_context.cli import build_parser

        index, pin = self.handbook()
        root = ("--root", str(self.path.parent), "--sha256", pin, "--sha256=" + pin)
        options = build_parser().parse_args(["memory", "sync", "--db", str(self.path), *root])
        for _ in range(2):
            output = io.StringIO()
            with redirect_stdout(output):
                code = options.func(options)
            self.assertEqual((code, json.loads(output.getvalue())["input_sha256"]), (0, pin))
        document = public_catalog(index)["records"]["guide"]["sha256"]
        code, result = self.run_memory("query", *root, "--id", "guide",
                                       "--document-sha256", document, "--document-sha256=" + document)
        self.assertEqual((code, result["status"], result["nodes"][0]["id"]), (0, "COMPLETE", "guide"))

    def test_verified_memory_query_uses_the_pinned_public_order_without_lexical_backfill(self):
        index, pin = self.handbook()
        entries = mindset_projections(index, observed=EARLY, effective=EARLY)
        marker = next(item for item in entries if item.source == MINDSET_INDEX_SOURCE)
        outside = source("external", Node("local", "semantic", "Tenant isolation"),
                         facts=(relation("local", "requires", "guide", "external-link"),))
        self.db.sync([item for item in entries if item != marker] + [outside])
        options = ("query", "--root", str(self.path.parent), "--sha256", pin, "--text", "tenant isolation")
        self.assertEqual(self.run_memory(*options)[1]["reason"], "canonical_index_differs")
        self.db.sync([marker])
        code, result = self.run_memory(*options, "--depth", "1", "--direction", "in")
        self.assertEqual((code, result["status"]), (0, "PARTIAL"))
        self.assertEqual([(n["id"], n["reason"]) for n in result["nodes"]], [("guide", "mindset_route")])
        self.assertFalse(result["facts"])
        self.assertEqual(self.run_memory(*options, "--kind", "operational")[1]["nodes"], [])
        self.assertEqual(self.run_memory(*options[:-1], "local")[1]["nodes"], [])
        self.assertEqual(self.run_memory(*options[:-1], "memory:mindset-index")[1]["nodes"], [])
        self.assertEqual(self.run_memory(*options, "--bytes", "512")[1]["bounds"], ["context_bytes"])
        bad_pin = (*options[:4], "0" * 64, *options[5:])
        self.assertEqual(self.run_memory(*bad_pin)[0], 2)
        self.db.withdraw("mindset:guide", effective_at=LATE)
        self.assertEqual(self.run_memory(*options)[1]["status"], "UNAVAILABLE")
        self.assertEqual(self.run_memory("query", "--text", "tenant isolation")[1]["nodes"][0]["id"], "local")

    def test_public_document_pin_resolves_the_current_revision_for_cognition(self):
        from automation.engineering_context.cognition_cli import evaluate
        from automation.engineering_context.cognition_contracts import REQUEST_SCHEMA, Request

        def recall(revision):
            request = Request.parse({"schema": REQUEST_SCHEMA, "id": "public-check", "operation": "recall",
                                     "sources": [{"id": "guide", "revision": revision}], "payload": {}})
            return evaluate(request, self.db)["sources"][0]["status"]

        index, pin = self.handbook()
        document = public_catalog(index)["records"]["guide"]["sha256"]
        options = ("query", "--root", str(self.path.parent), "--sha256", pin, "--id", "guide",
                   "--document-sha256", document)
        entries = mindset_projections(index, observed=EARLY, effective=EARLY)
        self.db.sync(entries)
        code, result = self.run_memory(*options)
        self.assertEqual((code, result["status"]), (0, "COMPLETE"))
        node, = result["nodes"]
        self.assertEqual((node["id"], node["locator"], node["reason"]), ("guide", "guide.md@" + document, "exact_id"))
        revision = node["provenance"]["revision"]
        self.assertEqual(recall(document), "UNAVAILABLE")
        self.assertEqual(recall(revision), "CURRENT")
        self.assertEqual(self.run_memory(*options, "--bytes", "512")[1]["nodes"], [])
        self.assertEqual(self.run_memory(*options, "--kind", "operational")[1]["nodes"], [])

        # Same document text, different graph. An old document pin cannot select an old relation.
        revised, new_pin = self.handbook(units={"extra": {"source": "guide"}})
        self.assertEqual(public_catalog(revised)["records"]["guide"]["sha256"], document)
        current = (*options[:4], new_pin, *options[5:])
        self.assertEqual(self.run_memory(*current)[1]["reason"], "canonical_index_differs")
        self.time = LATE
        self.db.sync(mindset_projections(revised, observed=EARLY, effective=LATE))
        self.assertEqual(recall(revision), "UNAVAILABLE")
        self.assertEqual(self.run_memory(*options)[0], 2)
        fresh, = self.run_memory(*current)[1]["nodes"]
        self.assertEqual(recall(fresh["provenance"]["revision"]), "CURRENT")

    def test_public_document_pin_never_falls_back_to_other_records(self):
        index, pin = self.handbook()
        records = public_catalog(index)["records"]
        digest = records["guide"]["sha256"]
        entries = mindset_projections(index, observed=EARLY, effective=EARLY)
        self.db.sync(entries + [source("external", Node("outside", "semantic", "Tenant isolation")),
                                source("secret", Node("hidden", "semantic", "Private sentinel"), scope="team.alpha")])
        options = ("query", "--root", str(self.path.parent), "--sha256", pin, "--id")
        for key in ("other", "guide.md", "tenant", "memory:mindset-index", "outside", "hidden"):
            with self.subTest(key=key):
                code, result = self.run_memory(*options, key, "--document-sha256", digest)
                self.assertEqual((code, result["status"], result["reason"]), (0, "UNAVAILABLE", "document_reference_differs"))
                self.assertFalse(result["nodes"] or result["facts"] or result["route"])
        self.db.withdraw("mindset:guide", effective_at=LATE)
        self.assertEqual(self.run_memory(*options, "guide", "--document-sha256", digest)[1]["nodes"], [])
        self.db.withdraw(MINDSET_INDEX_SOURCE, effective_at=LATE)
        result = self.run_memory(*options, "other", "--document-sha256", digest)[1]
        self.assertEqual(result["reason"], "canonical_index_differs")

    def test_public_document_pin_respects_lifecycle_and_checks_other_live_sources(self):
        for at, status, expected in ((EARLY, "accepted", "COMPLETE"), (LATE, "superseded", "UNAVAILABLE")):
            self.time = at
            index, pin = self.handbook(status=status)
            entries = mindset_projections(index, observed=EARLY, effective=at)
            self.db.sync(entries)
            digest = public_catalog(index)["records"]["guide"]["sha256"]
            options = ("query", "--root", str(self.path.parent), "--sha256", pin, "--id", "guide",
                       "--document-sha256", digest)
            result = self.run_memory(*options)[1]
            self.assertEqual(result["status"], expected)
            if status == "accepted":
                other = next(item for item in entries if item.source == "mindset:other")
                self.db.sync([replace(other, revision="unrelated-correction")])
                self.assertEqual(self.run_memory(*options)[1]["reason"], "canonical_index_differs")
            else:
                self.assertFalse(result["nodes"] or result["facts"])

    def test_public_document_pin_rejects_policy_drift_even_with_identical_content(self):
        index, pin = self.handbook()
        entries = mindset_projections(index, observed=EARLY, effective=EARLY)
        digest = public_catalog(index)["records"]["guide"]["sha256"]
        options = ("query", "--root", str(self.path.parent), "--sha256", pin)
        for target, policy in (("mindset:guide", {"authority": "proposal"}),
                               ("mindset:other", {"owner": "alternate"}),
                               (MINDSET_INDEX_SOURCE, {"scope": "local.lab"}),
                               ("mindset:guide", {"retain_until": "2099-01-01"})):
            with self.subTest(target=target, policy=policy), TemporaryDirectory() as area:
                path = Path(area) / "policy.db"
                with MemoryStore(path, writable=True) as db:
                    db.sync([replace(item, **policy) if item.source == target else item for item in entries])
                    self.assertTrue(db.query("guide", exact_only=True)["nodes"])
                with patch.object(self, "path", path):
                    _, exact = self.run_memory(*options, "--id", "guide", "--document-sha256", digest)
                    _, ranked = self.run_memory(*options, "--text", "tenant isolation")
                context = contextual_recall(path, "guide", index, [{"id": "guide"}], 4096)
                for result in (exact, ranked, context):
                    self.assertEqual((result["status"], result.get("reason")), ("UNAVAILABLE", "canonical_index_differs"))
                    self.assertFalse(result["nodes"] or result["facts"] or result["route"])

    def test_public_document_pin_rejects_ambiguous_or_malformed_requests_before_loading(self):
        root = ("--root", str(self.path.parent))
        exact = (*root, "--id", "guide")
        document = ("--document-sha256", "sha256:" + "a" * 64)
        cases = [("--id", "guide", *document), (*root, "--text", "guide", *document)]
        for invalid in ("", "a" * 64, "sha256:", "sha256:" + "g" * 64):
            cases.append((*exact, document[0], invalid))
        for extra in (("--local-genesis",), ("--code-scope", "test"), ("--as-of", EARLY), ("--known-at", EARLY),
                      ("--historical",), ("--depth", "1"), ("--direction", "in"), ("--relation", "requires")):
            cases.append((*exact, *document, *extra))
        with patch("automation.engineering_context.memory_sources.mindset_index") as loader:
            for args in cases:
                with self.subTest(args=args):
                    self.assertEqual(self.run_memory("query", *args)[0], 2)
            loader.assert_not_called()

    def test_verified_memory_query_preserves_order_and_checks_relationships(self):
        index, pin = self.handbook(guide="Isolation", other="Tenant isolation")
        entries = mindset_projections(index, observed=EARLY, effective=EARLY)
        self.db.sync(entries)
        options = ("query", "--root", str(self.path.parent), "--sha256", pin, "--text", "tenant isolation")
        self.assertEqual([n["id"] for n in self.run_memory(*options)[1]["nodes"]], ["other", "guide"])
        other = next(item for item in entries if item.source == "mindset:other")
        self.db.sync([replace(other, revision="other-edges", effective_at=LATE,
                              facts=(relation("other", "requires", "guide", "different-edge"),))])
        _, response = self.run_memory(*options, "--depth", "1")
        self.assertEqual(response["reason"], "canonical_index_differs")
        self.assertFalse(response["facts"])

    def test_owner_record_recall_avoids_public_backfill_and_keeps_integrity_checks(self):
        index, pin = self.handbook(guide="Agurto prices", other="Library portfolio")
        self.db.sync(mindset_projections(index, observed=EARLY, effective=EARLY))
        self.db.sync([source("private", Node("secret", "semantic", "Agurto Library private sentinel"),
                             scope="team.alpha")])
        options = ("query", "--root", str(self.path.parent), "--sha256", pin, "--text")
        for query in ("Agurto prices", "cartera de Library", "¿Me puedes mostrar los precios de Agurto?",
                      "What does Agurto charge?", "¿Qué hay en la cartera de Library?", "What's in Library’s portfolio?"):
            with self.subTest(query=query):
                self.assertTrue(self.run_memory("query", "--text", query)[1]["nodes"])
                code, public = self.run_memory(*options, query)
                self.assertEqual(code, 0)
                for response in (public, contextual_recall(self.path, query, index, [], 4096)):
                    self.assertEqual((response["status"], response["reason"]), ("UNAVAILABLE", "owner_source_required"))
                    self.assertFalse(response["nodes"] or response["facts"])
                    self.assertNotIn("sentinel", canonical_json(response))
        self.assertEqual(self.run_memory(*options[:4], "0" * 64, "--text", "Agurto prices")[0], 2)
        self.db.withdraw(MINDSET_INDEX_SOURCE, effective_at=LATE)
        for query in ("Agurto prices", "What projects are in Library’s portfolio?"):
            result = self.run_memory(*options, query)[1]
            self.assertEqual(result["reason"], "canonical_index_differs")

    def test_verified_memory_query_rejects_mixed_effective_revisions_despite_a_matching_marker(self):
        first, _ = self.handbook()
        scheduled, _ = self.handbook(other="Later operations")
        correction, _ = self.handbook(guide="Interim correction")
        for index, at in ((first, EARLY), (scheduled, FUTURE), (correction, LATE)):
            self.db.sync(mindset_projections(index, observed=EARLY, effective=at),
                         collection="mindset", effective_at=at)
        self.time = FUTURE
        _, pin = self.handbook(other="Later operations")
        marker = self.db.query("memory:mindset-index")["nodes"][0]
        self.assertEqual(marker["provenance"]["revision"], scheduled["index_hash"])
        self.assertEqual(self.db.query("guide")["nodes"][0]["title"], "Interim correction")
        _, result = self.run_memory("query", "--root", str(self.path.parent), "--sha256", pin, "--text", "guide")
        context = contextual_recall(self.path, "guide", scheduled, [{"id": "guide"}], 4096)
        for output in (result, context):
            self.assertEqual((output["status"], output["nodes"], output["facts"]), ("UNAVAILABLE", [], []))
            self.assertEqual(output["reason"], "canonical_index_differs")

    def test_verified_memory_query_rejects_mixed_scopes_and_invalid_controls(self):
        options = ("query", "--root", str(self.path.parent), "--text", "policy")
        with patch("automation.engineering_context.memory_sources.mindset_index") as loader:
            for extra in (("--code-scope", "test"), ("--local-genesis",), ("--historical",),
                          ("--as-of", EARLY), ("--known-at", EARLY), ("--sha256", "")):
                with self.subTest(extra=extra):
                    self.assertEqual(self.run_memory(*options, *extra)[0], 2)
            self.assertEqual(self.run_memory(*options[:-1], "ñ" * 1025)[0], 2)
            self.assertEqual(self.run_memory(*options[:-1], "  ")[0], 2)
            self.assertEqual(self.run_memory(*options[:3], "--id", "guide")[0], 2)
            self.assertEqual(self.run_memory(*options, "--limit", "21")[0], 2)
            self.assertEqual(self.run_memory("query", "--text", "policy", "--sha256", "0" * 64)[0], 2)
            loader.assert_not_called()

    def test_explicit_time_cutoffs_never_fall_back_to_current_evidence(self):
        a, b = Node("a", "temporal", "Prior"), Node("b", "temporal", "Current")
        self.db.sync([source("doc", a, b, facts=(relation("a", "requires", "b", "proof"),))])
        for flag in ("--as-of", "--known-at"):
            for command in (("query", "--id", "a"), ("impact", "--id", "b"),
                            ("trace", "--id", "a", "--target", "b")):
                with self.subTest(command=command, flag=flag):
                    code, response = self.run_memory(*command, flag, "")
                    self.assertEqual((code, response["status"]), (2, "UNAVAILABLE"))
                    self.assertFalse(response.get("nodes"))
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                self.db.query("a", **{flag[2:].replace("-", "_"): ""})
        for invalid in ("private-input", "2026-01-03T08:30:00", "0001-01-01T00:00:00+01:00",
                        "2026-01-03T08:30:00+01:60", "2026-01-03T08:30:00-01:00:60"):
            with self.subTest(invalid=invalid):
                code, response = self.run_memory("query", "--id", "a", "--as-of", invalid, "--as-of", EARLY)
                self.assertEqual((code, response["status"]), (2, "UNAVAILABLE"))
                self.assertNotIn(invalid, response["reason"])
                self.assertIn("YYYY-MM-DD", response["reason"])
        code, result = self.run_memory("query", "--id", "a", "--as-of", LATE, "--as-of", "2026-01-03T01:00:00+01:00",
                                       "--known-at", EARLY)
        self.assertEqual((code, result), (0, self.db.query("a")))

    def test_explicit_time_is_checked_before_opening_storage(self):
        _, pin = self.handbook()
        sync = ("sync", "--root", str(self.path.parent), "--sha256", pin)
        withdraw = ("withdraw", "--source", "mindset:guide")
        with patch("automation.engineering_context.memory_store.MemoryStore", side_effect=AssertionError) as store:
            for command, option in ((sync, "--effective-at"), (withdraw, "--effective-at"),
                                    (("query", "--id", "a"), "--as-of"), (("impact", "--id", "a"), "--known-at"),
                                    (("trace", "--id", "a", "--target", "b"), "--as-of")):
                for invalid in ("", " ", "9999-12-31T23:59:59-01:00"):
                    with self.subTest(command=command[0], invalid=invalid):
                        code, response = self.run_memory(*command, option, invalid, option, EARLY)
                        self.assertEqual((code, response["status"]), (2, "UNAVAILABLE"))
            store.assert_not_called()
        self.assertGreater(self.run_memory(*sync)[1]["added"], 0)
        self.assertTrue(self.run_memory(*withdraw)[1]["withdrawn"])

    def test_explicit_time_bounds_cannot_turn_into_open_ended_records(self):
        node = Node("a", "temporal", "Notice")
        fact = Fact("claim", "a", "has_value", value="yes", evidence="proof")
        entry = source("doc", node, facts=(fact,))
        invalid = [replace(entry, retain_until="")]
        for field in ("valid_from", "valid_until"):
            invalid.append(replace(entry, nodes=(replace(node, **{field: ""}),)))
            invalid.append(replace(entry, facts=(replace(fact, **{field: ""}),)))
        for projection in invalid:
            with self.subTest(projection=projection), self.assertRaises(ValueError):
                self.db.sync([projection])
        self.assertEqual(self.db.query("a")["status"], "UNAVAILABLE")
        self.assertEqual(self.db.sync([entry])["added"], 1)

    def test_bitemporal_correction_expiry_and_retirement(self):
        old = source("doc", Node("rule:gate", "procedural", "Prior", valid_until=FUTURE))
        self.assertEqual(self.db.sync([old])["added"], 1)
        self.time = LATE
        corrected = replace(old, revision="r2", nodes=(replace(old.nodes[0], title="Corrected"),))
        self.assertEqual(self.db.sync([corrected])["changed"], 1)
        prior = self.db.query("rule:gate", as_of=EARLY, known_at=EARLY)
        current_knowledge = self.db.query("rule:gate", as_of=EARLY)
        self.assertEqual(prior["nodes"][0]["provenance"]["revision"], "r1")
        self.assertEqual(current_knowledge["nodes"][0]["provenance"]["revision"], "r2")
        self.assertEqual(self.db.query("rule:gate", as_of=FUTURE)["status"], "UNAVAILABLE")
        self.assertEqual(self.db.sync([], collection="test", effective_at=LATE)["retired"], 1)
        self.assertEqual(self.db.query("rule:gate")["status"], "UNAVAILABLE")
        self.assertEqual(self.db.query("rule:gate", as_of=EARLY)["nodes"][0]["title"], "Corrected")
        history = self.db.history("doc")
        self.assertEqual([x["revision"] for x in history["versions"]], ["withdrawn", "r2", "r1"])
        self.assertTrue(history["versions"][0]["withdrawn"])
        self.assertEqual(self.db.history("doc", limit=1)["status"], "PARTIAL")
        bounded = self.db.history("doc", limit=2, byte_budget=750)
        self.assertEqual(bounded["bounds"], ["result_limit", "context_bytes"])
        self.assertEqual(bounded["versions"], history["versions"][:1])
        self.assertLessEqual(len(canonical_json(bounded).encode("utf-8")), 750)

    def test_retirement_cancels_previously_recorded_future_versions(self):
        scheduled = source("plan", Node("plan:alpha", "prospective", "Plan Alpha"), at=FUTURE)
        self.db.sync([scheduled])
        self.time = LATE
        self.assertTrue(self.db.withdraw("plan", effective_at=LATE))
        self.assertFalse(self.db.withdraw("plan", effective_at=LATE))
        self.assertEqual(self.db.query("plan:alpha", as_of=FUTURE)["status"], "UNAVAILABLE")
        self.assertEqual(self.db.query("plan:alpha", as_of=FUTURE, known_at=EARLY)["status"], "COMPLETE")
        self.assertEqual(self.db.sync([scheduled])["changed"], 1)
        self.assertEqual(self.db.query("plan:alpha", as_of=FUTURE)["status"], "COMPLETE")

    def test_same_revision_uses_canonical_time_and_stable_order(self):
        node = Node("a", "temporal", "One", valid_from=EARLY)
        other = Node("b", "temporal", "Two")
        initial = source("doc", node, other)
        self.db.sync([initial])
        reordered = replace(initial, nodes=(other, replace(node, valid_from="2026-01-03T01:00:00+01:00")))
        self.assertEqual(initial.fingerprint(), reordered.fingerprint())
        self.assertEqual(self.db.sync([reordered])["unchanged"], 1)
        altered = replace(initial, nodes=(replace(node, title="Changed"), other))
        with self.assertRaisesRegex(ValueError, "bound to different content"):
            self.db.sync([altered])
        self.assertEqual(self.db.query("a")["nodes"][0]["title"], "One")

    def test_each_endpoint_and_derived_path_require_authorization(self):
        a = Node("public:anchor", "semantic", "Iris Root")
        b = Node("private:bridge", "relational", "Iris Bridge")
        c = Node("public:target", "relational", "Target")
        self.db.sync([source("a", a, c)])
        self.assertEqual(self.db.query("public:missing", exact_only=True)["status"], "UNAVAILABLE")
        self.assertEqual(self.db.query("public:missing")["status"], "PARTIAL")
        before = self.db.query("iris", direction="in", depth=3)
        depend = relation(b.id, "depends_on", a.id, "code.py#L1")
        supports = relation(b.id, "supports", c.id, "code.py#L3")
        self.db.sync([source("b", b, facts=(depend, supports), scope="team.alpha")])
        self.assertEqual(before, self.db.query("iris", direction="in", depth=3))
        blocked = self.db.query(b.id, target=c.id, depth=2, access=BETA)
        self.assertEqual((blocked["status"], blocked["nodes"], blocked["route"]), ("UNAVAILABLE", [], []))
        self.assertEqual(self.db.query(b.id, target=c.id, depth=2, access=ALPHA)["route"][0]["evidence"], "code.py#L3")
        self.assertEqual(self.db.history("b", access=BETA), self.db.history("missing", access=BETA))
        denied_link = source("c", facts=(relation(c.id, "related", b.id, "note.md#L1"),), scope="team.beta")
        with self.assertRaisesRegex(ValueError, "unavailable in the source scope"):
            self.db.sync([denied_link])
        self.assertTrue(self.db.purge("b"))
        self.assertEqual(self.db.query("iris", direction="in", depth=3, as_of=EARLY, access=ALPHA), before)
        self.assertEqual(self.db.db.execute("SELECT COUNT(*) FROM memory_fact").fetchone()[0], 0)
        self.assertEqual(self.db.history("b", access=ALPHA)["status"], "UNAVAILABLE")
        with self.assertRaisesRegex(ValueError, "unavailable for import"):
            self.db.sync([source("b", b, scope="team.alpha")])

    def test_retention_and_historical_proposals(self):
        node = Node("resource:limited", "operational", "Test resource")
        proposal = Node("proposal:pending", "prospective", "Potential rule", verification="hypothesis",
                        lifecycle="proposed")
        self.db.sync([source("retained", node, expires=LATE, scope="team.alpha"), source("proposal", proposal)])
        self.assertEqual(self.db.query(node.id, access=ALPHA)["status"], "COMPLETE")
        self.assertEqual(self.db.query(proposal.id)["status"], "UNAVAILABLE")
        self.assertEqual(self.db.query(proposal.id, historical=True)["nodes"][0]["verification"], "hypothesis")
        self.time = LATE
        self.assertEqual(self.db.query(node.id, access=ALPHA, as_of=EARLY, known_at=EARLY)["status"], "UNAVAILABLE")

    def test_contradictions_distinguish_scopes_relations_and_evidence(self):
        subject = Node("flag:color", "operational", "Color flag")
        other = Node("rule:color", "decisional", "Color decision")
        old = Fact("one", subject.id, "has_value", value="amber", evidence="old.md")
        replacement = Fact("two", subject.id, "has_value", value="jade", evidence="new.md", verification="inferred")
        contradict = relation(other.id, "contradicts", subject.id, "design.md")
        self.db.sync([source("a", subject, other, facts=(old, contradict,)),
                      source("b", facts=(replacement,), scope="team.alpha")])
        self.assertEqual(self.db.query(subject.id)["status"], "COMPLETE")
        result = self.db.query(subject.id, access=ALPHA)
        self.assertEqual(result["status"], "CONTRADICTORY")
        self.assertEqual([x["verification"] for x in result["conflicts"][0]["assertions"]], ["owner_asserted", "inferred"])
        self.assertEqual(self.db.query(subject.id, access=ALPHA, relations=("depends_on",))["facts"], [])
        self.assertEqual(self.db.query(other.id, depth=1, relations=("contradicts",))["status"], "CONTRADICTORY")

    def test_repeated_values_cannot_hide_a_visible_conflict_beyond_the_degree_limit(self):
        from automation.engineering_context.memory_store import MAX_NEIGHBORS

        for count in (MAX_NEIGHBORS, MAX_NEIGHBORS + 1, 2 * MAX_NEIGHBORS):
            with self.subTest(count=count):
                key = f"flag:{count}"
                repeated = tuple(Fact(f"copy:{i}", key, "has_value", value="amber", evidence="old.md")
                                 for i in range(count))
                change = Fact("new", key, "has_value", value="jade", evidence="new.md", valid_from=LATE)
                self.db.sync([source(key, Node(key, "operational", "Flag"), facts=repeated),
                              source(f"private:{count}", facts=(change,), scope="team.alpha")])
                self.time = LATE
                denied = self.db.query(key, access=BETA, byte_budget=65536)
                self.assertEqual(denied["status"], "COMPLETE" if count == MAX_NEIGHBORS else "PARTIAL")
                self.assertNotIn("jade", canonical_json(denied))
                self.assertFalse(self.db.query(key, access=ALPHA, as_of=EARLY, byte_budget=65536)["conflicts"])
                self.assertEqual(self.db.query(key, access=ALPHA, relations=("related",))["status"], "COMPLETE")
                full = self.db.query(key, access=ALPHA, byte_budget=65536)
                self.assertEqual((full["status"], full["bounds"]), ("CONTRADICTORY", ["degree_limit"]))
                self.assertEqual(full["facts"], denied["facts"])
                self.assertEqual(len(full["facts"]), MAX_NEIGHBORS)
                claims = full["conflicts"][0]["assertions"]
                self.assertEqual([(x["value"], x["provenance"]["source"]) for x in claims],
                                 [("amber", key), ("jade", f"private:{count}")])
                short = self.db.query(key, access=ALPHA, byte_budget=1400)
                self.assertEqual((short["status"], short["conflicts"]), ("CONTRADICTORY", []))
                self.assertIn("context_bytes", short["bounds"])
                self.assertLessEqual(len(canonical_json(short).encode("utf-8")), 1400)

    def test_interruption_bad_edges_and_concurrent_idempotent_retries(self):
        snapshot = source("owner:one", Node("node:one", "semantic", "One"))
        with patch.object(self.db, "_insert_facts", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.db.sync([snapshot])
        self.assertEqual(self.db.query("node:one")["status"], "UNAVAILABLE")
        broken = source("owner:two", Node("node:two", "semantic", "Two"),
                        facts=(relation("node:two", "related", "node:missing", "fixture.md"),))
        with self.assertRaises(ValueError):
            self.db.sync([snapshot, broken])
        self.assertEqual(self.db.query("node:one")["status"], "UNAVAILABLE")

        def replay(_):
            with MemoryStore(self.path, writable=True, clock=lambda: EARLY) as db:
                return db.sync([snapshot])

        with ThreadPoolExecutor(max_workers=4) as threads:
            results = list(threads.map(replay, range(8)))
        self.assertEqual(sum(row["added"] for row in results), 1)
        self.assertEqual(sum(row["unchanged"] for row in results), 7)
        self.assertTrue(self.db.integrity()["ok"])

    def test_corrupt_lexical_projection_rebuilds_without_changing_provenance(self):
        record = Node("window:budget", "procedural", "Frame budget", aliases=("Presupuestos de animación",))
        self.db.sync([source("doc", record)])
        found = self.db.query("animacion")["nodes"][0]
        self.db.db.execute("DELETE FROM memory_term")
        self.assertFalse(self.db.integrity()["ok"])
        self.assertEqual(self.db.query("animacion")["status"], "UNAVAILABLE")
        self.assertGreater(self.db.reindex(), 0)
        self.assertTrue(self.db.integrity()["ok"])
        self.assertEqual(self.db.query("animacion")["nodes"][0], found)

    def test_ranked_recall_keeps_a_prefix_when_a_shorter_match_would_fit(self):
        first = Node("a", "procedural", "Shared", "á" * 550)
        second = Node("b", "procedural", "Shared")
        self.db.sync([source("docs", first, second)])
        for text, seeds in (("shared", ()), ("", ("a", "b"))):
            with self.subTest(text=text):
                full = self.db.query(text, seeds=seeds)
                self.assertEqual([n["id"] for n in full["nodes"]], ["a", "b"])
                short = self.db.query(text, seeds=seeds, byte_budget=1400)
                self.assertEqual((short["status"], short["bounds"]), ("PARTIAL", ["context_bytes"]))
                self.assertEqual(short["nodes"], [])
                # The full leading record and all possible final flags fit with less than 128 bytes to spare.
                prefix = full | {"nodes": full["nodes"][:1], "status": "CONTRADICTORY",
                                 "bounds": ["context_bytes", "degree_limit"]}
                budget = len(canonical_json(prefix).encode("utf-8"))
                result = self.db.query(text, seeds=seeds, byte_budget=budget)
                self.assertEqual(result["nodes"], full["nodes"][:1])
                self.assertEqual(result["bounds"], ["context_bytes"])
                self.assertLessEqual(len(canonical_json(result).encode("utf-8")), budget)

    def test_ranked_recall_checks_visible_conflicts_after_a_missing_hit(self):
        nodes = (Node("a", "semantic", "First"), Node("b", "semantic", "Large", "x" * 1200),
                 Node("c", "semantic", "Short"))
        facts = (relation("a", "related", "c", "link.md"),
                 Fact("one", "a", "has_value", value="amber", evidence="old.md"),
                 Fact("two", "a", "has_value", value="jade", evidence="new.md"))
        self.db.sync([source("docs", *nodes, facts=facts)])
        result = self.db.query("", seeds=("a", "b", "c"), depth=1, byte_budget=1900)
        self.assertEqual([n["id"] for n in result["nodes"] if n["reason"] == "mindset_route"], ["a"])
        self.assertEqual(result["status"], "CONTRADICTORY")
        self.assertIn("context_bytes", result["bounds"])
        self.assertLessEqual(len(canonical_json(result).encode("utf-8")), 1900)
        expanded = self.db.query("", seeds=("a", "b", "c"), depth=1, relations=("related",), byte_budget=2200)
        self.assertEqual([(n["id"], n["reason"]) for n in expanded["nodes"]],
                         [("a", "mindset_route"), ("c", "related")])
        self.assertEqual([f["evidence"] for f in expanded["facts"]], ["link.md"])

    def test_ranked_recall_reserves_space_for_late_bounds_and_contradiction(self):
        from automation.engineering_context.memory_store import MAX_NEIGHBORS

        nodes = (Node("a", "semantic", "Señal"), Node("b", "semantic", "Other"))
        facts = (relation("a", "depends_on", "b", "link.md"),) + tuple(
            Fact(f"value:{i}", "a", "has_value", value=str(i), evidence="señal.md")
            for i in range(MAX_NEIGHBORS + 1))
        self.db.sync([source("docs", *nodes, facts=facts)])
        expected = self.db.query("a", depth=1, limit=1, byte_budget=4096)
        expected.update(facts=[], conflicts=[], bounds=["degree_limit", "result_limit", "context_bytes"])
        budget = len(canonical_json(expected).encode("utf-8"))
        result = self.db.query("a", depth=1, limit=1, byte_budget=budget)
        self.assertEqual(result["status"], "CONTRADICTORY")
        self.assertEqual(result["bounds"], expected["bounds"])
        self.assertEqual(result["nodes"], expected["nodes"])
        self.assertLessEqual(len(canonical_json(result).encode("utf-8")), budget)

    def test_limits_apply_to_high_degree_cycles_and_query_bytes(self):
        nodes = tuple(Node(f"work:{i}", "relational", f"Task {i}") for i in range(150))
        facts = tuple(relation("work:0", "related", n.id, "synthetic.md") for n in nodes[1:])
        facts += tuple(relation(n.id, "related", "work:0", "synthetic.md") for n in nodes[1:])
        self.db.sync([source("large", *nodes, facts=facts)])
        result = self.db.query("work:0", depth=4, limit=20, byte_budget=4096)
        self.assertEqual(result["status"], "PARTIAL")
        self.assertIn("degree_limit", result["bounds"])
        self.assertLessEqual(len(canonical_json(result).encode("utf-8")), 4096)
        self.assertLessEqual(len(result["nodes"]), 20)
        path = self.db.query("work:0", target="work:149", depth=2, byte_budget=512)
        self.assertLessEqual(len(canonical_json(path).encode("utf-8")), 512)
        self.assertIn("degree_limit", path["bounds"])
        with self.assertRaises(ValueError):
            self.db.query("x" * 2049)

    def test_context_is_explicit_and_must_match_the_public_projection(self):
        index, _ = self.handbook(guide="Budget rule")
        unselected = source("other", Node("private:lookalike", "procedural", "Budget unrelated"))
        self.db.sync([*mindset_projections(index, observed=EARLY, effective=EARLY), unselected])
        good = contextual_recall(self.path, "budget", index, [{"id": "guide"}], 4096)
        self.assertEqual([x["id"] for x in good["nodes"]], ["guide"])
        self.assertEqual(good["nodes"][0]["reason"], "mindset_route")
        # A local keyword hit does not override an empty public reading list.
        self.assertEqual(self.db.query("budget", limit=1)["nodes"][0]["id"], "guide")
        missed = contextual_recall(self.path, "budget", index, [], 4096)
        self.assertEqual((missed["status"], missed["nodes"], missed["facts"]), ("UNAVAILABLE", [], []))
        bad = contextual_recall(self.path, "budget", self.handbook()[0], [], 4096)
        self.assertEqual(bad["reason"], "canonical_index_differs")

    def test_wrong_sqlite_schema_leaves_other_application_untouched(self):
        path = self.path.with_name("unrelated.sqlite")
        with closing(sqlite3.connect(path)) as other:
            with other:
                other.execute("CREATE TABLE unrelated (id INTEGER)")
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "unsupported or uninitialized"):
            MemoryStore(path, writable=True)
        self.assertEqual(path.read_bytes(), before)


class MemorySourceTests(unittest.TestCase):
    def test_genesis_outcomes_use_unique_row_provenance(self):
        def row(n, outcome):
            return canonical_json({"round": f"{n:04d}", "generation": 1, "result_sha": "a" * 40,
                                   "independent_review": {"status": "PASS"}, "outcome": outcome,
                                   "decision": "Panel evidence", "learning": "Check the relevant fixture."}).encode("utf-8")

        first = row(1, "discarded")
        with TemporaryDirectory() as area:
            path = Path(area) / "rounds.jsonl"
            path.write_bytes(first)
            before = genesis_projections(path, sha256(first).hexdigest(), observed=EARLY, effective=EARLY)
            both = first + row(2, "accepted")
            path.write_bytes(both)
            after = genesis_projections(path, sha256(both).hexdigest(), observed=LATE, effective=LATE)
        self.assertEqual(before[0].fingerprint(), after[0].fingerprint())
        self.assertIn(sha256(first.rstrip(b"\n")).hexdigest(), before[0].nodes[0].locator)
        self.assertEqual([entry.nodes[0].kind for entry in after], ["inhibitory", "experimental"])

    def test_public_projection_carries_metadata_for_present_canonical_documents(self):
        a = {"id": "ref:one", "kind": "reference", "title": "Title", "status": "active",
             "path": "references/one.md", "source_hash": "sha256:example", "excerpt": "Full example"}
        b = dict(a, id="metadata:only", source_hash=None)
        index = {"index_hash": "discovery-id", "documents": [a, b],
                 "edges": [{"from": a["id"], "type": "related", "to": b["id"]}]}
        result = public_catalog(index)
        self.assertEqual((result["scope"], result["index_hash"]), ("public", "discovery-id"))
        self.assertEqual(list(result["records"]), ["ref:one"])
        self.assertNotIn("Full example", canonical_json(result))
        self.assertNotIn("metadata:only", canonical_json(result))


class CoreMemoryReferenceTests(unittest.TestCase):
    def setUp(self):
        self.scope = {"kind": "prospect", "leadId": "11111111-1111-4111-8111-111111111111"}
        self.result = {"state": "available", "source_kind": "CANONICAL_PLATFORM", "observedAt": EARLY,
                       "data": {"kind": "context_explanation", "scope": self.scope,
                                "sourceRefs": [{"kind": "contact", "id": "22222222-2222-4222-8222-222222222222",
                                                "version": 1, "observedAt": EARLY},
                                               {"kind": "followup", "id": "33333333-3333-4333-8333-333333333333",
                                                "version": 2, "observedAt": EARLY}],
                                "ruleRefs": [{"id": "44444444-4444-4444-8444-444444444444", "version": 1}],
                                "conflicts": ["Stay in the provider"]}}
        self.calls = []

    def invoke(self, tool, args):
        self.calls.append((tool, args))
        return self.result

    def read(self, tools=(CORE_READ_TOOL,), authorized=lambda _: True):
        return read_references(self.scope, advertised=tools, invoke=self.invoke, authorized=authorized,
                               clock=lambda: LATE)

    def test_existing_core_contract_projects_only_references(self):
        result = self.read()
        self.assertEqual(self.calls, [(CORE_READ_TOOL, {"query": {"name": "explain_context", "scope": self.scope}})])
        self.assertEqual([ref["kind"] for ref in result["sourceRefs"]], ["contact", "followup"])
        self.assertTrue(result["moreInCore"])
        self.assertEqual(result["persistence"], "request_only")
        self.assertNotIn("Stay in the provider", canonical_json(result))

    def test_missing_tool_and_revocation_during_call_fail_closed(self):
        self.assertEqual(self.read(tools=("platform_sales_work",))["status"], "UNAVAILABLE")
        self.assertEqual(self.read(authorized=lambda _: 1)["status"], "UNAVAILABLE")
        self.assertEqual(self.calls, [])
        accesses = iter((True, False))
        self.assertEqual(self.read(authorized=lambda _: next(accesses))["status"], "UNAVAILABLE")
        self.assertEqual(len(self.calls), 1)

    def test_wrong_scope_version_or_conflict_shape_fails_closed(self):
        original = deepcopy(self.result)
        for field in ("version", "kind", "scope", "conflicts"):
            self.result = deepcopy(original)
            body = self.result["data"]
            if field == "version":
                del body["sourceRefs"][0]["version"]
            elif field == "kind":
                body["sourceRefs"][0]["kind"] = "draft"
            elif field == "scope":
                body["scope"] = {"kind": "workspace"}
            else:
                body["conflicts"] = "Wrong shape"
            with self.subTest(field=field):
                self.assertEqual(self.read()["status"], "UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
