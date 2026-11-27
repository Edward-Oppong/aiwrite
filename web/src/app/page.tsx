"use client";

import React, { useState, useEffect, useCallback, useMemo } from "react";
import Link from "next/link";
import {
  Shield,
  Sparkles,
  Zap,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Copy,
  Check,
  BookOpen,
  Layers,
  Download,
} from "lucide-react";

interface Diagnostic {
  layer: string;
  rule_id: string;
  severity: string;
  message: string;
  match_text: string;
  suggestion: string;
}

interface Metrics {
  total_words: number;
  total_sentences: number;
  burstiness: number;
  lexical_entropy: number;
  em_dash_rate: number;
  slop_density: number;
  flesch_reading_ease: number;
  flesch_kincaid_grade: number;
}

interface AnalysisReport {
  score: number;
  status: string;
  metrics: Metrics;
  diagnostics: Diagnostic[];
  remediated_text?: string;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

const SAMPLE_TEXT = `In today's fast-paced digital landscape, it is important to note that artificial intelligence plays a pivotal role in modern workflows. Let's delve into the rich tapestry of capabilities that serve as a testament to technological progress, highlighting a crucial milestone for humanity.`;

export default function AntiSlopWorkspace() {
  const [text, setText] = useState<string>(SAMPLE_TEXT);
  const [profile, setProfile] = useState<string>("balanced");
  const [report, setReport] = useState<AnalysisReport | null>(null);
  const [loading, setLoading] = useState<boolean>(false);
  const [paraphrasing, setParaphrasing] = useState<boolean>(false);
  const [humanized, setHumanized] = useState<boolean>(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [copied, setCopied] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<"edit" | "canvas">("edit");

  const runAnalysis = useCallback(async (content: string, prof: string) => {
    if (!content.trim()) {
      setReport(null);
      return;
    }
    setLoading(true);
    setApiError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: content, profile: prof, deep_fix: false }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: AnalysisReport = await res.json();
      setReport(data);
    } catch (err: unknown) {
      setApiError(err instanceof Error ? err.message : "Failed to reach AntiSlop API on :8000");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      runAnalysis(text, profile);
    }, 350);
    return () => clearTimeout(timer);
  }, [text, profile, runAnalysis]);

  const handleDeepFix = async () => {
    if (!text.trim()) return;
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/v1/remediate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, deep_fix: true }),
      });
      const data = await res.json();
      if (data.remediated_text) {
        setText(data.remediated_text);
        setHumanized(true);
      }
    } catch (err: unknown) {
      setApiError(err instanceof Error ? err.message : "Remediation failed");
    } finally {
      setLoading(false);
    }
  };

  const handleParaphrase = async (engine: "deterministic" | "groq") => {
    if (!text.trim()) return;
    setParaphrasing(true);
    setApiError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/paraphrase`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, engine, length_strategy: "readability_cadence" }),
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      if (data.rewritten_text) {
        setText(data.rewritten_text);
        setHumanized(true);
      }
    } catch (err: unknown) {
      setApiError(err instanceof Error ? err.message : "Paraphrase failed");
    } finally {
      setParaphrasing(false);
    }
  };

  const acceptSuggestion = (matchText: string, suggestion: string) => {
    if (!matchText || !suggestion) return;
    const cleanCand = suggestion.split(",")[0].trim();
    if (!cleanCand) return;
    setText((prev) => prev.replace(matchText, cleanCand));
  };

  const copyText = () => {
    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const downloadMarkdown = () => {
    const blob = new Blob([text], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "antislop_cleaned.md";
    a.click();
    URL.revokeObjectURL(url);
  };

  // Build highlighted segments for Interactive Highlights canvas
  const highlightedNodes = useMemo(() => {
    const diags = (report?.diagnostics ?? []).filter((d) => d.match_text && d.match_text.trim().length > 0);
    if (!diags.length) return [{ text, diag: null as Diagnostic | null }];

    type Span = { start: number; end: number; diag: Diagnostic };
    const spans: Span[] = [];
    const lowerText = text.toLowerCase();

    for (const d of diags) {
      const idx = lowerText.indexOf(d.match_text.toLowerCase());
      if (idx !== -1) {
        const overlaps = spans.some((s) => idx < s.end && idx + d.match_text.length > s.start);
        if (!overlaps) {
          spans.push({ start: idx, end: idx + d.match_text.length, diag: d });
        }
      }
    }
    spans.sort((a, b) => a.start - b.start);

    const nodes: { text: string; diag: Diagnostic | null }[] = [];
    let cursor = 0;
    for (const s of spans) {
      if (s.start > cursor) {
        nodes.push({ text: text.slice(cursor, s.start), diag: null });
      }
      nodes.push({ text: text.slice(s.start, s.end), diag: s.diag });
      cursor = s.end;
    }
    if (cursor < text.length) {
      nodes.push({ text: text.slice(cursor), diag: null });
    }
    return nodes;
  }, [text, report]);

  const scoreColor =
    !report ? "text-zinc-400" :
    report.score >= 85 ? "text-emerald-400" :
    report.score >= 60 ? "text-amber-400" : "text-red-400";

  const hasDoc = text.trim().length > 0;
  const hasReport = report !== null;

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100 flex flex-col">
      {/* Header */}
      <header className="border-b border-zinc-800 bg-zinc-900/70 backdrop-blur px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center shadow-lg shadow-blue-600/20">
              <Shield className="w-4 h-4 text-white" />
            </div>
            <span className="font-bold text-lg tracking-tight">AntiSlop</span>
          </Link>
          <nav className="flex items-center gap-1 ml-2 text-xs font-medium">
            <Link href="/" className="px-3 py-1.5 rounded-md bg-zinc-800 text-white">
              Workspace
            </Link>
            <Link href="/imrad" className="px-3 py-1.5 rounded-md text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800/60 flex items-center gap-1.5">
              <Layers className="w-3.5 h-3.5" /> IMRaD Calibrator
            </Link>
            <Link href="/bib" className="px-3 py-1.5 rounded-md text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800/60 flex items-center gap-1.5">
              <BookOpen className="w-3.5 h-3.5" /> BibTeX Auditor
            </Link>
          </nav>
        </div>

        <div className="flex items-center gap-2.5">
          <select
            value={profile}
            onChange={(e) => setProfile(e.target.value)}
            className="bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-1.5 text-sm text-zinc-200 focus:outline-none focus:border-blue-500"
          >
            <option value="balanced">Profile: Balanced</option>
            <option value="academic">Profile: Academic</option>
            <option value="technical-docs">Profile: Technical Docs</option>
            <option value="journalism">Profile: Journalism</option>
            <option value="creative-essay">Profile: Creative Essay</option>
            <option value="legal-brief">Profile: Legal Brief</option>
          </select>

          <button
            onClick={handleDeepFix}
            disabled={loading}
            className="flex items-center gap-1.5 bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 text-zinc-200 px-3 py-1.5 rounded-lg text-sm font-medium transition"
          >
            <Zap className="w-3.5 h-3.5 text-amber-400" /> Deep Fix
          </button>

          <button
            onClick={() => handleParaphrase("groq")}
            disabled={paraphrasing}
            className="flex items-center gap-1.5 bg-blue-600 hover:bg-blue-500 text-white px-3.5 py-1.5 rounded-lg text-sm font-semibold transition"
          >
            <Sparkles className="w-3.5 h-3.5" />
            {paraphrasing ? "Polishing..." : "Groq Humanize"}
          </button>
        </div>
      </header>

      {/* 3-Step Workflow Stepper */}
      <div className="max-w-[1440px] w-full mx-auto px-6 pt-5">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <div className={`flex items-center gap-3 px-4 py-2.5 rounded-lg border ${hasDoc ? "border-emerald-500/40 bg-emerald-500/5" : "border-blue-500 bg-blue-500/10"}`}>
            <span className={`w-6 h-6 rounded-full text-xs font-bold flex items-center justify-center ${hasDoc ? "bg-emerald-500 text-white" : "bg-blue-600 text-white"}`}>
              {hasDoc ? "✓" : "1"}
            </span>
            <div>
              <div className="text-xs font-semibold text-zinc-100">Ingest Document</div>
              <div className="text-[11px] text-zinc-400">Paste or edit prose in real time</div>
            </div>
          </div>
          <div className={`flex items-center gap-3 px-4 py-2.5 rounded-lg border ${hasReport ? "border-emerald-500/40 bg-emerald-500/5" : hasDoc ? "border-blue-500 bg-blue-500/10" : "border-zinc-800 bg-zinc-900 opacity-60"}`}>
            <span className={`w-6 h-6 rounded-full text-xs font-bold flex items-center justify-center ${hasReport ? "bg-emerald-500 text-white" : hasDoc ? "bg-blue-600 text-white" : "bg-zinc-800 text-zinc-400"}`}>
              {hasReport ? "✓" : "2"}
            </span>
            <div>
              <div className="text-xs font-semibold text-zinc-100">Forensic Audit &amp; Canvas</div>
              <div className="text-[11px] text-zinc-400">Inspect tells &amp; click fixes inline</div>
            </div>
          </div>
          <div className={`flex items-center gap-3 px-4 py-2.5 rounded-lg border ${humanized ? "border-emerald-500/40 bg-emerald-500/5" : hasReport ? "border-blue-500 bg-blue-500/10" : "border-zinc-800 bg-zinc-900 opacity-60"}`}>
            <span className={`w-6 h-6 rounded-full text-xs font-bold flex items-center justify-center ${humanized ? "bg-emerald-500 text-white" : hasReport ? "bg-blue-600 text-white" : "bg-zinc-800 text-zinc-400"}`}>
              {humanized ? "✓" : "3"}
            </span>
            <div>
              <div className="text-xs font-semibold text-zinc-100">Humanize &amp; Export</div>
              <div className="text-[11px] text-zinc-400">Groq rewrite &amp; clean download</div>
            </div>
          </div>
        </div>
      </div>

      {apiError && (
        <div className="mx-6 mt-4 p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-300 text-sm">
          Backend connection error: {apiError}. Ensure FastAPI is running on port 8000 (`python start.py --no-browser`).
        </div>
      )}

      {/* Main Split Workspace */}
      <main className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-6 p-6 max-w-[1440px] w-full mx-auto">
        {/* Left: Live Editor / Interactive Canvas */}
        <div className="lg:col-span-7 flex flex-col bg-zinc-900 border border-zinc-800 rounded-xl overflow-hidden">
          <div className="px-4 py-2.5 border-b border-zinc-800 flex items-center justify-between bg-zinc-900">
            <div className="flex items-center gap-2">
              <button
                onClick={() => setViewMode("edit")}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition ${
                  viewMode === "edit" ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                Raw Editor
              </button>
              <button
                onClick={() => setViewMode("canvas")}
                className={`px-3 py-1 rounded-md text-xs font-semibold transition ${
                  viewMode === "canvas" ? "bg-zinc-800 text-white" : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                Interactive Highlights ({report?.diagnostics.length ?? 0})
              </button>
            </div>

            <div className="flex items-center gap-3 text-xs text-zinc-400">
              <span>{report?.metrics.total_words ?? 0} words</span>
              <button onClick={copyText} className="flex items-center gap-1 hover:text-zinc-200">
                {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                {copied ? "Copied" : "Copy"}
              </button>
              <button onClick={downloadMarkdown} className="flex items-center gap-1 hover:text-zinc-200">
                <Download className="w-3.5 h-3.5" /> .md
              </button>
            </div>
          </div>

          {viewMode === "edit" ? (
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Paste or type your manuscript here for real-time forensic analysis..."
              className="flex-1 w-full min-h-[480px] bg-zinc-900 p-5 text-zinc-100 text-[15px] leading-relaxed resize-none focus:outline-none"
            />
          ) : (
            <div className="flex-1 p-5 min-h-[480px] overflow-y-auto text-[15px] leading-relaxed whitespace-pre-wrap">
              {highlightedNodes.map((node, idx) =>
                node.diag ? (
                  <button
                    key={idx}
                    type="button"
                    title={`${node.diag.rule_id}: ${node.diag.suggestion || node.diag.message}`}
                    onClick={() => {
                      if (node.diag?.suggestion) {
                        acceptSuggestion(node.text, node.diag.suggestion);
                      }
                    }}
                    className="inline px-1 py-0.5 rounded bg-amber-500/20 border-b-2 border-amber-400 text-amber-200 hover:bg-emerald-500/25 hover:border-emerald-400 hover:text-emerald-200 transition cursor-pointer"
                  >
                    {node.text}
                  </button>
                ) : (
                  <span key={idx}>{node.text}</span>
                )
              )}
            </div>
          )}
        </div>

        {/* Right: Real-Time Telemetry & Diagnostics */}
        <div className="lg:col-span-5 flex flex-col gap-4">
          {/* Score Card */}
          <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5">
            <div className="flex items-center justify-between mb-4">
              <div>
                <div className="text-xs uppercase tracking-wider text-zinc-400 font-semibold">Quality Score</div>
                <div className={`text-4xl font-bold mt-1 ${scoreColor}`}>
                  {report ? `${Math.round(report.score)}/100` : "--"}
                </div>
              </div>
              <div className="flex items-center gap-2 text-sm font-semibold">
                {report?.status === "PASSED" && <CheckCircle2 className="w-5 h-5 text-emerald-400" />}
                {report?.status === "FLAGGED" && <AlertTriangle className="w-5 h-5 text-amber-400" />}
                {report?.status === "REJECTED" && <XCircle className="w-5 h-5 text-red-400" />}
                <span>{report?.status || (loading ? "Analyzing..." : "Ready")}</span>
              </div>
            </div>

            {report && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-3 border-t border-zinc-800 text-xs">
                <div>
                  <div className="text-zinc-500">Burstiness</div>
                  <div className="font-semibold text-zinc-200 mt-0.5">{report.metrics.burstiness.toFixed(1)}</div>
                </div>
                <div>
                  <div className="text-zinc-500">Entropy</div>
                  <div className="font-semibold text-zinc-200 mt-0.5">{report.metrics.lexical_entropy.toFixed(3)}</div>
                </div>
                <div>
                  <div className="text-zinc-500">Slop Density</div>
                  <div className="font-semibold text-zinc-200 mt-0.5">{report.metrics.slop_density.toFixed(1)}%</div>
                </div>
                <div>
                  <div className="text-zinc-500">Flesch Ease</div>
                  <div className="font-semibold text-zinc-200 mt-0.5">{report.metrics.flesch_reading_ease.toFixed(1)}</div>
                </div>
              </div>
            )}
          </div>

          {/* Diagnostics Stream */}
          <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4 flex-1 overflow-y-auto max-h-[380px]">
            <div className="text-xs uppercase tracking-wider text-zinc-400 font-semibold mb-3">
              Diagnostics ({report?.diagnostics.length ?? 0})
            </div>

            {!report?.diagnostics.length ? (
              <div className="text-sm text-zinc-500 py-8 text-center">
                No AI tells or Unicode leaks detected.
              </div>
            ) : (
              <div className="space-y-2.5">
                {report.diagnostics.map((d, idx) => (
                  <div
                    key={`${d.rule_id}-${idx}`}
                    className="p-3 rounded-lg bg-zinc-950 border border-zinc-800 border-l-4 border-l-blue-500 text-sm"
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="font-mono text-xs font-bold text-blue-400">{d.rule_id}</span>
                      <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-300">
                        {d.severity}
                      </span>
                    </div>
                    <p className="text-zinc-300 text-xs leading-relaxed">{d.message}</p>
                    {d.match_text && (
                      <div className="mt-1.5 font-mono text-[11px] text-amber-300 bg-amber-500/10 px-2 py-0.5 rounded inline-block">
                        &ldquo;{d.match_text}&rdquo;
                      </div>
                    )}
                    {d.suggestion && d.match_text && (
                      <div className="mt-2">
                        <button
                          onClick={() => acceptSuggestion(d.match_text, d.suggestion)}
                          className="text-xs bg-emerald-500/15 hover:bg-emerald-500/25 text-emerald-300 border border-emerald-500/30 px-2.5 py-1 rounded font-medium transition"
                        >
                          ⚡ Accept &rarr; {d.suggestion.split(",")[0]}
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
