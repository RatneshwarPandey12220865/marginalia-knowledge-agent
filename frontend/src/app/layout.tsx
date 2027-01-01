import "@fontsource-variable/figtree";
import "@fontsource-variable/newsreader";
import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Marginalia", template: "%s | Marginalia" },
  description: "Answers from your company's documents, with the source in the margin",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
