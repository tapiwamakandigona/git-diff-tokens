import unittest

from git_diff_tokens import estimate_tokens, evaluate_diff, format_markdown, format_table, parse_unified_diff

SAMPLE_DIFF = """diff --git a/src/app.py b/src/app.py
index 1111111..2222222 100644
--- a/src/app.py
+++ b/src/app.py
@@ -1,3 +1,5 @@
 def hello():
-    return "hi"
+    return "hello world"
+
+def bye():
+    return "goodbye"
diff --git a/README.md b/README.md
index 3333333..4444444 100644
--- a/README.md
+++ b/README.md
@@ -1 +1,2 @@
 # Demo
+Added docs.
"""


class GitDiffTokensTests(unittest.TestCase):
    def test_parse_unified_diff_and_sorting(self):
        files = parse_unified_diff(SAMPLE_DIFF)
        self.assertEqual(len(files), 2)
        self.assertEqual(files[0].path, "src/app.py")
        self.assertEqual(files[0].added_lines, 4)
        self.assertEqual(files[0].removed_lines, 1)
        self.assertGreater(files[0].tokens, files[1].tokens)

    def test_budget_pass_and_fail(self):
        rep_pass = evaluate_diff(SAMPLE_DIFF, max_tokens=10_000)
        self.assertTrue(rep_pass.passed)
        self.assertIn("PASS", format_table(rep_pass))
        self.assertIn("PASS", format_markdown(rep_pass))

        rep_fail = evaluate_diff(SAMPLE_DIFF, max_tokens=5)
        self.assertFalse(rep_fail.passed)
        self.assertIn("FAIL", format_table(rep_fail))

    def test_empty_diff(self):
        rep = evaluate_diff("")
        self.assertEqual(rep.total_tokens, 0)
        self.assertTrue(rep.passed)
        self.assertEqual(estimate_tokens(""), 0)


if __name__ == "__main__":
    unittest.main()
