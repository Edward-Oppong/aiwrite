from __future__ import annotations

import unittest

from antislop.core.config import AntislopConfig
from antislop.core.pipeline import AntislopPipeline
from antislop.layers.deterministic_fixer import DeterministicFixer
from antislop.layers.unicode_sanitizer import UnicodeSanitizer


class TestUnicodeSanitizer(unittest.TestCase):
    def setUp(self):
        self.sanitizer = UnicodeSanitizer()

    def test_strip_zero_width_spaces(self):
        dirty = "AI\u200bgenerated\ufefftext\u2060here."
        cleaned, diags = self.sanitizer.sanitize(dirty)
        self.assertEqual(cleaned, "AIgeneratedtexthere.")
        self.assertTrue(any(d.rule_id == "ZERO_WIDTH_TOKEN" for d in diags))

    def test_preserve_emoji_zwj_sequences(self):
        # Multi-person family emoji using ZWJ: Man + ZWJ + Woman + ZWJ + Girl
        emoji_family = "👨\u200d👩\u200d👧"
        text = f"Family: {emoji_family} is walking."
        cleaned, diags = self.sanitizer.sanitize(text)
        self.assertEqual(cleaned, text)
        # Should NOT flag the emoji ZWJ
        self.assertFalse(any(d.rule_id == "SUSPICIOUS_ZWJ" for d in diags))

    def test_preserve_persian_zwnj(self):
        # Persian word 'می‌خواهم' (I want) uses ZWNJ between 'می' and 'خواهم'
        persian_word = "می\u200cخواهم"
        cleaned, diags = self.sanitizer.sanitize(persian_word)
        self.assertEqual(cleaned, persian_word)
        self.assertFalse(any(d.rule_id == "SUSPICIOUS_ZWNJ" for d in diags))

    def test_agent_delimiters_purged(self):
        dirty = "<|im_start|>system\nYou are helpful.<|im_end|><think>internal reasoning</think>Hello world!"
        cleaned, diags = self.sanitizer.sanitize(dirty)
        self.assertNotIn("<|im_start|>", cleaned)
        self.assertNotIn("<think>", cleaned)
        self.assertNotIn("</think>", cleaned)
        self.assertTrue(any("AGENT_DELIMITER" in d.rule_id for d in diags))

    def test_fullwidth_punctuation_converted(self):
        dirty = "Note：This is important。"
        cleaned, diags = self.sanitizer.sanitize(dirty)
        self.assertEqual(cleaned, "Note:This is important.")
        self.assertTrue(any(d.rule_id == "FULLWIDTH_PUNCTUATION_LEAK" for d in diags))

    def test_nbsp_converted(self):
        dirty = "Section\u00a01:\u00a0Overview"
        cleaned, diags = self.sanitizer.sanitize(dirty)
        self.assertEqual(cleaned, "Section 1: Overview")
        self.assertTrue(any(d.rule_id == "NON_STANDARD_WHITESPACE" for d in diags))


class TestAntislopPipeline(unittest.TestCase):
    def setUp(self):
        self.pipeline = AntislopPipeline()

    def test_detect_gptslop_cliches(self):
        text = "Let's delve into this topic. It serves as a testament to human ingenuity and a rich tapestry of ideas."
        report = self.pipeline.analyze(text)
        rule_ids = [d.rule_id for d in report.diagnostics]
        self.assertIn("LEXICAL_CLICHE", rule_ids)
        self.assertIn(report.status, ["FLAGGED", "REJECTED"])

    def test_detect_wikipedia_signs(self):
        text = "The committee passed the resolution, highlighting a pivotal shift in environmental policy."
        report = self.pipeline.analyze(text)
        rule_ids = [d.rule_id for d in report.diagnostics]
        self.assertIn("WP_TRAILING_PARTICIPLE", rule_ids)

    def test_clean_human_prose_passes(self):
        clean_text = (
            "We built the database engine in Rust to minimize memory overhead. "
            "Tests showed a 40 percent drop in latency. The team deployed it to production on Tuesday."
        )
        report = self.pipeline.analyze(clean_text)
        self.assertEqual(report.status, "PASSED")
        self.assertGreaterEqual(report.score, 85.0)


class TestRuleUpdater(unittest.TestCase):
    def test_updater_graceful_offline_fallback(self):
        from antislop.core.updater import RuleUpdater
        updater = RuleUpdater()
        # Test with a fake/unreachable feed URL
        fake_feeds = {"test_fake_feed": "https://invalid-nonexistent-domain-12345.com/rules.json"}
        logs = updater.force_update(feeds=fake_feeds, timeout=1.0)
        self.assertEqual(len(logs), 1)
        self.assertTrue("Offline or unreachable" in logs[0] or "skipped" in logs[0])
        # Verify it updated the timestamp
        self.assertIsNotNone(updater.get_last_updated())


