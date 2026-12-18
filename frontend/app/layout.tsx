import type { Metadata } from "next";

import "./globals.css";
import { AppShell } from "@/components/AppShell";
import { ThemeProvider } from "@/components/ThemeProvider";

export const metadata: Metadata = {
  title: "WindowsPulse — System Performance & Reliability Analyzer",
  description:
    "Understand. Monitor. Diagnose. Optimize. Real Windows performance telemetry, process analysis, reliability events and diagnostic reports.",
};

const themeScript = `
try {
  var stored = localStorage.getItem('wp-theme');
  var dark = stored !== 'light';
  document.documentElement.classList.toggle('dark', dark);
} catch (e) {
  document.documentElement.classList.add('dark');
}
`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="font-sans antialiased">
        <ThemeProvider>
          <AppShell>{children}</AppShell>
        </ThemeProvider>
      </body>
    </html>
  );
}
