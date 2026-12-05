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
        <main>{children}</main>
      </body>
    </html>
  );
}
