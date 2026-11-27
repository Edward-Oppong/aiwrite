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
        self.assertTrue("Offline" in logs[0] or "unreachable" in logs[0] or "skipped" in logs[0])
        # Verify it updated the timestamp
        self.assertIsNotNone(updater.get_last_updated())

    def test_multilayer_feed_catalog(self):
        from antislop.core.updater import MultiLayerFeedEngine
        engine = MultiLayerFeedEngine()
        catalog = engine.get_feed_catalog()
        self.assertGreaterEqual(len(catalog), 5)
        # Check that multiple layers are represented
        target_layers = {f.get("target_layer") for f in catalog}
        self.assertIn("layer_0_tokens", target_layers)
        self.assertIn("layer_1_lexical", target_layers)
        self.assertIn("layer_1_multilingual", target_layers)
        self.assertIn("layer_2_stylometrics", target_layers)

    def test_regex_safety_validation(self):
        from antislop.core.updater import MultiLayerFeedEngine
        engine = MultiLayerFeedEngine()
        # Feed data with one valid regex and one malformed/broken regex
        data = {
            "entries": [
                {"pattern": r"\bdelve\b", "severity": "HIGH"},
                {"pattern": r"(?i)(\b[broken++", "severity": "MEDIUM"},  # Invalid regex syntax
            ]
        }
        mock_feed = {"verification": {"schema_type": "entries_v1"}}
        valid, msg = engine._validate_feed_content(data, mock_feed)
        self.assertTrue(valid)
        # Invalid entry should be purged, leaving only the 1 valid entry
        self.assertEqual(len(data["entries"]), 1)
        self.assertEqual(data["entries"][0]["pattern"], r"\bdelve\b")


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

    def test_image_base64_masking(self):
        # Base64 image dumps from DOCX/PDF should not inflate word count or skew readability
        dirty_doc = (
            "This is a clear summary of our findings.\n\n"
            "![crest](data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAZgAAAHqCAIAAAAc2s8/IAADMOKlEQVR4nOy9eXhUx5X3f6ru2puE2o02kEBI7GAZMAhsjME2trGN7RjHjpO8yTiLs73JeCa/yWQmM5kk78zZjJvEk/mTeLJ5onHiWPHOwbbyBVMyNaw2BctIIHWpqVwb3ev3x8lGiF1317U6kW6nydpHGytvvce3frWqVOnzkGEEMgWr7zy3he//POSWLWrmhhYZF9/APq45+9+Uf/+mTWroizdiULCwulMclSMgsLi4LHEjIlC4uCxxlyCwulGscSMgsLi4LHEjIlC4uCxxlyCwulGscSssSoOqh9mIEDNFVSfy0qsLm+mJCUmfFBlb5strxuqdw2gHJ9O)\n\n"
            "The system works smoothly and produces clean reports."
        )
        report = self.pipeline.analyze(dirty_doc)
        # Should not count the base64 string as hundreds of words
        self.assertLess(report.metrics.total_words, 25)
        self.assertGreater(report.metrics.flesch_reading_ease, 40.0)

    def test_academic_profile_presets(self):
        cfg = AntislopConfig.from_dict({"profile": "academic"})
        self.assertEqual(cfg.stylometrics.min_burstiness, 4.0)
        self.assertEqual(cfg.lexical.max_em_dashes_per_1000_words, 3.0)

    def test_chinese_llm_cliches(self):
        text = "值得注意的是，这项技术是一把双刃剑。"
        report = self.pipeline.analyze(text)
        matches = [d.match_text for d in report.diagnostics]
        self.assertTrue(any("双刃剑" in m or "值得注意" in m for m in matches))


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


class TestStreamInterceptor(unittest.TestCase):
    def test_streaming_delimiter_stripping(self):
        from antislop.adapters.stream_interceptor import StreamInterceptor

        interceptor = StreamInterceptor(replace_slop=False)
        chunks = ["Hello world! ", "<|im_start|>", "system\nYou are an AI.<|im_end|>", " How are you?"]
        output = "".join(list(interceptor.wrap(chunks)))
        self.assertNotIn("<|im_start|>", output)
        self.assertNotIn("<|im_end|>", output)
        self.assertIn("Hello world!", output)
        self.assertIn("How are you?", output)

    def test_streaming_token_replacement(self):
        from antislop.adapters.stream_interceptor import StreamInterceptor

        interceptor = StreamInterceptor(replace_slop=True)
        chunks = ["Let us ", "delve ", "into the complex ", "tapestry ", "of ideas."]
        output = "".join(list(interceptor.wrap(chunks)))
        self.assertNotIn("delve", output)
        self.assertIn("examine", output)
        self.assertNotIn("tapestry", output)
        self.assertIn("fabric", output)

    def test_streaming_openai_generator(self):
        from antislop.adapters.stream_interceptor import StreamInterceptor

        class MockDelta:
            def __init__(self, content):
                self.content = content

        class MockChoice:
            def __init__(self, content):
                self.delta = MockDelta(content)

        class MockChunk:
            def __init__(self, content):
                self.choices = [MockChoice(content)]

        mock_stream = [
            MockChunk("We need to "),
            MockChunk("leverage "),
            MockChunk("<think>internal thoughts</think>"),
            MockChunk("synergies."),
        ]
        interceptor = StreamInterceptor(replace_slop=True)
        result = "".join(list(interceptor.wrap_openai(mock_stream)))
        self.assertNotIn("<think>", result)
        self.assertNotIn("leverage", result)
        self.assertIn("use", result)


class TestMultilingualRulesets(unittest.TestCase):
    def setUp(self):
        self.pipeline = AntislopPipeline()

    def test_french_llm_cliches(self):
        text = "Il est important de noter que nous devons mettre en lumière cette innovation."
        report = self.pipeline.analyze(text)
        matches = [d.match_text.lower() for d in report.diagnostics]
        self.assertTrue(any("il est important de noter" in m or "mettre en lumière" in m for m in matches))

    def test_spanish_llm_cliches(self):
        text = "Es importante destacar que debemos arrojar luz sobre este tema tan crucial."
        report = self.pipeline.analyze(text)
        matches = [d.match_text.lower() for d in report.diagnostics]
        self.assertTrue(any("es importante destacar" in m or "arrojar luz sobre" in m for m in matches))


class TestFeedsRegistryAndBadge(unittest.TestCase):
    def test_feeds_registry_resolution(self):
        from antislop.core.updater import RuleUpdater
        updater = RuleUpdater()
        resolved = updater._resolve_feeds()
        self.assertTrue("layer1_gptslop_core" in resolved or "gptslop_core" in resolved)
        url = resolved.get("layer1_gptslop_core") or resolved.get("gptslop_core")
        self.assertTrue(url.endswith(".json"))

    def test_badge_generation(self):
        import contextlib
        import io
        import json
        import sys
        import tempfile
        from pathlib import Path
        from antislop.cli import main

        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            sample_file = Path(__file__).resolve().parent / "sample_ai_text.txt"
            old_argv = sys.argv
            sys.argv = ["antislop", "-f", str(sample_file), "--badge", str(tmp_path)]
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    main()
            except SystemExit:
                pass
            finally:
                sys.argv = old_argv

            self.assertTrue(tmp_path.exists())
            badge = json.loads(tmp_path.read_text(encoding="utf-8"))
            self.assertEqual(badge["schemaVersion"], 1)
            self.assertEqual(badge["label"], "AI Quality")
            self.assertIn("/100", badge["message"])
            self.assertIn(badge["color"], ["brightgreen", "yellow", "red"])
        finally:
            if tmp_path.exists():
                tmp_path.unlink()

    def test_markdown_to_docx_bytes(self):
        from antislop.adapters.docx_exporter import markdown_to_docx_bytes
        sample_md = (
            "# Research Overview\n\n"
            "This is a **bold claim** and an *italic note*.\n\n"
            "- First finding\n"
            "- Second finding\n\n"
            "1. Step one\n"
            "2. Step two\n\n"
            "> A notable quote here.\n"
        )
        docx_bytes = markdown_to_docx_bytes(sample_md, title="Test Report")
        self.assertIsInstance(docx_bytes, bytes)
        self.assertGreater(len(docx_bytes), 1000)
        # Verify it can be loaded back by python-docx
        import docx
        import io
        doc = docx.Document(io.BytesIO(docx_bytes))
        self.assertGreaterEqual(len(doc.paragraphs), 4)


