"""Static contract tests for PCB rule/netclass MCP tools.

These tests run without Altium. They verify that the Python MCP surface and the
DelphiScript bridge expose the PCB rule operations needed by Hermes.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "server" / "main.py"
SCRIPT = ROOT / "server" / "AltiumScript" / "Altium_API.pas"
PCB_UTILS = ROOT / "server" / "AltiumScript" / "pcb_utils.pas"
OTHER_UTILS = ROOT / "server" / "AltiumScript" / "other_utils.pas"


def _mcp_tool_names() -> set[str]:
    tree = ast.parse(MAIN.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for decorator in node.decorator_list:
            if (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr == "tool"
            ):
                names.add(node.name)
    return names


class PcbRuleToolContractsTest(unittest.TestCase):
    def test_python_exposes_pcb_rule_and_netclass_tools(self) -> None:
        tools = _mcp_tool_names()

        self.assertTrue(
            {
                "get_net_classes",
                "get_clearance_rules",
                "create_or_update_clearance_rule",
                "get_drc_violations",
            }.issubset(tools),
            tools,
        )

    def test_bridge_routes_new_pcb_rule_commands(self) -> None:
        script = SCRIPT.read_text(encoding="latin-1")

        for command in [
            "get_net_classes",
            "get_clearance_rules",
            "create_or_update_clearance_rule",
            "get_drc_violations",
        ]:
            self.assertIn(f"'{command}'", script)

        self.assertIn("ExecuteCreateOrUpdateClearanceRule", script)

    def test_pascal_implements_netclass_and_clearance_rule_logic(self) -> None:
        pcb_utils = PCB_UTILS.read_text(encoding="latin-1")

        self.assertIn("function GetNetClasses", pcb_utils)
        self.assertIn("eClassMemberKind_Net", pcb_utils)
        self.assertIn("MemberName", pcb_utils)

        self.assertIn("function GetClearanceRules", pcb_utils)
        self.assertIn("function CreateOrUpdateClearanceRule", pcb_utils)
        self.assertIn("IPCB_ClearanceConstraint", pcb_utils)
        self.assertIn("eRule_Clearance", pcb_utils)
        self.assertIn("Scope1Expression", pcb_utils)
        self.assertIn("Scope2Expression", pcb_utils)
        self.assertIn("Gap", pcb_utils)

    def test_new_commands_are_treated_as_pcb_document_commands(self) -> None:
        other_utils = OTHER_UTILS.read_text(encoding="latin-1")

        for command in [
            "get_net_classes",
            "get_clearance_rules",
            "create_or_update_clearance_rule",
            "get_drc_violations",
        ]:
            self.assertIn(f"CommandName = '{command}'", other_utils)


if __name__ == "__main__":
    unittest.main()
