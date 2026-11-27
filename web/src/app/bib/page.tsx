"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Shield, Layers, BookOpen, CheckCircle2, AlertTriangle } from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

const SAMPLE_BIB = `@article{vaswani2017attention,
  title={Attention is all you need},
  author={Vaswani, Ashish and Shazeer, Noam},
  year={2017},
  doi={10.48550/arXiv.1706.03762}
}

@article{hallucinated2025phantom,
  title={Quantum Neural Tapestry in Fast-Paced Landscapes},
  author={Doe, John},
  year={2025},
  doi={10.9999/invalid.phantom.001}
}`;

interface BibEntry {
  cite_key: string;
  entry_type: string;
  title: string;
  authors: string;
  year: string;
  doi?: string;
  is_verified: boolean;
  verification_source?: string;
  error_message?: string;
}

interface BibReport {
  status: string;
  summary: string;
  total_entries: number;
  verified_count: number;
  suspicious_count: number;
  entries: BibEntry[];
}

export default function BibPage() {
  const [bibText, setBibText] = useState(SAMPLE_BIB);
  const [report, setReport] = useState<BibReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runAudit = async () => {
    if (!bibText.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/bibtex`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ bibtex: bibText, check_online: true }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setReport(await res.json());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to audit BibTeX");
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
            <Link href="/imrad" className="px-3 py-1.5 rounded-md text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800/60 flex items-center gap-1.5">
              <Layers className="w-3.5 h-3.5" /> IMRaD Calibrator
            </Link>
            <Link href="/bib" className="px-3 py-1.5 rounded-md bg-zinc-800 text-white flex items-center gap-1.5">
              <BookOpen className="w-3.5 h-3.5" /> BibTeX Auditor
            </Link>
          </nav>
        </div>

        <button
          onClick={runAudit}
          disabled={loading}
          className="flex items-center gap-1.5 bg-blue-600 hover:bg-blue-500 text-white px-4 py-1.5 rounded-lg text-sm font-semibold transition"
        >
          {loading ? "Querying Crossref..." : "Audit Citations"}
        </button>
      </header>

      <main className="max-w-[1280px] w-full mx-auto p-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-6 flex flex-col bg-zinc-900 border border-zinc-800 rounded-xl overflow-hidden">
          <div className="px-4 py-2.5 border-b border-zinc-800 text-xs font-semibold text-zinc-400 uppercase tracking-wider">
            BibTeX Entries (.bib)
          </div>
          <textarea
            value={bibText}
            onChange={(e) => setBibText(e.target.value)}
            className="flex-1 min-h-[460px] bg-zinc-900 p-5 font-mono text-xs text-zinc-100 leading-relaxed resize-none focus:outline-none"
          />
        </div>

        <div className="lg:col-span-6 space-y-4">
          {error && (
            <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-red-300 text-sm">
              {error}
            </div>
          )}

          {report ? (
            <>
              <div className="grid grid-cols-3 gap-3">
                <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
                  <div className="text-xs text-zinc-400">Total</div>
                  <div className="text-2xl font-bold mt-1">{report.total_entries}</div>
                </div>
                <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
                  <div className="text-xs text-zinc-400">Verified</div>
                  <div className="text-2xl font-bold text-emerald-400 mt-1">{report.verified_count}</div>
                </div>
                <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
                  <div className="text-xs text-zinc-400">Suspicious</div>
                  <div className="text-2xl font-bold text-red-400 mt-1">{report.suspicious_count}</div>
                </div>
              </div>

              <div className="space-y-3">
                {report.entries.map((e, idx) => (
                  <div key={idx} className="bg-zinc-900 border border-zinc-800 rounded-xl p-4">
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <span className="font-mono text-xs font-bold text-blue-400">
                        @{e.entry_type}{"{"}{e.cite_key}{"}"}
                      </span>
                      {e.is_verified ? (
                        <span className="flex items-center gap-1 text-xs text-emerald-400 font-semibold">
                          <CheckCircle2 className="w-3.5 h-3.5" /> Verified
                        </span>
                      ) : (
                        <span className="flex items-center gap-1 text-xs text-red-400 font-semibold">
                          <AlertTriangle className="w-3.5 h-3.5" /> Suspicious
                        </span>
                      )}
                    </div>
                    <div className="text-sm font-medium text-zinc-100">{e.title}</div>
                    <div className="text-xs text-zinc-400 mt-1">
                      {e.authors} ({e.year}) {e.doi ? `· DOI: ${e.doi}` : ""}
                    </div>
                    {e.error_message && (
                      <div className="text-xs text-red-300 mt-2">{e.error_message}</div>
                    )}
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="bg-zinc-900 border border-zinc-800 rounded-xl p-8 text-center text-sm text-zinc-400">
              Click <strong>Audit Citations</strong> to verify DOIs against Crossref and uncover hallucinated references.
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
