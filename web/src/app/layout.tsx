import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AntiSlop — Forensic AI Text Quality Workspace",
  description: "Deterministic, offline-first AI slop analyzer & real-time humanizer",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-zinc-950 text-zinc-50 antialiased">
        {children}
      </body>
    </html>
  );
}
