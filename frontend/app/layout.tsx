import type { Metadata } from "next";
import "./globals.css";
import "./vintage.css";

export const metadata: Metadata = {
  title: "Retrieve | Bennett Campus Lost & Found",
  description: "Report and browse lost and found items at Bennett University.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full">{children}</body>
    </html>
  );
}
