import { LanguageProvider } from "../lib/language";
import "./style.css";
export const metadata = {
  title: "MandiMitra | Market & trade",
  description: "Explore observed mandi prices and trade produce.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header>
          <b>MandiMitra</b>
          <span>Market & trade</span>
        </header>
        <main>
          <LanguageProvider>{children}</LanguageProvider>
        </main>
      </body>
    </html>
  );
}