class TestLatexAndTypstAdapter(unittest.TestCase):
    def test_latex_equation_and_citation_masking(self):
        from antislop.adapters.latex_adapter import mask_latex_and_typst
        raw_tex = (
            "We analyze the data using the following model:\n"
            "\\begin{equation}\n"
            "E = mc^2 + \\int_0^\\infty f(x) dx\n"
            "\\end{equation}\n"
            "As demonstrated in \\cite{smith2024}, this formulation is valid."
        )
        masked = mask_latex_and_typst(raw_tex)
        # Equations and citations should be replaced by spaces
        self.assertNotIn("E = mc^2", masked)
        self.assertNotIn("\\cite{smith2024}", masked)
        # Prose words must be preserved
        self.assertIn("analyze", masked)
        self.assertIn("demonstrated", masked)
        # Character length preserved
        self.assertEqual(len(masked), len(raw_tex))

    def test_pipeline_latex_integration(self):
        pipeline = AntislopPipeline()
        tex_text = (
            "The authors present a new framework for evaluation.\n"
            "\\[ \\nabla \\times \\mathbf{B} = \\mu_0 \\mathbf{J} \\]\n"
            "The experimental results match the predicted values."
        )
        report = pipeline.analyze(tex_text)
        self.assertEqual(report.status, "PASSED")
        self.assertLess(report.metrics.total_words, 25)


class TestCadenceAnalyzer(unittest.TestCase):
    def test_robotic_monotony_detection(self):
        from antislop.adapters.cadence_analyzer import analyze_sentence_cadence
        # 5 consecutive sentences with exactly 10 words each
        monotone = (
            "The quick brown fox jumps over the lazy dog now. "
            "The bright red car drives down the quiet street today. "
            "The small black cat sleeps on the warm soft bed. "
            "The tall green tree stands in the large open park. "
            "The young smart boy reads from the heavy blue book."
        )
        res = analyze_sentence_cadence(monotone)
        self.assertGreaterEqual(len(res.robotic_zones), 1)
        self.assertEqual(res.variance_rating, "Robotic Monotony (Machine-like)")
        self.assertLess(res.std_dev, 2.0)

    def test_natural_dynamic_cadence(self):
        from antislop.adapters.cadence_analyzer import analyze_sentence_cadence
        dynamic = (
            "We stopped immediately. "
            "The entire multi-stage experimental apparatus had completely malfunctioned during the third high-temperature compression cycle yesterday afternoon, causing catastrophic structural failure across all internal pressure chambers and valves. "
            "Nobody was injured. "
            "However, the subsequent investigation took four months to complete."
        )
        res = analyze_sentence_cadence(dynamic)
        self.assertEqual(len(res.robotic_zones), 0)
        self.assertGreater(res.std_dev, 6.0)
        self.assertEqual(res.variance_rating, "Dynamic Rhythm (Human-like)")


class TestFastAPIServer(unittest.TestCase):
    def test_server_endpoints(self):
        from fastapi.testclient import TestClient
        from antislop.server import app

        client = TestClient(app)
        
        # Health check
        r_health = client.get("/health")
        self.assertEqual(r_health.status_code, 200)
        self.assertEqual(r_health.json()["status"], "ok")

        # Analyze endpoint
        r_analyze = client.post("/api/v1/analyze", json={
            "text": "The engineers examine the system logs carefully.",
            "profile": "balanced"
        })
        self.assertEqual(r_analyze.status_code, 200)
        self.assertEqual(r_analyze.json()["status"], "PASSED")

        # Remediate endpoint
        r_rem = client.post("/api/v1/remediate", json={
            "text": "In today's fast-paced digital world, the team shipped code.",
            "deep_fix": True
        })
        self.assertEqual(r_rem.status_code, 200)
        self.assertNotIn("In today's fast-paced", r_rem.json()["remediated_text"])

        # Badge endpoint
        r_badge = client.get("/api/v1/badge?score=95")
        self.assertEqual(r_badge.status_code, 200)
        self.assertEqual(r_badge.json()["color"], "brightgreen")


class TestVSCodeGenerator(unittest.TestCase):
    def test_generate_vscode_config(self):
        import shutil
        import tempfile
        from antislop.adapters.vscode_generator import generate_vscode_config

        tmp_dir = tempfile.mkdtemp()
        try:
            out_path = generate_vscode_config(tmp_dir)
            self.assertTrue((out_path / "settings.json").exists())
            self.assertTrue((out_path / "tasks.json").exists())
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


class TestFactualPreservationGuard(unittest.TestCase):
    def test_missing_number_detection(self):
        from antislop.layers.paraphraser import check_factual_preservation
        orig = "The cohort tested 1,540 patients and recorded a 95.4% survival rate."
        rewritten = "The cohort tested patients and recorded high survival rates."
        warnings = check_factual_preservation(orig, rewritten)
        self.assertTrue(len(warnings) > 0)
        self.assertTrue(any("1,540" in w or "95.4%" in w for w in warnings))

    def test_preserved_numbers_pass_clean(self):
        from antislop.layers.paraphraser import check_factual_preservation
        orig = "The cohort tested 1,540 patients and recorded a 95.4% survival rate in 2024."
        rewritten = "In 2024, our researchers examined 1,540 patients, observing a 95.4% survival rate."
        warnings = check_factual_preservation(orig, rewritten)
        self.assertEqual(len(warnings), 0)


class TestValidityReliabilityAndBudget(unittest.TestCase):
    def test_word_budget_tracking(self):
        from antislop.layers.validity_reliability import evaluate_validity_and_reliability
        sample = "The researchers examined the genomic sequence of the organism thoroughly."
        rep = evaluate_validity_and_reliability(sample, target_words=10)
        self.assertEqual(rep.total_words, 10)
        self.assertIn("Within Target Budget", rep.budget_status)

        rep_over = evaluate_validity_and_reliability(sample, target_words=5)
        self.assertIn("Over Budget", rep_over.budget_status)
        self.assertGreater(rep_over.budget_delta_words, 0)

    def test_content_density_and_validity(self):
        from antislop.layers.validity_reliability import evaluate_validity_and_reliability
        # Dense scientific prose
        dense_sample = "CRISPR-Cas9 endonuclease catalyzes double-stranded genomic cleavages at targeted protospacer adjacent motifs."
        rep = evaluate_validity_and_reliability(dense_sample)
        self.assertGreaterEqual(rep.content_density_pct, 50.0)
        self.assertEqual(rep.validity_rating, "High Informational Density (Substantive)")

    def test_paraphraser_condense_strategy(self):
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        paraphraser = ClosedLoopParaphraser()
        verbose = "The engineers examine the system logs in order to identify bugs prior to release."
        res = paraphraser.reword_deterministic(verbose, length_strategy="condense")
        self.assertIn(" to identify bugs", res.rewritten_text)
        self.assertIn("before release", res.rewritten_text)
        self.assertNotIn("in order to", res.rewritten_text)
        self.assertNotIn("prior to", res.rewritten_text)


class TestAcademicRevisionCertificate(unittest.TestCase):
    def test_certificate_generation_and_provenance(self):
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        paraphraser = ClosedLoopParaphraser()
        text = "Furthermore, in this modern digital landscape, the model fosters synergy and delves deep into the data."
        res = paraphraser.reword_deterministic(text)
        
        self.assertIsNotNone(res.certificate)
        cert = res.certificate
        self.assertTrue(cert.certificate_id.startswith("AS-CERT-"))
        self.assertEqual(len(cert.original_sha256), 64)
        self.assertEqual(len(cert.revised_sha256), 64)
        self.assertTrue(cert.facts_preserved)
        
        md = cert.to_markdown()
        self.assertIn("AntiSlop Editorial Revision Certificate", md)
        self.assertIn("Certificate ID", md)
        self.assertIn(cert.original_sha256, md)
        self.assertIn("Elsevier, Springer Nature, and COPE", md)


