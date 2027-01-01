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
      {
        question: "What went wrong in the voltage example?",
        answer:
          "The worker said **230 V**, but the photo showed **203 V**. Both fields were filled in, so a simple check for missing values would miss the discrepancy. Finding it after the visit could mean another trip to the site.",
        page: 2,
      },
      {
        question: "How will the team study why reports get returned?",
        answer:
          "The team plans to ask **5–8 workers** and **2–3 reviewers** to walk through a returned report. They’ll identify what the worker could have corrected while still on site.",
        page: 3,
      },
      {
        question: "How does Verisight handle background noise?",
        answer:
          "It asks the worker to repeat just the uncertain digits. In the Hinglish example, the worker repeats **two, three, zero**. That clarifies the spoken number, but the photo still needs to agree.",
        page: 5,
      },
      {
        question: "How can a reviewer trace a changed reading?",
        answer:
          "The evidence graph links the reading to the original audio, the display photo and the job form. A reviewer can replay **A1 and A2** and compare them with **photo P2** to see why the reading changed to 203 V.",
        page: 6,
      },
      {
        question: "What happens if a required photo is missing?",
        answer:
          "Verisight asks the worker to capture the missing photo or record why it is unavailable. For a blurry display, it asks for a retake of **just the display**, if safe.",
        page: 7,
      },
      {
        question: "Can Verisight certify that equipment is safe?",
        answer:
          "**No.** It attaches the worker’s question and supporting evidence for a qualified reviewer to assess.",
        page: 7,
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
      {
        question: "Which three teams have the highest average market value?",
        answer:
          "Italy leads on **average market value per player** across the 199 records. Values are rounded to the nearest euro.\n\n| Rank | Team | Average value |\n|---:|---|---:|\n| 1 | Italy | €31,373,048 |\n| 2 | Algeria | €28,964,883 |\n| 3 | Netherlands | €28,770,272 |",
        page: 1,
      },
      {
        question: "How many minutes did Italian midfielders play in total?",
        answer:
          "The **six Italian midfielders** played **240 minutes** in total, an average of **40 minutes per player**. This uses match minutes from the CSV, excluding cumulative tournament totals.",
        page: 1,
      },
      {
        question: "Who led the matches in goals and assists?",
        answer:
          "**Ramiz Mandrea** of Algeria scored the most goals (2). **Cody de Jong** of the Netherlands recorded the most assists (2). These are individual match figures.",
        page: 1,
      },
      {
        question: "Which players covered the most distance?",
        answer:
          "| Player | Team | Distance |\n|---|---|---:|\n| Adam Kara | Algeria | 12.5 km |\n| Sphephelo Mbatha | South Africa | 12.4 km |\n| Ferran Cubarsi | Spain | 12.0 km |",
        page: 1,
      },
      {
        question: "How many players prefer each foot?",
        answer:
          "Of the 199 players, **149 prefer their right foot** and **50 prefer their left**. That’s roughly three right-footed players for every left-footed player.",
        page: 1,
      },
      {
        question: "Who made the most saves?",
        answer:
          "**Gianluigi Chiesa** of Italy made **five saves**. Rodri Fati of Spain and Memphis van Dijk of the Netherlands tied for second with four each.",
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
      {
        question: "What might an intern build on a client project?",
        answer:
          "Interns help design and develop solutions for a client’s business needs. Examples include **prototypes, applications, bots, deep learning models and natural language processing tools**.",
        page: 1,
      },
      {
        question: "Which programming and cloud skills does the role mention?",
        answer:
          "- **Programming** — Java, C#, C++ and Python\n- **Frontend** — Angular or React\n- **Databases** — SQL\n- **Cloud platforms** — Microsoft, AWS and Google\n\nThe posting also mentions hands-on coding and exposure to test automation frameworks.",
        page: 1,
      },
      {
        question: "Which communication skills are important?",
        answer:
          "The posting highlights **verbal communication** and the ability to manage client interactions. It also calls for strong analytical and problem-solving skills.",
        page: 1,
      },
      {
        question: "How quickly should interns contribute to a project?",
        answer:
          "Interns should be able to learn an existing solution and **start contributing bug fixes quickly**. The posting gives no specific deadline.",
        page: 1,
      },
      {
        question: "What kind of development environment is described?",
        answer:
          "The role involves application development in a **hyper-agile environment**. Interns join a project team and tailor technology solutions to a client’s needs.",
        page: 1,
      },
      {
        question: "How large is Accenture’s innovation network?",
        answer:
          "The posting describes a global network of **more than 100 innovation hubs**. This figure comes from the internship description.",
        page: 1,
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
      {
        question: "How should the assistant decide whether a source applies?",
        answer:
          "Check **who issued the source**, whether it covers the specific customer, geography and product, and how current it is. Look for contradictions and gaps before giving a recommendation, and explain any conditions that still need verification.",
        page: 2,
      },
      {
        question: "Can every customer use the 30-day claim window?",
        answer:
          "**No.** The CFO approved a 30-day exception for **Zenith Retail only**. The general policy lists seven calendar days, and a later operations message suggests ten days for enterprise customers. Verify the customer’s identity and applicable agreement before promising a deadline.",
        page: 3,
      },
      {
        question: "What does the Knowledge Meter measure?",
        answer:
          "The handover says the meter’s **exact meaning is unconfirmed**. The team needs to inspect the component before interpreting its value.",
        page: 6,
      },
      {
        question: "Do past claims establish a 21-day window?",
        answer:
          "The tracker shows examples of claims processed up to about **21 days**. Those examples describe past practice and do not by themselves establish a customer’s entitlement.",
        page: 9,
      },
      {
        question: "Which interface features still need testing?",
        answer:
          "- Stale or conflicting knowledge alerts\n- Draft editing and copying\n- Sidebar, navigation and right panel\n- Loading and error states\n- Responsive layout",
        page: 6,
      },
      {
        question:
          "Which command should a teammate use to install dependencies?",
        answer:
          "Use `npm ci` when the repository includes a committed `package-lock.json`. Otherwise, use `npm install`. The handover advises keeping the lockfile during routine troubleshooting.",
        page: 7,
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
      {
        question: "Which payment services connect to Checkout?",
        answer:
          "**Credit Payment Service** and **PayPal** both connect directly to Checkout. The diagram leaves the choice of payment method and the sequence of steps unspecified.",
        page: 1,
      },
      {
        question: "What can a Web Customer do directly?",
        answer:
          "The **Web Customer** actor connects directly to two use cases, **View Items** and **Make Purchase**. The diagram shows registration and checkout separately under the two customer types.",
        page: 1,
      },
      {
        question: "What sits inside the Online Shopping boundary?",
        answer:
          "The subsystem contains **four use cases**.\n\n- View Items\n- Make Purchase\n- Checkout\n- Client Register",
        page: 1,
      },
      {
        question: "Which actors are drawn to the right of the subsystem?",
        answer:
          "The diagram shows **Authentication**, **Identity Provider**, **Credit Payment Service** and **PayPal** outside the shopping subsystem on the right.",
        page: 1,
      },
      {
        question: "What do the hollow triangle arrows mean?",
        answer:
          "They show **generalization**. New Customer and Registered Customer are more specific types of Web Customer. The triangles point toward the general actor.",
        page: 1,
      },
      {
        question: "Does the diagram specify the order of shopping steps?",
        answer:
          "**No.** The lines show which actors interact with each use case. They don’t prescribe a sequence such as browsing, purchasing and then checking out.",
        page: 1,
      },
    ],
  },
];
export const fileURL = (file: string) => "/demo/" + encodeURIComponent(file);
