import "./fonts.css";
import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Gutenberg Cache",
  description: "Cache Project Gutenberg books on demand",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
