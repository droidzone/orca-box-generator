"""Notifications and errors are English source text, translated by the language packs."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from box_studio.locale_catalog import TRANSLATIONS
from box_studio.schema import DEFAULT_PARAMS, normalize_params, validate_params
from box_studio.studio_ui import get_studio_html

PACKAGE = ROOT / "src" / "box_studio"
PLACEHOLDER = re.compile(r"\{\w+\}")


def message_keys(code):
    return {key[5:] for key in TRANSLATIONS[code] if key.startswith("msg::")}


def template(node):
    """English text of a message literal, with each dynamic part as {}."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values)
    return None


class MessageTranslationTests(unittest.TestCase):
    def test_source_messages_are_english_not_bilingual(self):
        bilingual = re.compile(r"\"[^\"\n]*[À-ÿ][^\"\n]* / [^\"\n]*\"")
        for path in sorted(PACKAGE.glob("*.py")):
            found = [m for m in bilingual.findall(path.read_text(encoding="utf-8"))
                     if m != '"Português / English"']  # Language button tooltip.
            self.assertEqual(found, [], path.name)

    def test_every_language_translates_the_same_messages(self):
        reference = message_keys("pt")
        self.assertGreater(len(reference), 60)
        for code in TRANSLATIONS:
            self.assertEqual(message_keys(code), reference, code)
        for key in reference:
            self.assertEqual(TRANSLATIONS["en"]["msg::" + key], key)

    def test_every_validation_message_has_a_translation(self):
        tree = ast.parse((PACKAGE / "schema.py").read_text(encoding="utf-8"))
        function = next(node for node in ast.walk(tree)
                        if isinstance(node, ast.FunctionDef) and node.name == "validate_params")
        literals = []
        for node in ast.walk(function):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "append":
                literals.append(template(node.args[0]))
            elif isinstance(node, ast.Return) and isinstance(node.value, ast.List):
                literals.extend(template(item) for item in node.value.elts)
        literals = [text for text in literals if text]
        self.assertGreater(len(literals), 30)
        known = {PLACEHOLDER.sub("{}", key) for key in message_keys("pt")}
        for text in literals:
            self.assertIn(text, known)

    def test_validation_reports_english(self):
        params = normalize_params({**DEFAULT_PARAMS, "style": "open_bin", "gasket_enabled": True})
        errors = validate_params(params)
        self.assertIn("Open bins do not use a lid gasket.", errors)
        for error in errors:
            self.assertNotRegex(error, r"[À-ÿ]")

    @unittest.skipUnless(shutil.which("node"), "Node needed for the production message translator")
    def test_ui_translates_backend_messages_per_line_with_values(self):
        script = re.search(r"<script>(.*?)</script>", get_studio_html(), re.S)[1]
        helpers = script[script.index("const OFFLINE_LANGUAGES"):script.index("(() => {")]
        checks = """
        const document={documentElement:{lang:'pt'}};
        const message='Standoff 3: keep the standoff inside the usable floor.\\nDividers too close together.\\nUnlisted detail';
        const results={
          pt:localeMessage(message,'pt'),
          de:localeMessage('Import request sent to Plater.','de'),
          ja:localeMessage('Cutouts 1/2: leave 1.2 mm between ports.','ja'),
          en:localeMessage(message,'en'),
          fallback:localeMessage(message),
        };
        process.stdout.write(JSON.stringify(results));
        """
        output = subprocess.run(["node"], input=helpers + checks, text=True, encoding="utf-8",
                                capture_output=True, timeout=20)
        self.assertEqual(output.returncode, 0, output.stderr)
        results = json.loads(output.stdout)
        self.assertEqual(results["pt"], "Torre 3: mantenha a torre dentro da área útil.\n"
                                        "Divisórias próximas demais.\nUnlisted detail")
        self.assertEqual(results["de"], "Importanfrage an das Druckbett gesendet.")
        self.assertEqual(results["ja"], "開口部 1/2：開口部の間を1.2 mm空けてください。")
        self.assertEqual(results["en"], "Standoff 3: keep the standoff inside the usable floor.\n"
                                        "Dividers too close together.\nUnlisted detail")
        self.assertEqual(results["fallback"], results["pt"])


if __name__ == "__main__":
    unittest.main()
