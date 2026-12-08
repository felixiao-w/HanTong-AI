import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "HanTong AI — Interactive Mandarin & Decision Studio",
  description:
    "Studio interaktif 6 modul pemecahan masalah Bahasa Mandarin & eksplorasi budaya Tiongkok: HSK Quiz & Ujian, Hanzi Stroke Lab, Sentence Translator, C-Drama Matchmaker, Kuliner Tiongkok, dan Shopping Advisor.",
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