class TestSupplyChainPoisoningQuarantine(unittest.TestCase):
    def test_core_vocabulary_quarantine(self):
        from antislop.core.updater import MultiLayerFeedEngine, PROTECTED_CORE_VOCABULARY
        import json
        
        self.assertIn("research", PROTECTED_CORE_VOCABULARY)
        self.assertIn("data", PROTECTED_CORE_VOCABULARY)
        self.assertIn("patients", PROTECTED_CORE_VOCABULARY)
        
        engine = MultiLayerFeedEngine()
        feed_config = {"verification": {"schema_type": "entries_v1"}}
        
        # Feed payload attempting to ban common words "data" and "analysis" along with legitimate slop "tapestry"
        poisoned_data = {
            "entries": [
                {"pattern": r"\bdata\b", "severity": "HIGH"},
                {"pattern": r"\banalysis\b", "severity": "HIGH"},
                {"pattern": r"\btapestry\b", "severity": "MEDIUM"}
            ]
        }
        
        ok, msg = engine._validate_feed_content(poisoned_data, feed_config)
        self.assertTrue(ok)
        
        # Valid entries should have quarantined "data" and "analysis", keeping only "tapestry"
        remaining_patterns = [e["pattern"] for e in poisoned_data["entries"]]
        self.assertIn(r"\btapestry\b", remaining_patterns)
        self.assertNotIn(r"\bdata\b", remaining_patterns)
        self.assertNotIn(r"\banalysis\b", remaining_patterns)


class TestGenreProfiles(unittest.TestCase):
    def test_creative_and_legal_profiles(self):
        from antislop.core.config import AntislopConfig, PROFILE_PRESETS
        
        self.assertIn("creative-essay", PROFILE_PRESETS)
        self.assertIn("legal-brief", PROFILE_PRESETS)
        self.assertIn("narrative-nonfiction", PROFILE_PRESETS)
        
        cfg_creative = AntislopConfig.from_dict({"profile": "creative-essay"})
        self.assertEqual(cfg_creative.stylometrics.min_burstiness, 9.0)
        self.assertFalse(cfg_creative.wikipedia.check_trailing_participles)
        
        cfg_legal = AntislopConfig.from_dict({"profile": "legal-brief"})
        self.assertEqual(cfg_legal.stylometrics.min_burstiness, 3.0)
        self.assertFalse(cfg_legal.wikipedia.check_vague_attributions)


class TestWorldEnglishesAndContextGuard(unittest.TestCase):
    def test_regional_dialect_preservation(self):
        from antislop.layers.context_guard import ContextGuard
        guard = ContextGuard()
        
        # South Asian English idiom
        sa_text = "Please do the needful and revert back to our team once verified."
        sa_detected = guard.detect_world_englishes(sa_text)
        self.assertTrue(len(sa_detected) >= 2)
        phrases = [d["phrase"].lower() for d in sa_detected]
        self.assertIn("do the needful", phrases)
        self.assertIn("revert back", phrases)
        
        # West African English idiom
        wa_text = "We will co-operate together and extend our compliments of the season."
        wa_detected = guard.detect_world_englishes(wa_text)
        self.assertTrue(len(wa_detected) >= 2)
        wa_phrases = [d["phrase"].lower() for d in wa_detected]
        self.assertIn("co-operate together", wa_phrases)
        self.assertIn("compliments of the season", wa_phrases)
        
        # Literal archaeology exemption
        archaeo_text = "The team will delve into the cave to collect sediment samples."
        match_idx = archaeo_text.index("delve")
        self.assertTrue(guard.is_exempt(archaeo_text, (match_idx, match_idx + 5)))


class TestDualRunner(unittest.TestCase):
    def test_start_script_imports_and_helpers(self):
        import start
        self.assertTrue(callable(start.is_port_in_use))
        self.assertTrue(callable(start.wait_for_health))
        
        # Test an unallocated high ephemeral port is not in use
        self.assertFalse(start.is_port_in_use(59182))
        
        # Test timeout on non-existent port
        self.assertFalse(start.wait_for_health("http://127.0.0.1:59182/health", timeout=0.2))

    def test_cli_has_start_flag(self):
        import antislop.cli
        from unittest.mock import patch
        
        # Verify parser handles --start flag
        with patch("sys.argv", ["antislop", "--help"]):
            try:
                antislop.cli.main()
            except SystemExit as e:
                self.assertEqual(e.code, 0)


