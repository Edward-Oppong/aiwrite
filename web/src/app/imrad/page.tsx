"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Shield, Layers, BookOpen, Play } from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

const SAMPLE_IMRAD = `# Abstract
In today's fast-paced digital landscape, this study evaluates transformer pruning.

# Methods
Samples were centrifuged at 12,000 rpm for 10 minutes at 4 C. Libraries were sequenced on Illumina NovaSeq 6000.

# Results
Accuracy reached 94.2% (p < 0.001) across all 5 benchmarks.

# Discussion
These findings represent a pivotal role in understanding model compression.`;

interface SectionResult {
  title: string;
  section_type: string;
  word_count: number;
  raw_score: number;
  calibrated_score: number;
  status: string;
  diagnostics_count: number;
  pacing_note: string;
}

interface ImradResponse {
  overall_calibrated_score: number;
  overall_status: string;
  total_words: number;
  section_count: number;
  detected_imrad_types: string[];
  sections: SectionResult[];
}

export default function ImradPage() {
  const [text, setText] = useState(SAMPLE_IMRAD);
  const [result, setResult] = useState<ImradResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runCalibrator = async () => {
    if (!text.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/imrad`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setResult(await res.json());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to run IMRaD calibration");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100 flex flex-col">
      <header className="border-b border-zinc-800 bg-zinc-900/70 backdrop-blur px-6 py-3.5 flex items-center justify-between">
        <div className="flex items-center gap-4">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center">
              <Shield className="w-4 h-4 text-white" />
            </div>
            <span className="font-bold text-lg tracking-tight">AntiSlop</span>
          </Link>
          <nav className="flex items-center gap-1 ml-2 text-xs font-medium">
            <Link href="/" className="px-3 py-1.5 rounded-md text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800/60">
              Workspace
            </Link>
            <Link href="/imrad" className="px-3 py-1.5 rounded-md bg-zinc-800 text-white flex items-center gap-1.5">
              <Layers className="w-3.5 h-3.5" /> IMRaD Calibrator
            </Link>
            <Link href="/bib" className="px-3 py-1.5 rounded-md text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800/60 flex items-center gap-1.5">
              <BookOpen className="w-3.5 h-3.5" /> BibTeX Auditor
            </Link>
          </nav>
        </div>

        <button
          onClick={runCalibrator}
          disabled={loading}
          className="flex items-center gap-1.5 bg-blue-600 hover:bg-blue-500 text-white px-4 py-1.5 rounded-lg text-sm font-semibold transition"
        >
          <Play className="w-3.5 h-3.5" /> {loading ? "Calibrating..." : "Calibrate IMRaD"}
        </button>
      </header>

      <main className="max-w-[1280px] w-full mx-auto p-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-6 flex flex-col bg-zinc-900 border border-zinc-800 rounded-xl overflow-hidden">
          <div className="px-4 py-2.5 border-b border-zinc-800 text-xs font-semibold text-zinc-400 uppercase tracking-wider">
            Markdown Manuscript (with # Headings)
          </div>
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            className="flex-1 min-h-[460px] bg-zinc-900 p-5 text-sm text-zinc-100 leading-relaxed resize-none focus:outline-none"
          />
        </div>

        <div className="lg:col-span-6 space-y-4">
          {error && (
            <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-300 text-sm">
              {error}
            </div>
          )}

          {result ? (
            <>
              <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-5 flex items-center justify-between">
                <div>
                  <div className="text-xs uppercase tracking-wider text-zinc-400">Overall Calibrated Score</div>
                  <div className="text-3xl font-bold text-emerald-400 mt-1">
                    {result.overall_calibrated_score.toFixed(1)}/100
                  </div>
                </div>
                <div className="text-right text-xs text-zinc-400">
                  <div className="text-sm font-semibold text-zinc-100">{result.overall_status}</div>
                  <div>{result.section_count} sections &middot; {result.total_words} words</div>
                </div>
              </div>

              <div className="space-y-3">
                {result.sections.map((s, idx) => (
                  <div key={idx} className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
                    <div className="flex items-center justify-between mb-1">
                      <span className="font-semibold text-sm text-zinc-100">
                        {s.title} <span className="text-xs text-zinc-400 font-mono">({s.section_type})</span>
                      </span>
                      <span className={`text-sm font-bold ${s.status === "PASSED" ? "text-emerald-400" : s.status === "FLAGGED" ? "text-amber-400" : "text-red-400"}`}>
                        {s.calibrated_score.toFixed(1)}/100
                      </span>
                    </div>
                    <div className="text-xs text-zinc-400">
                      Raw: {s.raw_score.toFixed(1)} &middot; Words: {s.word_count} &middot; Diagnostics: {s.diagnostics_count}
                    </div>
                    <div className="text-xs text-zinc-300 mt-2">{s.pacing_note}</div>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-8 text-center text-sm text-zinc-400">
              Click <strong>Calibrate IMRaD</strong> to score each manuscript section with domain-aware cadence tolerances.
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
