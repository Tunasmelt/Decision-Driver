import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "HowSure", template: "%s · HowSure" },
  icons: { icon: "/icon-192.png", apple: "/icon-192.png" },
  appleWebApp: { title: "HowSure" },
};

// The same colours as --page in globals.css, which can't be used here.
export const viewport: Viewport = {
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f4f6f8" },
    { media: "(prefers-color-scheme: dark)", color: "#11161c" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // The scroll padding keeps a focused field clear of the bottom bar on a phone.
    <html lang="en" className="scroll-pb-24 md:scroll-pb-0">
      <body>{children}</body>
    </html>
  );
}
