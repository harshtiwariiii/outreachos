import "./globals.css";
import Shell from "@/components/Shell";

export const metadata = {
  title: { default: "OutreachOS", template: "%s · OutreachOS" },
  description: "AI-powered buyer-intent and outreach platform for SDR teams",
};

// Applies the saved / OS theme before first paint to avoid a light flash.
const themeScript = `(function(){try{var t=localStorage.getItem('theme');if(!t){t=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}document.documentElement.dataset.theme=t}catch(e){}})();`;

export default function RootLayout({ children }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
