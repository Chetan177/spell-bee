import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Spell Bee Voice Bot",
  description: "A voice-based Spell Bee game powered by Pipecat.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
