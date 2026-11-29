"""Fixture tests for the read-only blocker report."""
from importlib.util import module_from_spec, spec_from_file_location
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit


SPEC = spec_from_file_location(
    "blocker_graph", Path(__file__).resolve().parents[1] / "blocker_graph.py"
)
graph = module_from_spec(SPEC)
SPEC.loader.exec_module(graph)


def issue(identifier, *blockers, status="todo"):
    return {
        "id": identifier,
        "identifier": identifier,
        "status": status,
        "blockedBy": [{"id": blocker} for blocker in blockers],
    }


class BlockerGraphTests(unittest.TestCase):
    def test_counts_unique_open_descendants_and_terminates_on_cycles(self):
        issues = [
            issue("A", "C"),
            issue("B", "A", "A"),
            issue("C", "B", "A"),
            issue("D", "B", "C", "F"),
            issue("E", "A", status="done"),
            issue("F", "A", status="cancelled"),
            issue("G", "E"),
            issue("H", "H"),
            issue("I", "A", status="blocked"),
        ]
        self.assertEqual(
            graph.rank_blockers(issues), [("A", 4), ("B", 4), ("C", 4)]
        )

    def test_orders_by_count_then_identifier_and_caps_at_ten(self):
        issues = [issue(f"B{i:02}") for i in range(11)]
        issues += [issue(f"W{i:02}", f"B{i:02}") for i in range(11)]
        issues.append(issue("W11", "B10", "W10"))
        self.assertEqual(
            graph.rank_blockers(issues),
            [("B10", 2), *[(f"B{i:02}", 1) for i in range(9)]],
        )

    def test_reads_every_page_with_get_and_keeps_cross_page_edges(self):
        pages = {
            "": ([issue("A")], {"X-Paperclip-Has-More": "true",
                                 "X-Paperclip-Next-After-Id": "A"}),
            "A": ([issue("B", "A")], {"X-Paperclip-Has-More": "false"}),
        }

        def open_page(request, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual(url.path, "/api/companies/example/issues")
            self.assertEqual(request.get_method(), "GET")
            query = parse_qs(url.query)
            self.assertEqual(query["view"], ["index"])
            self.assertEqual(query["includeBlockedBy"], ["true"])
            rows, headers = pages.pop(query.get("afterId", [""])[0])
            response = io.BytesIO(json.dumps(rows).encode())
            response.headers = headers
            return response

        with patch.object(graph, "urlopen", side_effect=open_page):
            rows = graph.read_issues("http://localhost:3100", "example", None)
        self.assertEqual(graph.rank_blockers(rows), [("A", 1)])
        self.assertEqual(pages, {})

    def test_rejects_missing_pagination_instead_of_reporting_a_partial_graph(self):
        response = io.BytesIO(b"[]")
        response.headers = {}
        with patch.object(graph, "urlopen", return_value=response):
            with self.assertRaises(ValueError):
                graph.read_issues("http://localhost:3100", "example", None)
