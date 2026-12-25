#!/usr/bin/env python3
"""The two languages have to be two complete languages.

A screen that is half Arabic and half English is worse than either one, so
these tests fail on a missing translation instead of letting it reach a
classroom. They also prove the pieces the language question needs are wired
together: the chooser answers, the session entry starts the wrapper, and the
wrapper exports a locale that the image really generates.
"""

import ast
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "apps", "shield_admin"))

import checks  # noqa: E402

INCLUDES = os.path.join(ROOT, "base", "live-build", "config", "includes.chroot")
CHOOSER = os.path.join(INCLUDES, "usr", "local", "bin", "labshield-language")
CONSOLE = os.path.join(INCLUDES, "usr", "local", "bin", "labshield-language-console")
UNIT = os.path.join(INCLUDES, "etc", "systemd", "system", "labshield-language.service")
ARABIC = re.compile(r"[\u0600-\u06FF]")


def check_messages():
    """Every sentence a shield check can print, as a template."""
    source = os.path.join(ROOT, "apps", "shield_admin", "checks.py")
    with open(source, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    templates = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Return) or not isinstance(node.value, ast.Tuple):
            continue
        if len(node.value.elts) < 2:
            continue
        second = node.value.elts[1]
        if isinstance(second, ast.Constant) and isinstance(second.value, str):
            templates.append(second.value)
        elif (isinstance(second, ast.BinOp) and isinstance(second.op, ast.Mod)
              and isinstance(second.left, ast.Constant) and isinstance(second.left.value, str)):
            templates.append(second.left.value)
    return templates


def render(template):
    return template.replace("%d", "7").replace("%s", "X")


def i18n_keys(path, lang):
    with open(path, encoding="utf-8") as handle:
        source = handle.read()
    block = re.search(r"\n  %s: \{(.*?)\n  \}" % lang, source, re.S)
    if not block:
        return set()
    # a key starts a line or follows a comma; this keeps a colon inside a
    # value ("Failed: ") from being mistaken for a key
    return set(re.findall(r'(?:^|,|\n)[ \t]*([a-zA-Z_][a-zA-Z0-9_]*):\s*"',
                          block.group(1), re.M))


class ShieldFindingsAreBilingual(unittest.TestCase):
    def test_every_finding_has_an_arabic_wording(self):
        templates = check_messages()
        self.assertGreater(len(templates), 40, "expected the checks to report many findings")
        missing = []
        for template in templates:
            arabic = checks.to_arabic(render(template))
            if not arabic or not ARABIC.search(arabic):
                missing.append(render(template))
        self.assertEqual(missing, [], "findings with no Arabic wording: %s" % missing)

    def test_run_all_reports_arabic_for_every_check(self):
        with tempfile.TemporaryDirectory() as empty:
            results = checks.run_all(empty)
        self.assertTrue(results)
        for item in results:
            self.assertIn("detail_ar", item)
            self.assertIsNotNone(item["detail_ar"], "no Arabic for %s" % item["id"])
            self.assertTrue(ARABIC.search(item["detail_ar"]))


class PanelPagesAreBilingual(unittest.TestCase):
    def pages(self):
        return [
            os.path.join(ROOT, "apps", "labhub", "ui", "index.html"),
            os.path.join(ROOT, "apps", "shield_admin", "ui", "index.html"),
        ]

    def test_both_languages_have_the_same_keys(self):
        for page in self.pages():
            arabic = i18n_keys(page, "ar")
            english = i18n_keys(page, "en")
            self.assertTrue(arabic, "no Arabic strings in %s" % page)
            self.assertEqual(arabic, english,
                             "keys differ between Arabic and English in %s: %s"
                             % (page, arabic ^ english))

    def test_every_marked_string_is_translated(self):
        for page in self.pages():
            with open(page, encoding="utf-8") as handle:
                source = handle.read()
            keys = set(re.findall(r'data-i18n(?:-ph)?="([a-zA-Z0-9_]+)"', source))
            self.assertTrue(keys)
            for lang in ("ar", "en"):
                missing = keys - i18n_keys(page, lang)
                self.assertEqual(missing, set(), "%s missing from %s" % (missing, page))

    def test_the_page_asks_the_server_for_the_session_language(self):
        for page in self.pages():
            with open(page, encoding="utf-8") as handle:
                source = handle.read()
            self.assertIn("__LABSHIELD_LANG__", source)
            self.assertIn("dir", source)


class TheLanguageQuestionIsWired(unittest.TestCase):
    def test_the_chooser_runs_and_answers(self):
        out = subprocess.run([sys.executable, CHOOSER, "--print-default"],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn(out.stdout.strip(), ("ar", "en"))

    def test_the_chooser_offers_both_languages(self):
        with open(CHOOSER, encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("العربية", source)
        self.assertIn("English", source)

    def test_the_question_runs_before_the_display_manager(self):
        with open(UNIT, encoding="utf-8") as handle:
            unit = handle.read()
        self.assertIn("ExecStart=/usr/local/bin/labshield-language-console", unit)
        self.assertIn("Before=lightdm.service", unit)
        self.assertIn("TTYPath=/dev/tty1", unit)

    def test_the_question_writes_a_locale_the_image_generates(self):
        with open(CONSOLE, encoding="utf-8") as handle:
            script = handle.read()
        self.assertIn("ar_EG.UTF-8", script)
        self.assertIn("en_US.UTF-8", script)
        self.assertIn("/etc/default/locale", script)

    def test_the_two_questions_are_stored_separately(self):
        with open(CONSOLE, encoding="utf-8") as handle:
            script = handle.read()
        # the system answer goes to /etc/default/locale, the program answer to
        # its own file; neither writes the other
        self.assertIn("/etc/labshield/program-language", script)
        self.assertIn("ask system", script)
        self.assertIn("ask program", script)
        self.assertIn("intl.locale.requested", script)

    def test_the_panels_read_the_program_language_and_fall_back_to_english(self):
        for app in ("labhub/labhub_server.py", "shield_admin/shield_admin.py"):
            path = os.path.join(ROOT, "apps", app)
            with open(path, encoding="utf-8") as handle:
                source = handle.read()
            self.assertIn("program-language", source)
            self.assertIn('return "en"', source)
        with open(os.path.join(INCLUDES, "etc", "locale.gen"), encoding="utf-8") as handle:
            locales = handle.read()
        self.assertIn("ar_EG.UTF-8 UTF-8", locales)
        self.assertIn("en_US.UTF-8 UTF-8", locales)

    def test_lightdm_keeps_logging_the_live_user_into_xfce(self):
        # written by the autologin hook, not shipped as a file
        conf = os.path.join(ROOT, "base", "live-build", "config", "hooks", "normal",
                            "0320-autologin.hook.chroot")
        with open(conf, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("autologin-session=xfce", text)


if __name__ == "__main__":
    unittest.main()
