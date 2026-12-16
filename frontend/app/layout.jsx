import "./globals.css";

export const viewport = { width: "device-width", initialScale: 1 };

export const metadata = {
  title: "AskPDF — Research Desk",
  description: "A research desk for your documents — retrieve, cross-check, verify.",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@0,6..72,400;0,6..72,500;0,6..72,600;1,6..72,500&family=Work+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="font-body text-[14.5px] leading-[1.55] text-ink bg-bg">{children}</body>
    </html>
  );
}