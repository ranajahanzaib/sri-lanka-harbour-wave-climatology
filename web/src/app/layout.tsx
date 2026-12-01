import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "LITTORAL — Sri Lanka Wave Atlas",
  description: "Explore the changing character of Sri Lanka's coastal waters.",
  icons: { icon: "/icon.svg", shortcut: "/icon.svg" },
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