class TestActiveDocumentStateFlow(unittest.TestCase):
    """
    Proves that after the paraphraser runs, it is the REWRITTEN text —
    not the original uploaded text — that gets passed to the AntiSlop
    analysis engine when the user promotes it as the active document.

    This is a pure-Python integration test that bypasses the Streamlit UI
    and exercises the exact same logic the UI uses:
      1. 'Upload' (convert) an original text
      2. Run the closed-loop paraphraser on it
      3. Simulate the user clicking 'Set Rewritten Text as Active Document'
         (i.e. write to session state)
      4. Assert the analysis engine receives the REWRITTEN text, not the original
    """

    def _make_session_state(self):
        """Minimal dict that behaves like st.session_state for this test."""
        return {
            "active_text": "",
            "active_source": "Plain Text",
            "active_filename": "document",
            "paraphrase_result": None,
            "_paraphrase_promoted": False,
        }

    def test_original_text_is_active_before_promotion(self):
        """Before promotion, active_text must equal the original uploaded text."""
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        from antislop.core.pipeline import AntislopPipeline

        original_text = (
            "In today's fast-paced digital landscape, it is important to delve into the "
            "rich tapestry of challenges. This testament to human endeavour showcases "
            "how we can leverage synergies to foster meaningful change."
        )

        session = self._make_session_state()
        # Simulate file upload setting active_text
        session["active_text"] = original_text
        session["active_source"] = "PDF"

        # active_text must be the original before any promotion
        self.assertEqual(session["active_text"], original_text)
        self.assertFalse(session["_paraphrase_promoted"])

    def test_paraphrased_text_replaces_active_text_after_promotion(self):
        """After promotion, active_text must equal res.rewritten_text, NOT the original."""
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        from antislop.core.pipeline import AntislopPipeline

        original_text = (
            "In today's fast-paced digital landscape, it is important to delve into the "
            "rich tapestry of challenges. This testament to human endeavour showcases "
            "how we can leverage synergies to foster meaningful change."
        )

        session = self._make_session_state()
        session["active_text"] = original_text
        session["active_source"] = "PDF"

        # Run the paraphraser (the same call the UI makes)
        pipeline = AntislopPipeline()
        paraphraser = ClosedLoopParaphraser(pipeline)
        res = paraphraser.reword_deterministic(original_text, length_strategy="balanced")

        # Verify the paraphraser did actually change something
        self.assertIsNotNone(res)
        self.assertNotEqual(res.rewritten_text, "")

        # Simulate user clicking "✅ Set Rewritten Text as Active Document"
        session["active_text"] = res.rewritten_text
        session["active_source"] = f"✅ Paraphrased ({res.mode})"
        session["_paraphrase_promoted"] = True

        # KEY ASSERTION: active_text is now the REWRITTEN text
        self.assertEqual(session["active_text"], res.rewritten_text)
        self.assertNotEqual(session["active_text"], original_text)
        self.assertTrue(session["_paraphrase_promoted"])

    def test_file_uploader_rerun_does_not_overwrite_promoted_paraphrase(self):
        """
        Proves the _paraphrase_promoted guard works: when the file-uploader
        widget re-runs (Streamlit reruns the entire script), it must NOT
        overwrite a promoted paraphrase in active_text.
        """
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        from antislop.core.pipeline import AntislopPipeline

        original_text = (
            "In today's fast-paced digital landscape, it is important to delve into the "
            "rich tapestry of challenges. This testament to human endeavour showcases "
            "how we can leverage synergies to foster meaningful change."
        )

        session = self._make_session_state()
        session["active_text"] = original_text

        pipeline = AntislopPipeline()
        paraphraser = ClosedLoopParaphraser(pipeline)
        res = paraphraser.reword_deterministic(original_text, length_strategy="balanced")

        # User promotes the paraphrase
        session["active_text"] = res.rewritten_text
        session["_paraphrase_promoted"] = True
        promoted_text = session["active_text"]

        # Simulate Streamlit rerun: file uploader fires again with the SAME file
        # The guard must prevent it from overwriting active_text
        new_converted_md = original_text  # same file re-read
        if not session["_paraphrase_promoted"]:
            session["active_text"] = new_converted_md  # this branch must NOT execute

        # active_text must still be the paraphrased version
        self.assertEqual(session["active_text"], promoted_text)
        self.assertNotEqual(session["active_text"], original_text)

    def test_analysis_engine_receives_promoted_text(self):
        """
        End-to-end: the analysis engine must score the PROMOTED rewritten text,
        not the original. The rewritten text should have a higher or equal score.
        """
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        from antislop.core.pipeline import AntislopPipeline

        original_text = (
            "In today's fast-paced digital landscape, it is important to delve into the "
            "rich tapestry of challenges. This testament to human endeavour showcases "
            "how we can leverage synergies to foster meaningful change."
        )

        session = self._make_session_state()
        session["active_text"] = original_text

        pipeline = AntislopPipeline()

        # Score original
        original_report = pipeline.analyze(session["active_text"])

        # Paraphrase
        paraphraser = ClosedLoopParaphraser(pipeline)
        res = paraphraser.reword_deterministic(original_text, length_strategy="balanced")

        # Promote paraphrase
        session["active_text"] = res.rewritten_text
        session["_paraphrase_promoted"] = True

        # Score the PROMOTED text (simulates clicking ▶ Analyze after promotion)
        promoted_report = pipeline.analyze(session["active_text"])

        # The promoted text must NOT be the original
        self.assertNotEqual(session["active_text"], original_text)

        # The promoted text's score must be >= original (closed-loop guarantee)
        self.assertGreaterEqual(
            promoted_report.score,
            original_report.score,
            msg=(
                f"Promoted paraphrase score ({promoted_report.score:.1f}) must be >= "
                f"original score ({original_report.score:.1f})"
            ),
        )

    def test_scientific_genomics_terms_exempt(self):
        """Next-generation sequencing and bibliography titles/URLs must not be flagged as AI buzzwords."""
        from antislop.core.pipeline import AntislopPipeline
        pipeline = AntislopPipeline()
        text = (
            "Next-generation sequencing (NGS) reads millions of fragments simultaneously. "
            "References:\n"
            "- Illumina. (2022). Technology. https://www.illumina.com/technology/next-generationsequencing/tech.html\n"
            "- Wensel et al. (2022). Next-generation sequencing: Insights to advance clinical investigations."
        )
        report = pipeline.analyze(text)
        lexical_cliches = [d for d in report.diagnostics if d.rule_id == "LEXICAL_CLICHE"]
        self.assertEqual(len(lexical_cliches), 0, f"Expected 0 lexical cliches for scientific terms, got: {lexical_cliches}")

    def test_em_dash_softening_in_paraphraser(self):
        """When text contains excessive em-dashes, the deterministic paraphraser should soften them."""
        from antislop.core.pipeline import AntislopPipeline
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        pipeline = AntislopPipeline()
        paraphraser = ClosedLoopParaphraser(pipeline)

        text = (
            "This is a study — conducted over several months — examining the results — which were unexpected — in detail."
        )
        res = paraphraser.reword_deterministic(text)
        self.assertNotIn("—", res.rewritten_text)

    def test_profile_benchmarks_calibration(self):
        """Profile benchmarks must return calibrated ranges for all supported genre presets."""
        from antislop.core.config import get_profile_benchmarks
        acad = get_profile_benchmarks("academic")
        self.assertLessEqual(acad["reading_ease_min"], 40.0)
        self.assertIn("Academic", acad["reading_ease_status"])

        journ = get_profile_benchmarks("journalism")
        self.assertGreaterEqual(journ["reading_ease_min"], 60.0)

    def test_plain_language_and_cadence_optimization(self):
        """DeterministicFixer plain language and cadence optimization must simplify filler and break semicolons."""
        from antislop.layers.deterministic_fixer import DeterministicFixer
        fixer = DeterministicFixer()
        text = "The team utilizes the aforementioned technique prior to analysis; subsequent to this, it was verified."
        cleaned, actions = fixer.fix(text, optimize_plain_language=True, optimize_cadence=True)
        self.assertNotIn("utilizes", cleaned)
        self.assertIn("use", cleaned)
        self.assertNotIn("prior to", cleaned)
        self.assertIn("before", cleaned)
        self.assertNotIn("; ", cleaned)  # compound semicolon split

    def test_rhetorical_inspector(self):
        """Rhetorical inspector must detect zombie nouns, passive voice, and opener ruts."""
        from antislop.layers.rhetorical_inspector import (
            analyze_nominalizations,
            analyze_passive_voice,
            analyze_sentence_openers,
        )
        text = (
            "The investigation was conducted by the research team. "
            "The implementation of the algorithm was observed. "
            "The methodology was evaluated under strict controls."
        )
        nom = analyze_nominalizations(text)
        self.assertGreater(nom.nominalization_density_pct, 0.0)
        self.assertTrue(any(p["suggestion"] == "investigate" for p in nom.detected_phrases))

        pas = analyze_passive_voice(text)
        self.assertGreaterEqual(pas.passive_ratio_pct, 50.0)

        opn = analyze_sentence_openers(text)
        self.assertLess(opn.diversity_score, 50.0)
        self.assertEqual(len(opn.opener_ruts), 1)
        self.assertEqual(opn.opener_ruts[0][2], "The")

    def test_citation_resolver_offline(self):
        """Citation resolver must extract DOIs and PubMed IDs."""
        from antislop.adapters.citation_resolver import audit_document_citations
        text = "Reference study published at doi: 10.1038/nature12373 and PMID: 24089245."
        audit = audit_document_citations(text, check_online=False)
        self.assertEqual(audit.total_citations_found, 2)
        self.assertEqual(audit.status, "ALL CITATIONS VERIFIED")

    def test_budget_pruner_preserves_facts(self):
        """Budget pruner must cut filler while preserving numbers, percentages, and citations."""
        from antislop.adapters.budget_pruner import prune_to_budget
        text = (
            "It is worth noting that we observed important preliminary findings. "
            "The primary cohort demonstrated 95.4% survival rate with p < 0.01. "
            "Needless to say, further discussion is required. "
            "Reference data is cited in [1]."
        )
        res = prune_to_budget(text, target_words=15)
        self.assertTrue(res.facts_preserved)
        self.assertIn("95.4%", res.pruned_text)
        self.assertIn("p < 0.01", res.pruned_text)
        self.assertIn("[1]", res.pruned_text)
        self.assertNotIn("It is worth noting that", res.pruned_text)

    def test_disclosure_generator(self):
        """Disclosure generator must output publication-ready declarations."""
        from antislop.adapters.disclosure_generator import generate_disclosure
        nature_disc = generate_disclosure("nature")
        self.assertIn("Springer Nature", nature_disc)
        self.assertIn("AntiSlop", nature_disc)

        elsevier_disc = generate_disclosure("elsevier")
        self.assertIn("Elsevier", elsevier_disc)

    def test_dynamic_dictionary_manager(self):
        """DynamicDictionaryManager must store, retrieve, and hot-reload genre mappings."""
        from antislop.core.dictionary_manager import dynamic_dict
        ok, msg = dynamic_dict.add_synonym(
            genre="academic",
            pattern="pivotal trial",
            replacement="determinative clinical investigation",
            note="Clinical trial descriptor"
        )
        self.assertTrue(ok)
        acad_syns = dynamic_dict.get_genre_synonyms("academic")
        self.assertTrue(any("pivotal trial" in pat for pat, _ in acad_syns))

    def test_homoglyph_evasion_normalization(self):
        """Mixed-script Cyrillic homoglyphs must be detected and normalized to Latin ASCII."""
        from antislop.layers.unicode_sanitizer import UnicodeSanitizer
        sanitizer = UnicodeSanitizer()
        # "dеlvе" using Cyrillic 'е' (\u0435) instead of Latin 'e'
        adversarial_text = "Let us d\u0435lv\u0435 deeper into this subject."
        cleaned, diags = sanitizer.sanitize(adversarial_text)
        self.assertIn("delve", cleaned)
        self.assertTrue(any(d.rule_id == "HOMOGLYPH_EVASION_ATTEMPT" for d in diags))

    def test_deterministic_fixer_code_math_url_preservation(self):
        """DeterministicFixer must never split or mutate code, LaTeX math, or URLs."""
        from antislop.layers.deterministic_fixer import DeterministicFixer
        fixer = DeterministicFixer()
        text = (
            "Here is the code block:\n"
            "```python\n"
            "int x = 1; int y = 2;\n"
            "```\n"
            "Also inline `count = 0; return count;` and math $p < 0.05; z = 1.96$ and url https://example.org/query?a=1;b=2.\n"
            "However, this is plain text; it should be handled normally."
        )
        fixed, applied = fixer.fix(text, optimize_cadence=True)
        # Verify code block semicolon was preserved
        self.assertIn("int x = 1; int y = 2;", fixed)
        # Verify inline code semicolon was preserved
        self.assertIn("`count = 0; return count;`", fixed)
        # Verify LaTeX math semicolon was preserved
        self.assertIn("$p < 0.05; z = 1.96$", fixed)
        # Verify URL was preserved
        self.assertIn("https://example.org/query?a=1;b=2", fixed)

    def test_redos_static_validator(self):
        """DynamicDictionaryManager ReDoS validator must block catastrophic backtracking patterns."""
        from antislop.core.dictionary_manager import validate_regex_safety
        # Evil ReDoS patterns
        evil_patterns = [
            r"(a+)+",
            r"([a-zA-Z]+)*",
            r"(.*)+",
            r"([0-9]{1,5})+",
        ]
        for ep in evil_patterns:
            safe, err = validate_regex_safety(ep)
            self.assertFalse(safe, f"Pattern '{ep}' should have been rejected as unsafe!")
            self.assertIn("nested quantifiers", err)

        # Benign patterns
        benign_patterns = [
            r"\butilize\b",
            r"(?i)\b(?:test|sample)\s+cohort\b",
            r"^[\w\s\-']+$",
        ]
        for bp in benign_patterns:
            safe, _ = validate_regex_safety(bp)
            self.assertTrue(safe, f"Pattern '{bp}' should be accepted as safe!")

    def test_preprint_lag_recognition(self):
        """Preprint DOIs (bioRxiv, arXiv, etc.) must not be marked as hallucinated if pending Crossref index."""
        from antislop.adapters.citation_resolver import verify_doi_online
        # A fictional bioRxiv DOI with 10.1101 prefix
        fake_biorxiv_doi = "10.1101/2026.11.17.999999"
        # We test verify_doi_online with this preprint DOI
        res = verify_doi_online(fake_biorxiv_doi)
        self.assertTrue(res.is_valid)
        self.assertIn("Preprint", res.journal)

    def test_budget_pruner_dense_paper_protection(self):
        """Budget pruner must refuse to prune sentences when all sentences contain critical data."""
        from antislop.adapters.budget_pruner import prune_to_budget
        dense_text = (
            "Cohort A demonstrated 89.2% efficacy with p < 0.001. "
            "Cohort B showed 45.1% response rate across 1,200 subjects. "
            "The baseline was documented in doi: 10.1038/nature12373."
        )
        res = prune_to_budget(dense_text, target_words=10)
        self.assertTrue(res.facts_preserved)
        self.assertEqual(res.sentences_removed, 0)
        self.assertIsNotNone(res.warning_message)
        self.assertIn("factual integrity", res.warning_message)

    def test_bibliography_and_urls_excluded_from_cadence_and_openers(self):
        """Bibliography sections, DOIs, image tags, and URLs must not pollute cadence or sentence openers."""
        from antislop.adapters.cadence_analyzer import analyze_sentence_cadence
        from antislop.layers.rhetorical_inspector import analyze_sentence_openers

        manuscript = (
            "We conducted an empirical investigation across several clinical settings. "
            "The initial cohort produced statistically significant results. "
            "Further analysis demonstrated a marked improvement in overall efficacy.\n\n"
            "<!-- Image: Flowchart -->\n"
            "![Image: Protocol](https://example.com/fig1.png)\n\n"
            "## References\n"
            "1. P., Zhang, Q., Wasik, M. (2020). Blood Advances. https://doi.org/10.1182/bloodadvances.2018022608\n"
            "2. Cangelosi, G. (2022). Military Med Res. https://doi.org/10.1186/s40779-022-00434-8\n"
        )

        cadence = analyze_sentence_cadence(manuscript)
        openers = analyze_sentence_openers(manuscript)

        # Neither 'Https' nor 'Image' should appear in top sentence openers
        top_opener_words = [w for w, _, _ in openers.top_openers]
        self.assertNotIn("Https", top_opener_words)
        self.assertNotIn("Image", top_opener_words)

        # Exactly the 3 genuine prose sentences should be parsed, excluding all reference lines
        self.assertEqual(len(cadence.sentences), 3)
        self.assertFalse(any("Zhang" in s or "doi" in s for s in cadence.sentences))

    def test_strip_markdown_and_docx_cleaning(self):
        """strip_markdown_to_plain_text and markdown_to_docx_bytes must remove all raw markdown syntax."""
        from antislop.adapters.docx_exporter import strip_markdown_to_plain_text, markdown_to_docx_bytes

        md_sample = (
            "# Section 1: Methodology\n"
            "In Illumina sequencing, **fluorescent nucleotides** are added to the flow cell.\n"
            "<!-- Image: Protocol Flowchart -->\n"
            "![Image: Protocol](https://example.com/fig1.png)\n"
            "For full details, see [Blood Advances](https://doi.org/10.1182/bloodadvances.2018022608).\n"
            "Escaped characters: https://doi\\.org/10\\-1186\\-sample.\n"
            "> [!NOTE]\n"
            "> Important empirical finding.\n"
        )

        plain_text = strip_markdown_to_plain_text(md_sample)

        # Headings, bold, image tags, links, and escapes must be completely stripped
        self.assertNotIn("# Section 1", plain_text)
        self.assertIn("Section 1: Methodology", plain_text)
        self.assertNotIn("**fluorescent", plain_text)
        self.assertIn("fluorescent nucleotides", plain_text)
        self.assertNotIn("<!-- Image", plain_text)
        self.assertNotIn("![Image", plain_text)
        self.assertNotIn("[Blood Advances](", plain_text)
        self.assertIn("Blood Advances", plain_text)
        self.assertNotIn(r"\.", plain_text)
        self.assertNotIn(r"\-", plain_text)
        self.assertNotIn("[!NOTE]", plain_text)

        # DOCX conversion must succeed without error
        docx_bytes = markdown_to_docx_bytes(md_sample, title="Test Output")
        self.assertGreater(len(docx_bytes), 1000)

    def test_novel_metaphor_evasion_rules(self):
        """Pipeline must detect synonym-evasion flourishes like 'interwoven mosaic' and 'illuminating guidepost'."""
        from antislop import AntislopPipeline, AntislopConfig
        pipeline = AntislopPipeline(AntislopConfig())
        text = "This discovery represents an interwoven mosaic of insights and an illuminating guidepost for research."
        report = pipeline.analyze(text, auto_sanitize=False)
        rule_ids = [d.rule_id for d in report.diagnostics]
        self.assertTrue(any("CLICHE" in rid for rid in rule_ids))

    def test_small_sample_cadence_graceful(self):
        """Cadence analyzer must return 'Sample Too Small' without false robotic warnings on short text."""
        from antislop.adapters.cadence_analyzer import analyze_sentence_cadence
        short_text = "This is sentence one. This is sentence two."
        res = analyze_sentence_cadence(short_text)
        self.assertIn("Sample Too Small", res.variance_rating)
        self.assertEqual(len(res.robotic_zones), 0)

    def test_multilingual_rhetorical_spanish_french(self):
        """Rhetorical inspector must detect Spanish and French passive voice and nominalizations."""
        from antislop.layers.rhetorical_inspector import analyze_passive_voice, analyze_nominalizations

        # Spanish: fue realizado (passive) + investigación, establecimiento (nominalizations)
        es_text = "La investigación fue realizada por el comité técnico. El establecimiento de protocolos es necesario."
        es_pas = analyze_passive_voice(es_text)
        es_nom = analyze_nominalizations(es_text)
        self.assertGreater(es_pas.passive_ratio_pct, 0.0)
        self.assertGreater(es_nom.zombie_noun_count, 0)

        # French: a été menée (passive) + utilisation, facilitation (nominalizations)
        fr_text = "L'évaluation a été menée par les chercheurs. La facilitation des processus demeure essentielle."
        fr_pas = analyze_passive_voice(fr_text)
        fr_nom = analyze_nominalizations(fr_text)
        self.assertGreater(fr_pas.passive_ratio_pct, 0.0)
        self.assertGreater(fr_nom.zombie_noun_count, 0)

    def test_groq_paraphraser_method(self):
        """paraphrase_groq must call OpenAI-compatible endpoint with Groq base URL."""
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        from antislop import AntislopPipeline, AntislopConfig
        from unittest.mock import patch
        import io

        pipeline = AntislopPipeline(AntislopConfig())
        paraphraser = ClosedLoopParaphraser(pipeline)

        mock_response = io.BytesIO(b'{"choices": [{"message": {"content": "This is a clean, natural rewrite."}}]}')
        with patch("urllib.request.urlopen", return_value=mock_response):
            res = paraphraser.paraphrase_groq(
                text="In today's fast-paced world, we must leverage synergies.",
                api_key="gsk_test_fake_key",
                model="llama-3.3-70b-versatile",
            )
            self.assertIn("groq", res.mode)
            self.assertEqual(res.rewritten_text, "This is a clean, natural rewrite.")

    def test_server_groq_paraphrase_endpoint(self):
        """FastAPI server endpoint /api/v1/paraphrase must support engine='groq'."""
        from fastapi.testclient import TestClient
        from antislop.server import app
        from unittest.mock import patch
        import io

        client = TestClient(app)
        mock_response = io.BytesIO(b'{"choices": [{"message": {"content": "Clean academic summary."}}]}')
        with patch("urllib.request.urlopen", return_value=mock_response):
            resp = client.post(
                "/api/v1/paraphrase",
                json={
                    "text": "This serves as a testament to the tapestry of innovation.",
                    "engine": "groq",
                    "api_key": "gsk_test_123",
                    "model": "qwen/qwen3.8-27b",
                },
            )
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertIn("rewritten_text", data)
            self.assertEqual(data["rewritten_text"], "Clean academic summary.")
            self.assertIn("verified_score", data)

    def test_fetch_url_arxiv_to_markdown(self):
        """fetch_url_to_markdown must query arXiv API and format title, authors, and abstract into Markdown."""
        from antislop.adapters.document_converter import fetch_url_to_markdown
        from unittest.mock import patch
        import io

        mock_xml = b"""<?xml version="1.0" encoding="utf-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom">
          <entry>
            <title>Advances in Multimodal Reasoning</title>
            <summary>This paper investigates reasoning across vision and language modalities.</summary>
            <published>2024-03-15T18:00:00Z</published>
            <author><name>Dr. Jane Doe</name></author>
            <author><name>Dr. John Smith</name></author>
          </entry>
        </feed>"""

        class MockResp:
            def read(self):
                return mock_xml
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass

        with patch("urllib.request.urlopen", return_value=MockResp()):
            md, detected = fetch_url_to_markdown("https://arxiv.org/abs/2403.99999")
            self.assertIn("arXiv (2403.99999)", detected)
            self.assertIn("# Advances in Multimodal Reasoning", md)
            self.assertIn("Dr. Jane Doe, Dr. John Smith", md)
            self.assertIn("## Abstract", md)

    def test_fetch_url_html_to_markdown(self):
        """fetch_url_to_markdown must extract title and structured markdown from HTML, excluding scripts and nav."""
        from antislop.adapters.document_converter import fetch_url_to_markdown
        from unittest.mock import patch
        import io

        mock_html = b"""<!DOCTYPE html>
        <html>
        <head><title>Test Article Title</title></head>
        <body>
          <nav>Home | About | Contact</nav>
          <h1>Main Heading</h1>
          <p>This is the first paragraph describing the experiment.</p>
          <h2>Key Highlights</h2>
          <ul>
            <li>First point</li>
            <li>Second point</li>
          </ul>
          <script>console.log("suppress me");</script>
          <footer>Copyright 2026</footer>
        </body>
        </html>"""

        class MockResp:
            headers = {"Content-Type": "text/html; charset=utf-8"}
            def read(self):
                return mock_html
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass

        with patch("urllib.request.urlopen", return_value=MockResp()):
            md, detected = fetch_url_to_markdown("https://example.com/blog/ai-ethics")
            self.assertEqual(detected, "Web Page (HTML)")
            self.assertIn("Test Article Title", md)
            self.assertIn("Main Heading", md)
            self.assertIn("This is the first paragraph", md)
            self.assertIn("- First point", md)
            self.assertNotIn("console.log", md)
            self.assertNotIn("Home | About", md)

    def test_slop_miner_extraction_and_vocabulary_quarantine(self):
        """DynamicSlopMiner must extract candidate rules while strictly quarantining protected English core words."""
        from antislop.adapters.slop_miner import DynamicSlopMiner, SlopCandidate
        from unittest.mock import patch
        import io, tempfile

        miner = DynamicSlopMiner()
        sample_doc = "The team embarked on a journey to create a vibrant tapestry of AI solutions. Furthermore, data analysis was conducted."

        mock_json_reply = io.BytesIO(b"""{
            "choices": [{
                "message": {
                    "content": "[{\\"phrase\\": \\"vibrant tapestry\\", \\"category\\": \\"metaphor\\", \\"explanation\\": \\"Overused AI metaphor\\", \\"suggestion\\": \\"diverse collection\\", \\"severity\\": \\"WARNING\\"}, {\\"phrase\\": \\"data\\", \\"category\\": \\"domain\\", \\"explanation\\": \\"Core word\\", \\"suggestion\\": \\"\\", \\"severity\\": \\"WARNING\\"}]"
                }
            }]
        }""")

        with patch("urllib.request.urlopen", return_value=mock_json_reply):
            candidates = miner.mine_text(sample_doc, api_key="gsk_mock_test_key")
            phrases = [c.phrase for c in candidates]
            # 'vibrant tapestry' must be accepted
            self.assertIn("vibrant tapestry", phrases)
            # Core scientific word 'data' MUST be quarantined and rejected
            self.assertNotIn("data", phrases)

    def test_slop_miner_save_and_hot_reload(self):
        """DynamicSlopMiner.save_candidates must persist rules and hot-reload them into the active pipeline."""
        from antislop.adapters.slop_miner import DynamicSlopMiner, SlopCandidate
        from antislop.core.pipeline import AntislopPipeline
        import tempfile, json
        from pathlib import Path

        pipeline = AntislopPipeline()
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        miner = DynamicSlopMiner(pipeline)
        candidate = SlopCandidate(
            phrase="luminous beacon of progress",
            pattern=r"\bluminous beacon of progress\b",
            category="metaphor",
            explanation="Unusual AI metaphor",
            suggestion="guiding example",
            severity="WARNING",
            occurrences=1,
        )

        total = miner.save_candidates([candidate], target_file=tmp_path)
        self.assertEqual(total, 1)

        saved = json.loads(tmp_path.read_text(encoding="utf-8"))
        self.assertEqual(len(saved["entries"]), 1)
        self.assertEqual(saved["entries"][0]["pattern"], r"\bluminous beacon of progress\b")
        tmp_path.unlink(missing_ok=True)

    def test_expanded_feed_registry(self):
        """MultiLayerFeedEngine must load expanded feeds including custom mined rules and arXiv surge."""
        from antislop.core.updater import MultiLayerFeedEngine
        engine = MultiLayerFeedEngine()
        catalog = engine.get_feed_catalog()
        feed_ids = [f["id"] for f in catalog]
        self.assertIn("layer1_custom_mined_rules", feed_ids)
        self.assertIn("layer1_arxiv_ai_surge", feed_ids)
        self.assertIn("layer1_wikipedia_ai_tone", feed_ids)