class TestClosedLoopParaphraser(unittest.TestCase):
    def test_deterministic_reword_and_verification(self):
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        paraphraser = ClosedLoopParaphraser()
        dirty = "The engineers delve into the system logs. It is a testament to our team's cutting-edge work."
        res = paraphraser.reword_deterministic(dirty)
        self.assertNotIn("delve into", res.rewritten_text)
        self.assertIn("examine", res.rewritten_text)
        self.assertNotIn("testament to", res.rewritten_text)
        self.assertIn("evidence of", res.rewritten_text)
        self.assertNotIn("cutting-edge", res.rewritten_text)
        self.assertIn("modern", res.rewritten_text)
        self.assertGreaterEqual(res.verification_report.score, res.original_report.score)
        self.assertGreaterEqual(res.score_delta, 0.0)


class TestContextGuardAndProfiles(unittest.TestCase):
    def setUp(self):
        self.pipeline = AntislopPipeline()

    def test_literal_delve_exempted(self):
        # Physical digging: should NOT be flagged
        literal_text = "The archaeologists had to delve into the cave to uncover artifacts."
        report = self.pipeline.analyze(literal_text)
        lexical_cliches = [d.match_text for d in report.diagnostics if d.rule_id == "LEXICAL_CLICHE"]
        self.assertNotIn("delve into", lexical_cliches)

    def test_abstract_delve_flagged(self):
        # Abstract metaphor: SHOULD be flagged
        abstract_text = "Let us delve into this topic to understand SaaS marketing."
        report = self.pipeline.analyze(abstract_text)
        lexical_cliches = [d.match_text for d in report.diagnostics if d.rule_id == "LEXICAL_CLICHE"]
        self.assertIn("delve into", lexical_cliches)

    def test_legal_testament_exempted(self):
        # Legal phrasing: should NOT be flagged
        legal_text = "This document represents his last will and testament signed in 1985."
        report = self.pipeline.analyze(legal_text)
        cliches = [d.match_text for d in report.diagnostics if d.rule_id == "LEXICAL_CLICHE"]
        self.assertNotIn("testament", " ".join(cliches))

    def test_markdown_code_spans_masked(self):
        # Code backtick quoting: should NOT be flagged as prose slop
        doc_text = "We ensure developers never use `delve into` or `a rich tapestry` in production."
        report = self.pipeline.analyze(doc_text)
        cliches = [d.match_text for d in report.diagnostics if d.rule_id == "LEXICAL_CLICHE"]
        self.assertEqual(len(cliches), 0)

    def test_academic_profile_presets(self):
        cfg = AntislopConfig.from_dict({"profile": "academic"})
        self.assertEqual(cfg.stylometrics.min_burstiness, 4.0)
        self.assertEqual(cfg.lexical.max_em_dashes_per_1000_words, 3.0)

    def test_chinese_llm_cliches(self):
        text = "值得注意的是，这项技术是一把双刃剑。"
        report = self.pipeline.analyze(text)
        matches = [d.match_text for d in report.diagnostics]
        self.assertTrue(any("双刃剑" in m or "值得注意" in m for m in matches))


class TestAccreditationAndCompliance(unittest.TestCase):
    def setUp(self):
        self.pipeline = AntislopPipeline()

    def test_sarif_export_format(self):
        from antislop.adapters.sarif_exporter import export_to_sarif
        text = "Let's delve into this topic, which is a testament to our team."
        report = self.pipeline.analyze(text)
        sarif = export_to_sarif(report, file_uri="paper.md")
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(sarif["runs"][0]["tool"]["driver"]["name"], "AntiSlop")
        self.assertGreater(len(sarif["runs"][0]["results"]), 0)
        self.assertIn("fleschReadingEase", sarif["runs"][0]["properties"])

    def test_readability_metrics(self):
        sample = (
            "The quick brown fox jumps over the lazy dog. "
            "Simple sentences make texts easy to read for everyone. "
            "Clear words help communicate ideas effectively."
        )
        report = self.pipeline.analyze(sample)
        m = report.metrics
        self.assertGreater(m.flesch_reading_ease, 50.0)
        self.assertLess(m.flesch_kincaid_grade, 12.0)

    def test_academic_peer_review_dataset(self):
        text = "The authors present a commendable framework, elucidating the complex interplay of factors."
        report = self.pipeline.analyze(text)
        matches = [d.match_text.lower() for d in report.diagnostics]
        self.assertTrue(any("commendable" in m or "elucidat" in m or "interplay" in m for m in matches))

    def test_plain_language_dataset(self):
        text = "We utilize this method in order to ensure compliance prior to deployment."
        report = self.pipeline.analyze(text)
        matches = [d.match_text.lower() for d in report.diagnostics]
        self.assertTrue(any("utilize" in m or "in order to" in m or "prior to" in m for m in matches))


