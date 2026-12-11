import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "AgentBench — Local Reliability Lab",
  description: "Measure local agent reliability with reproducible benchmarks.",
};
export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
