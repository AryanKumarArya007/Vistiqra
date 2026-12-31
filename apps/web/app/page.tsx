import {
  ArrowUpRight,
  ArrowDown,
  Files,
  ScanText,
  BookOpenText,
  Layers,
  Play,
} from "lucide-react";
import { Brand, Landscape } from "@/components/landscape";
import { Eclipse } from "@/components/eclipse";
import "./eclipse.css";
export default function Landing() {
  return (
    <main className="home">
      <div className="eclipse-track" id="home">
        <section className="hero">
          <Landscape moving />
          <Eclipse />
          <header className="nav">
            <Brand />
            <nav>
              <a href="#home">Home</a>
              <a href="#how">How it works</a>
              <a href="/chat?login=1">Sign in</a>
            </nav>
            <div className="hero-actions">
              <a className="demo-link" href="/demo">
                <Play size={14} /> Demo
              </a>
              <a className="pill" href="/chat">
                Try Vistiqra <ArrowUpRight size={18} />
              </a>
            </div>
          </header>
          <h1>
            Ask your<span>documents</span>
          </h1>
          <div className="heroBase">
            <a href="#how" className="scroll">
              <span>
                <ArrowDown size={21} />
              </span>
              Explore how it works
            </a>
            <p>
              Bring your files together.
              <br />
              Ask a question and follow the
              <br />
              answer back to the page.
            </p>
          </div>
        </section>
      </div>
      <div className="details">
        <section className="how" id="how" tabIndex={-1}>
          <div className="eyebrow">
            <Layers size={17} /> How it works
          </div>
          <h2>From files to facts.</h2>
          <div className="steps">
            {[
              [
                Files,
                "Bring your files",
                "Upload reports, spreadsheets or scans. Each chat searches only the files you add to it.",
              ],
              [
                ScanText,
                "Ask across documents",
                "Compare details, find a figure or ask a follow-up in plain language.",
              ],
              [
                BookOpenText,
                "Check the source",
                "See file names and page references alongside answers so you can verify the details.",
              ],
            ].map(([Icon, title, text]: any, i) => (
              <article key={i}>
                <div className="flex justify-between">
                  <Icon strokeWidth={1.4} />
                  <small>0{i + 1}</small>
                </div>
                <h3>{title}</h3>
                <p>{text}</p>
              </article>
            ))}
          </div>
          <a href="/chat" className="pill">
            Start a chat <ArrowUpRight size={18} />
          </a>
        </section>
        <footer>
          <Brand />
          <small>© Vistiqra</small>
          <a href="/chat?login=1">Sign in ↗</a>
        </footer>
      </div>
    </main>
  );
}
