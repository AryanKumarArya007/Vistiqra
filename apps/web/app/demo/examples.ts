// Reviewed, public examples only. Never put visitor questions in this cache.
export const examples = [
  {
    file: "Neon_AI for every worker.pdf",
    title: "Verisight",
    detail: "PDF · 14 pages",
    questions: [
      {
        question: "How does Verisight handle a corrected measurement?",
        answer:
          "When a worker corrects a length, Verisight **withdraws the old area immediately**. If the new length lacks supporting evidence, the area stays open until the worker supplies it. This keeps a stale calculation out of the report.",
        page: 8,
      },
      {
        question: "What are the pilot’s accuracy and speed targets?",
        answer:
          "The proposed targets are **at least 95%** accuracy for critical numbers and units after confirmation and **at least 0.90 F1** for contradiction detection. Median response time targets are **2.5 seconds for speech** and **5 seconds for images**. These are goals, not measured results.",
        page: 13,
      },
    ],
  },
  {
    file: "FIFA.csv",
    title: "FIFA player stats",
    detail: "CSV · 199 rows",
    questions: [
      {
        question: "Who had the three highest player ratings?",
        answer:
          "The three highest **match ratings** in the CSV are shown below. These use `player_rating`, which is separate from the tournament rating.\n\n| Player | Team | Rating | Data row |\n|---|---|---:|---:|\n| Gavi Ramos | Spain | 8.3 | 3 |\n| Memphis Zerrouki | Netherlands | 8.2 | 85 |\n| Stephan Guglielmo | Italy | 7.9 | 185 |",
        page: 1,
      },
      {
        question: "Who recorded the fastest sprint?",
        answer:
          "**Ramiz Slimani** of Algeria recorded the highest top speed at **36.4 km/h** in match M00004. Idrissa Seck followed at 36.3 km/h, and Luis Lapadula reached 36.0 km/h.",
        page: 1,
      },
    ],
  },
  {
    file: "Advanced Technology Engineer Internship JD.pdf",
    title: "Accenture internship",
    detail: "PDF · 2 pages",
    questions: [
      {
        question: "Who is eligible and which AI skills are a plus?",
        answer:
          "Accenture lists **2028 graduates** as eligible for the Advanced Technology Engineer internship.\n\n- **Foundations** — exposure to supervised learning, neural networks or natural language processing through projects, certifications or coursework.\n- **A plus** — familiarity with TensorFlow, PyTorch, Scikit-learn or OpenCV.\n- **Practical interest** — applying AI to real business and technology problems.",
        page: 1,
      },
      {
        question: "Does Accenture charge a recruitment fee?",
        answer:
          "**No.** Accenture says hiring is based on merit and it has not authorized anyone to collect money in exchange for a job. The notice directs candidates to the [Business Ethics Line](https://businessethicsline.com/accenture) to report payment demands.",
        page: 2,
      },
    ],
  },
  {
    file: "the_lost_document_complete_project_documentation.pdf",
    title: "The Lost Document",
    detail: "PDF · 16 pages",
    questions: [
      {
        question: "How should The Lost Document structure a reply?",
        answer:
          "The handover recommends seven parts.\n\n1. **Recommended answer** with any necessary conditions.\n2. **Confidence** and why the evidence supports it.\n3. **Evidence assessment** covering sources, dates, findings and quality.\n4. **Conflicts** and how to interpret them.\n5. **Conditions to verify** before acting.\n6. **Next action** with an owner only if supported.\n7. **Client-ready draft** kept separate from internal analysis.",
        page: 5,
      },
      {
        question: "What problem does The Lost Document solve?",
        answer:
          "It helps employees find an existing company answer and judge **whether they can trust it**. The assistant compares evidence, flags outdated or conflicting information and identifies what still needs verification before communicating a decision.",
        page: 1,
      },
    ],
  },
  {
    file: "Shopping.png",
    title: "Online shopping UML",
    detail: "PNG · Use case diagram",
    questions: [
      {
        question: "How do new and registered customers differ in the diagram?",
        answer:
          "Both are specializations of **Web Customer**, so they share the ability to view items and make a purchase. The diagram gives each a distinct association.\n\n- **New Customer** connects to *Client Register*.\n- **Registered Customer** connects to *Checkout*.",
        page: 1,
      },
      {
        question: "Which use cases connect to authentication?",
        answer:
          "The diagram connects the **Authentication** service directly to **View Items** and **Checkout**. It shows the Identity Provider as a separate actor.",
        page: 1,
      },
    ],
  },
];
export const fileURL = (file: string) => "/demo/" + encodeURIComponent(file);