if __name__ == "__main__":
    unittest.main()


class TestDeterministicFixer(unittest.TestCase):
    def setUp(self):
        self.fixer = DeterministicFixer()

    def test_strips_throat_clearing_opener(self):
        text = "In today's fast-paced digital world, everything is changing. The team shipped a new feature."
        fixed, log = self.fixer.fix(text)
        self.assertNotIn("In today's fast-paced", fixed)
        self.assertTrue(any("throat-clearing" in l for l in log))
        self.assertIn("The team shipped a new feature.", fixed)

    def test_trims_trailing_participle(self):
        text = "The council passed the resolution, highlighting a pivotal shift in policy."
        fixed, log = self.fixer.fix(text)
        self.assertNotIn("highlighting a pivotal shift in policy", fixed)
        self.assertIn("The council passed the resolution", fixed)
        self.assertTrue(any("participle" in l for l in log))

    def test_strips_conclusion_opener(self):
        text = "In conclusion, the project was a success."
        fixed, log = self.fixer.fix(text)
        self.assertNotIn("In conclusion,", fixed)
        self.assertIn("the project was a success", fixed)

    def test_deep_fix_via_pipeline(self):
        pipeline = AntislopPipeline()
        text = (
            "In today's fast-paced world, let's explore this topic. "
            "The board approved the measure, highlighting a crucial milestone. "
            "In conclusion, we have succeeded."
        )
        report = pipeline.analyze(text, auto_sanitize=True, deep_fix=True)
        self.assertIsNotNone(report.fix_log)
        self.assertTrue(len(report.fix_log) > 0)
        self.assertNotIn("highlighting a crucial milestone", report.remediated_text or "")


class TestExpandedRulesets(unittest.TestCase):
    def setUp(self):
        self.pipeline = AntislopPipeline()

    def test_sycophancy_detected(self):
        text = "Great question! I'd be happy to help with this. Feel free to reach out anytime."
        report = self.pipeline.analyze(text)
        rules = [d.rule_id for d in report.diagnostics]
        self.assertIn("LEXICAL_CLICHE", rules)
        matches = [d.match_text.lower() for d in report.diagnostics]
        self.assertTrue(any("great question" in m or "feel free" in m for m in matches))

    def test_puffery_detected(self):
        text = "Our world-class, cutting-edge solution will synergize workflows and move the needle on key metrics."
        report = self.pipeline.analyze(text)
        matches = [d.match_text.lower() for d in report.diagnostics]
        self.assertTrue(any("world-class" in m or "synergize" in m or "move the needle" in m for m in matches))

    def test_deepseek_patterns_detected(self):
        text = "<think>Calculating answer</think>Note：The system operates normally。"
        report = self.pipeline.analyze(text)
        self.assertEqual(report.status, "REJECTED")


class TestDiffRenderer(unittest.TestCase):
    def test_render_inline_highlights(self):
        from antislop.adapters.diff_renderer import render_inline_highlights
        pipeline = AntislopPipeline()
        text = "Let's delve into this topic now."
        report = pipeline.analyze(text)
        html_out = render_inline_highlights(text, report.diagnostics)
        self.assertIn("<mark", html_out)
        self.assertIn("delve into", html_out)

    def test_render_diff(self):
        from antislop.adapters.diff_renderer import render_diff
        orig = "In today's fast-paced world, we build software."
        fixed = "We build software."
        diff_html = render_diff(orig, fixed)
        self.assertIn("<del", diff_html)
        self.assertIn("fast-paced", diff_html)


class TestRuleUpdater(unittest.TestCase):
    def test_updater_graceful_offline_fallback(self):
        from antislop.core.updater import RuleUpdater
        updater = RuleUpdater()
        # Test with a fake/unreachable feed URL
        fake_feeds = {"test_fake_feed": "https://invalid-nonexistent-domain-12345.com/rules.json"}
        logs = updater.force_update(feeds=fake_feeds, timeout=1.0)
        self.assertEqual(len(logs), 1)
        self.assertTrue("Offline or unreachable" in logs[0] or "skipped" in logs[0])
        # Verify it updated the timestamp
        self.assertIsNotNone(updater.get_last_updated())


