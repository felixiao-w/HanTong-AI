import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "HanTong AI — Smart Multi-Agent Mandarin Assistant",
  description:
    "Platform belajar dan eksplorasi Bahasa Mandarin berbasis LangGraph Multi-Agent (6 AI Agent Spesialis) dan SQLite FTS5 Precision Retrieval.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="id">
      <body className="min-h-screen bg-[#FAFAF8] text-zinc-900 antialiased">
        {children}
      </body>
    </html>
  );
}
