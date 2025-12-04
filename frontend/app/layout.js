export const metadata = {
  title: "OutreachOS",
  description: "AI-powered intent & outreach demo",
};

export default function RootLayout({ children }) {
  return (
    <html lang="en">
      <body style={{ fontFamily: "system-ui", margin: 0, padding: "16px" }}>
        {children}
      </body>
    </html>
  );
}