class TestClosedLoopParaphraser(unittest.TestCase):
    def test_deterministic_reword_and_verification(self):
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        paraphraser = ClosedLoopParaphraser()
        dirty = "The engineers delve into the system logs. It is a testament to our team's cutting-edge work."
        res = paraphraser.reword_deterministic(dirty)
        self.assertNotIn("delve into", res.rewritten_text)
        self.assertIn("examine", res.rewritten_text)
        self.assertNotIn("testament to", res.rewritten_text)
        self.assertIn("evidence of", res.rewritten_text)
        self.assertNotIn("cutting-edge", res.rewritten_text)
        self.assertIn("modern", res.rewritten_text)
        self.assertGreaterEqual(res.verification_report.score, res.original_report.score)
        self.assertGreaterEqual(res.score_delta, 0.0)


class TestContextGuardAndProfiles(unittest.TestCase):
    def setUp(self):
        self.pipeline = AntislopPipeline()

    def test_literal_delve_exempted(self):
        # Physical digging: should NOT be flagged
        literal_text = "The archaeologists had to delve into the cave to uncover artifacts."
        report = self.pipeline.analyze(literal_text)
        lexical_cliches = [d.match_text for d in report.diagnostics if d.rule_id == "LEXICAL_CLICHE"]
        self.assertNotIn("delve into", lexical_cliches)

    def test_abstract_delve_flagged(self):
        # Abstract metaphor: SHOULD be flagged
        abstract_text = "Let us delve into this topic to understand SaaS marketing."
        report = self.pipeline.analyze(abstract_text)
        lexical_cliches = [d.match_text for d in report.diagnostics if d.rule_id == "LEXICAL_CLICHE"]
        self.assertIn("delve into", lexical_cliches)

    def test_legal_testament_exempted(self):
        # Legal phrasing: should NOT be flagged
        legal_text = "This document represents his last will and testament signed in 1985."
        report = self.pipeline.analyze(legal_text)
        cliches = [d.match_text for d in report.diagnostics if d.rule_id == "LEXICAL_CLICHE"]
        self.assertNotIn("testament", " ".join(cliches))

    def test_markdown_code_spans_masked(self):
        # Code backtick quoting: should NOT be flagged as prose slop
        doc_text = "We ensure developers never use `delve into` or `a rich tapestry` in production."
        report = self.pipeline.analyze(doc_text)
        cliches = [d.match_text for d in report.diagnostics if d.rule_id == "LEXICAL_CLICHE"]
        self.assertEqual(len(cliches), 0)

    def test_academic_profile_presets(self):
        cfg = AntislopConfig.from_dict({"profile": "academic"})
        self.assertEqual(cfg.stylometrics.min_burstiness, 4.0)
        self.assertEqual(cfg.lexical.max_em_dashes_per_1000_words, 3.0)

    def test_chinese_llm_cliches(self):
        text = "值得注意的是，这项技术是一把双刃剑。"
        report = self.pipeline.analyze(text)
        matches = [d.match_text for d in report.diagnostics]
        self.assertTrue(any("双刃剑" in m or "值得注意" in m for m in matches))


class TestAccreditationAndCompliance(unittest.TestCase):
    def setUp(self):
        self.pipeline = AntislopPipeline()

    def test_sarif_export_format(self):
        from antislop.adapters.sarif_exporter import export_to_sarif
        text = "Let's delve into this topic, which is a testament to our team."
        report = self.pipeline.analyze(text)
        sarif = export_to_sarif(report, file_uri="paper.md")
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(sarif["runs"][0]["tool"]["driver"]["name"], "AntiSlop")
        self.assertGreater(len(sarif["runs"][0]["results"]), 0)
        self.assertIn("fleschReadingEase", sarif["runs"][0]["properties"])

    def test_readability_metrics(self):
        sample = (
            "The quick brown fox jumps over the lazy dog. "
            "Simple sentences make texts easy to read for everyone. "
            "Clear words help communicate ideas effectively."
        )
        report = self.pipeline.analyze(sample)
        m = report.metrics
        self.assertGreater(m.flesch_reading_ease, 50.0)
        self.assertLess(m.flesch_kincaid_grade, 12.0)

    def test_academic_peer_review_dataset(self):
        text = "The authors present a commendable framework, elucidating the complex interplay of factors."
        report = self.pipeline.analyze(text)
        matches = [d.match_text.lower() for d in report.diagnostics]
        self.assertTrue(any("commendable" in m or "elucidat" in m or "interplay" in m for m in matches))

    def test_plain_language_dataset(self):
        text = "We utilize this method in order to ensure compliance prior to deployment."
        report = self.pipeline.analyze(text)
        matches = [d.match_text.lower() for d in report.diagnostics]
        self.assertTrue(any("utilize" in m or "in order to" in m or "prior to" in m for m in matches))


if __name__ == "__main__":
    unittest.main()
