import "@fontsource-variable/oswald/wght.css";
import "@fontsource-variable/inter/wght.css";
import "@fontsource/jetbrains-mono/latin-400.css";
import "./global.css";
export const metadata = {
  title: "Vistiqra — Ask your documents",
  description:
    "Search across your files and trace each answer back to its source.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
