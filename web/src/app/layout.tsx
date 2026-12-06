import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PropAgent AI | Better Investment Decisions",
  description:
    "A Pakistan real-estate research workspace. Estimates are evidence-based and include limitations.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