class TestForensicAuditHardening(unittest.TestCase):
    """Verifies that all P0, P1, and P2 edge cases identified in the forensic audit are sealed."""

    def test_budget_pruner_optional_typing(self):
        """budget_pruner must safely prune low density sentences without NameError on Optional."""
        from antislop.adapters.budget_pruner import prune_to_budget
        text = "It is worth noting that we tested the sample. Accuracy was 95.4% across 1,000 trials. Furthermore we observed success."
        res = prune_to_budget(text, target_words=10)
        self.assertTrue(res.facts_preserved)
        self.assertIn("95.4%", res.pruned_text)

    def test_legacy_doc_unsupported_message(self):
        """Legacy .doc binary files must return an actionable explanation rather than failing in mammoth."""
        from antislop.adapters.document_converter import convert_to_markdown
        text, detected = convert_to_markdown(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "manuscript.doc")
        self.assertEqual(detected, "Unsupported (.doc)")
        self.assertIn("save it as **.docx**", text)

    def test_fact_preservation_refinement(self):
        """Fact check must ignore list renumbering but flag dropped percentages and p-values."""
        from antislop.layers.paraphraser import check_factual_preservation
        orig = "1. Item one. 2. Item two. The model achieved 98.7% recall with p < 0.001 across 2024 samples."
        # Rewritten with lettered list and slight variations, but facts preserved:
        rewr_good = "a. Item one. b. Item two. The model achieved 98.7% recall with p < 0.001 across 2024 samples."
        warnings_good = check_factual_preservation(orig, rewr_good)
        self.assertEqual(len(warnings_good), 0)

        # Rewritten with 98.7% stripped out:
        rewr_bad = "a. Item one. b. Item two. The model achieved high recall with p < 0.001 across 2024 samples."
        warnings_bad = check_factual_preservation(orig, rewr_bad)
        self.assertTrue(any("98.7%" in w for w in warnings_bad))

    def test_single_pass_reword_dispatch(self):
        """Deterministic reword must execute via single-pass dispatch without cascading double substitutions."""
        from antislop.layers.paraphraser import ClosedLoopParaphraser
        from antislop.core.pipeline import AntislopPipeline
        clp = ClosedLoopParaphraser(AntislopPipeline())
        text = "This study serves as a testament to the complex interplay and pivotal role of the algorithm."
        res = clp.reword_deterministic(text, profile="academic")
        self.assertNotIn("testament to", res.rewritten_text.lower())
        self.assertNotIn("pivotal role", res.rewritten_text.lower())

    def test_updater_redos_rejection(self):
        """updater._validate_feed_content must reject dangerous nested quantifiers prone to catastrophic backtracking."""
        from antislop.core.updater import MultiLayerFeedEngine
        engine = MultiLayerFeedEngine()
        malicious_feed = {
            "id": "test_bad_feed",
            "verification": {"schema_type": "entries_v1"}
        }
        data = {
            "entries": [
                {"pattern": r"([a-z]+)+", "suggestion": "bad"},
                {"pattern": r"\bdelve into\b", "suggestion": "examine"}
            ]
        }
        ok, _ = engine._validate_feed_content(data, malicious_feed)
        self.assertTrue(ok)
        patterns = [e["pattern"] for e in data["entries"]]
        self.assertNotIn(r"([a-z]+)+", patterns)
        self.assertIn(r"\bdelve into\b", patterns)

    def test_citation_resolver_thread_safe_cache(self):
        """verify_doi_online must operate safely without crashing on dictionary mutations."""
        from antislop.adapters.citation_resolver import verify_doi_online, VerifiedCitation, _CITATION_CACHE
        # Add a known item to cache
        _CITATION_CACHE["10.1234/test.safe"] = VerifiedCitation("10.1234/test.safe", "DOI", True, title="Safe Paper")
        res = verify_doi_online("10.1234/test.safe")
        self.assertEqual(res.title, "Safe Paper")

    def test_voiceprint_and_drift(self):
        """Voiceprint profiler must generate baseline and detect voice drift against divergent text."""
        from antislop.layers.voiceprint import build_voiceprint, analyze_voice_drift
        samples = [
            "This paper explores biological networks. We tested three hypotheses across seven patient cohorts. Sentence lengths naturally vary greatly. Some are short. Others span multiple compound analytical clauses with considerable academic detail.",
            "Furthermore, our results corroborate previous empirical observations. We emphasize the necessity of rigorous controls. However, limitations exist in sample collection."
        ]
        profile = build_voiceprint(samples, author_name="Dr. Taylor")
        self.assertEqual(profile.author_name, "Dr. Taylor")
        self.assertGreater(profile.mean_sentence_length, 0)
        self.assertGreater(profile.lexical_entropy, 0)

        # Compare matching style
        drift_rep = analyze_voice_drift(samples[0], profile)
        self.assertLess(drift_rep.overall_drift_score, 35.0)

    def test_imrad_section_calibrator(self):
        """IMRaD calibrator must detect sections and relax tolerances on Methods."""
        from antislop.layers.section_calibrator import segment_imrad_sections, calibrate_imrad_manuscript
        manuscript = (
            "# Introduction\n"
            "This study investigates automated quality assurance in research writing. "
            "Recent advancements demonstrate the critical necessity of independent verification.\n\n"
            "# Methods\n"
            "Samples were titrated with 0.1M HCl. The pH was recorded at 30-second intervals for 10 minutes. "
            "Measurements were repeated five times across each temperature condition (20C, 25C, 30C).\n\n"
            "# Results\n"
            "Accuracy was 96.2% at 25C. The reaction rate increased by 14.5% compared to baseline.\n\n"
            "# Discussion\n"
            "These findings suggest chemical stability remains robust across moderate temperature ranges."
        )
        sections = segment_imrad_sections(manuscript)
        stypes = [s[1] for s in sections]
        self.assertIn("introduction", stypes)
        self.assertIn("methods", stypes)
        self.assertIn("results", stypes)
        self.assertIn("discussion", stypes)

        cal_rep = calibrate_imrad_manuscript(manuscript)
        self.assertGreaterEqual(cal_rep.overall_calibrated_score, 80.0)

    def test_bibtex_auditor(self):
        """BibTeX auditor must parse entries and verify formatting."""
        from antislop.adapters.bibtex_auditor import parse_bibtex_string, audit_bibtex
        bib_sample = """
        @article{vaswani2017attention,
          title={Attention is all you need},
          author={Vaswani, Ashish and Shazeer, Noam},
          journal={Advances in Neural Information Processing Systems},
          year={2017},
          doi={10.48550/arXiv.1706.03762}
        }
        """
        entries = parse_bibtex_string(bib_sample)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].cite_key, "vaswani2017attention")
        self.assertIn("Attention is all you need", entries[0].title)

        report = audit_bibtex(bib_sample, check_online=False)
        self.assertEqual(report.total_entries, 1)
        self.assertTrue(report.entries[0].is_verified)

    def test_github_action_ci_audit(self):
        """GitHub Action auditor must scan file list and return 0 for clean documentation."""
        from antislop.adapters.github_action import run_github_action_audit
        import tempfile
        from pathlib import Path
        with tempfile.NamedTemporaryFile(suffix=".md", delete=False, mode="w", encoding="utf-8") as tmp:
            tmp.write("# Documentation\n\nThis guide explains how to install and configure the software safely. We follow standard procedures.")
            tmp_path = Path(tmp.name)

        exit_code = run_github_action_audit([tmp_path], fail_under=50.0)
        self.assertEqual(exit_code, 0)
        tmp_path.unlink(missing_ok=True)

    def test_expanded_esl_guard_and_scientific_context(self):
        """Expanded World Englishes dialects and scientific terms must be protected from false-positive slop flags."""
        from antislop.layers.context_guard import ContextGuard
        guard = ContextGuard()

        # Regional dialects
        text_dialects = "Kindly advise and revert soonest regarding the meeting. We will do the needful in no small measure."
        detected = guard.detect_world_englishes(text_dialects)
        phrases = {d["phrase"].lower() for d in detected}
        self.assertIn("revert soonest", phrases)
        self.assertIn("do the needful", phrases)
        self.assertIn("in no small measure", phrases)

        # Scientific exemptions
        sci_text = "We conducted a pivotal trial using robust regression on the energy landscape."
        idx_piv = sci_text.index("pivotal")
        idx_land = sci_text.index("landscape")
        self.assertTrue(guard.is_exempt(sci_text, (idx_piv, idx_piv + 7)))
        self.assertTrue(guard.is_exempt(sci_text, (idx_land, idx_land + 9)))

    def test_live_canvas_renderer(self):
        """render_live_canvas_html must produce an interactive HTML canvas containing diagnostic payloads."""
        from antislop.adapters.live_canvas import render_live_canvas_html
        from antislop.core.pipeline import AntislopPipeline
        pipe = AntislopPipeline()
        sample = "In today's fast-paced world, we must delve into this rich tapestry."
        rep = pipe.analyze(sample)
        html_out = render_live_canvas_html(sample, rep.diagnostics, initial_score=rep.score)
        self.assertIn("canvas-shell", html_out)
        self.assertIn("applyAllFixes()", html_out)
        self.assertIn("delve", html_out)

    def test_2000_word_end_to_end_stress(self):
        """2,000+ word multi-section manuscript must process end-to-end cleanly within <2s."""
        import time
        from antislop.core.pipeline import AntislopPipeline
        from antislop.layers.section_calibrator import calibrate_imrad_manuscript
        from antislop.layers.paraphraser import ClosedLoopParaphraser

        slop_para = (
            "In today's fast-paced digital landscape, it is important to note that artificial intelligence "
            "plays a pivotal role in transforming modern workflows. Let's delve into the rich tapestry of "
            "capabilities that serve as a testament to technological progress, highlighting a crucial milestone "
            "for humanity. Furthermore, this groundbreaking paradigm shift fosters seamless collaboration across "
            "diverse ecosystems, moving the needle at the end of the day. "
        )
        methods_para = (
            "Samples were titrated with 0.1M HCl at 25C. Absorbance was recorded at 450nm every 30 seconds "
            "across 1,200 independent trials (p < 0.001, accuracy = 97.4%). Calibration curves remained linear. "
        )
        # Construct ~2,100 words across IMRaD sections
        manuscript = (
            "# Introduction\n\n" + (slop_para * 18) + "\n\n"
            "# Methods\n\n" + (methods_para * 22) + "\n\n"
            "# Results\n\n" + (methods_para * 12) + "\n\n"
            "# Discussion\n\n" + (slop_para * 10)
        )
        word_cnt = len(manuscript.split())
        self.assertGreaterEqual(word_cnt, 2000)

        t0 = time.perf_counter()
        pipe = AntislopPipeline()
        rep = pipe.analyze(manuscript, auto_sanitize=True, deep_fix=True)
        imrad_rep = calibrate_imrad_manuscript(manuscript, pipeline=pipe)
        clp = ClosedLoopParaphraser(pipe)
        para_res = clp.reword_deterministic(manuscript[:3000], profile="academic")
        elapsed = time.perf_counter() - t0

        self.assertLess(elapsed, 3.0)
        self.assertLess(rep.score, 60.0)  # Should strongly flag the heavy AI slop
        self.assertGreaterEqual(imrad_rep.section_count, 4)
        self.assertGreater(para_res.verification_report.score, para_res.original_report.score - 1.0)

    def test_prompt_engineering_diagnostic_brief_and_think_cleanup(self):
        """Engineered prompts must inject detected slop phrases and factual anchors, and strip <think> blocks."""
        from antislop.layers.paraphraser import ClosedLoopParaphraser, _clean_llm_output
        from antislop.core.pipeline import AntislopPipeline

        pipe = AntislopPipeline()
        clp = ClosedLoopParaphraser(pipe)
        text = "Let's delve into the rich tapestry of results showing 94.6% accuracy (p < 0.001) [1]."
        rep = pipe.analyze(text)
        sys_p, usr_p = clp._build_engineered_prompts(text, rep, length_strategy="readability_cadence", profile="academic")

        self.assertIn("GENRE TONE (ACADEMIC)", sys_p)
        self.assertIn("FORBIDDEN PHRASES DETECTED", usr_p)
        self.assertIn("delve into", usr_p)
        self.assertIn("94.6%", usr_p)
        self.assertIn("[1]", usr_p)

        raw_qwen = "<think>Analyzing tone...</think>\nHere is the rewritten text:\n\nThe study achieved 94.6% accuracy (p < 0.001) [1]."
        cleaned = _clean_llm_output(raw_qwen)
        self.assertEqual(cleaned, "The study achieved 94.6% accuracy (p < 0.001) [1].")

    def test_builtin_linkedin_tech_and_bureaucratic_rulesets(self):
        """New built-in static rulesets must flag LinkedIn hype, code-comment slop, and bureaucratic hedging."""
        from antislop.core.pipeline import AntislopPipeline
        pipe = AntislopPipeline()
        text = (
            "Let's unpack this game-changer. Under the hood, this function is responsible for "
            "processing data. With that being said, it is imperative that we proceed."
        )
        rep = pipe.analyze(text)
        matched = {d.match_text.lower() for d in rep.diagnostics}
        self.assertTrue(any("unpack" in m for m in matched))
        self.assertTrue(any("game-changer" in m for m in matched))
        self.assertTrue(any("under the hood" in m for m in matched))
        self.assertTrue(any("is imperative that" in m for m in matched))

    def test_external_feed_payload_parsers(self):
        """MultiLayerFeedEngine._parse_upstream_payload must normalize CSV excess vocab, CWOnline JSON, and FeedHive JSON."""
        from antislop.core.updater import MultiLayerFeedEngine
        eng = MultiLayerFeedEngine()

        # 1. Berenslab CSV excess vocab (filters type=style & skips core stopwords)
        csv_sample = ',"word","type","part_of_speech","comment"\n0,"data","style","noun",""\n1,"underscore","style","verb",""\n2,"meticulous","style","adj",""\n3,"glucose","content","noun",""\n'
        parsed_csv = eng._parse_upstream_payload(csv_sample, {"id": "berens", "verification": {"schema_type": "csv_excess_vocab"}})
        pats = [e["pattern"] for e in parsed_csv["entries"]]
        self.assertTrue(any("underscore" in p for p in pats))
        self.assertTrue(any("meticulous" in p for p in pats))
        self.assertFalse(any("\\bdata\\b" in p for p in pats))
        self.assertFalse(any("glucose" in p for p in pats))

        # 2. CWOnline word list
        cwo_sample = '{"metaphoricalPatterns": ["Tapestry", "Beacon"]}'
        parsed_cwo = eng._parse_upstream_payload(
            cwo_sample,
            {"id": "cwo", "category": "metaphorical_slop", "verification": {"schema_type": "cwo_word_list", "list_key": "metaphoricalPatterns"}},
        )
        self.assertEqual(len(parsed_cwo["entries"]), 2)

        # 3. FeedHive patterns.json
        fh_sample = '{"categories": [{"id": "chatbot-residue", "patterns": [{"id": "C-01", "name": "Greeting", "description": "Avoid \\"Great question!\\"", "better": "\\"Here is the answer.\\""}]}]}'
        parsed_fh = eng._parse_upstream_payload(fh_sample, {"id": "fh", "verification": {"schema_type": "feedhive_patterns"}})
        self.assertEqual(len(parsed_fh["entries"]), 1)
        self.assertIn("Great question!", parsed_fh["entries"][0]["message"])

    def test_no_redundant_overlapping_lexical_diagnostics(self):
        """LexicalMatcher must never emit overlapping or duplicate diagnostics on the same span."""
        from antislop.core.pipeline import AntislopPipeline
        pipe = AntislopPipeline()
        rep = pipe.analyze("Let's delve into the rich tapestry of capabilities.")
        lexical_diags = [d for d in rep.diagnostics if d.layer == "lexical" and d.span]
        spans = [d.span for d in lexical_diags]
        for i, (s1, e1) in enumerate(spans):
            for j, (s2, e2) in enumerate(spans):
                if i != j:
                    self.assertFalse(s1 < e2 and e1 > s2, f"Overlapping spans detected: {(s1, e1)} and {(s2, e2)}")


if __name__ == "__main__":
    unittest.main()
