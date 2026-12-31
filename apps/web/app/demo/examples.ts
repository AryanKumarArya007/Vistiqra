// Reviewed, public examples only. Never put visitor questions in this cache.
export const examples = [
  {
    file: "Neon_AI for every worker.pdf",
    title: "Verisight",
    detail: "PDF · 14 pages",
    question: "How does Verisight handle a corrected measurement?",
    answer:
      "When a worker corrects a length, Verisight **withdraws the old area immediately**. If the new length lacks supporting evidence, the area stays open until the worker supplies it. This keeps a stale calculation out of the report.",
    page: 8,
  },
  {
    file: "FIFA.csv",
    title: "FIFA player stats",
    detail: "CSV · 199 rows",
    question: "Who had the three highest player ratings?",
    answer:
      "The three highest **match ratings** in the CSV are shown below. These use `player_rating`, which is separate from the tournament rating.\n\n| Player | Team | Rating | Data row |\n|---|---|---:|---:|\n| Gavi Ramos | Spain | 8.3 | 3 |\n| Memphis Zerrouki | Netherlands | 8.2 | 85 |\n| Stephan Guglielmo | Italy | 7.9 | 185 |",
    page: 1,
  },
  {
    file: "Advanced Technology Engineer Internship JD.pdf",
    title: "Accenture internship",
    detail: "PDF · 2 pages",
    question: "Who is eligible and which AI skills are a plus?",
    answer:
      "Accenture lists **2028 graduates** as eligible for the Advanced Technology Engineer internship.\n\n- **Foundations** — exposure to supervised learning, neural networks or natural language processing through projects, certifications or coursework.\n- **A plus** — familiarity with TensorFlow, PyTorch, Scikit-learn or OpenCV.\n- **Practical interest** — applying AI to real business and technology problems.",
    page: 1,
  },
  {
    file: "the_lost_document_complete_project_documentation.pdf",
    title: "The Lost Document",
    detail: "PDF · 16 pages",
    question: "How should The Lost Document structure a reply?",
    answer:
      "The handover recommends seven parts.\n\n1. **Recommended answer** with any necessary conditions.\n2. **Confidence** and why the evidence supports it.\n3. **Evidence assessment** covering sources, dates, findings and quality.\n4. **Conflicts** and how to interpret them.\n5. **Conditions to verify** before acting.\n6. **Next action** with an owner only if supported.\n7. **Client-ready draft** kept separate from internal analysis.",
    page: 5,
  },
  {
    file: "Shopping.png",
    title: "Online shopping UML",
    detail: "PNG · Use case diagram",
    question: "How do new and registered customers differ in the diagram?",
    answer:
      "Both are specializations of **Web Customer**, so they share the ability to view items and make a purchase. The diagram gives each a distinct association.\n\n- **New Customer** connects to *Client Register*.\n- **Registered Customer** connects to *Checkout*.",
    page: 1,
  },
];
export const fileURL = (file: string) => "/demo/" + encodeURIComponent(file);
