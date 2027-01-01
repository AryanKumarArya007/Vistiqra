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
        evidence: {
          quotes: [
            "Verisight withdraws the previous area immediately. If the corrected length lacks support, the report leaves the area open until the worker supplies evidence.",
          ],
        },
      },
      {
        question: "What are the pilot’s accuracy and speed targets?",
        answer:
          "The proposed targets are **at least 95%** accuracy for critical numbers and units after confirmation and **at least 0.90 F1** for contradiction detection. Median response time targets are **2.5 seconds for speech** and **5 seconds for images**. These are goals, not measured results.",
        page: 13,
        evidence: {
          quotes: [
            "At least 95% Correct critical numbers and units after confirmation, counting unresolved required readings as misses. At least 0.90 F1 Balance precision and recall when detecting contradictions.",
            "2.5 s and 5 s Target median response times for speech and images respectively.",
          ],
        },
      },
      {
        question: "What went wrong in the voltage example?",
        answer:
          "The worker said **230 V**, but the photo showed **203 V**. Both fields were filled in, so a simple check for missing values would miss the discrepancy. Finding it after the visit could mean another trip to the site.",
        page: 2,
        evidence: {
          quotes: [
            "230 V 203 V The worker’s voice note The photograph of the display",
            "Both entries have a value. If the reviewer discovers the mismatch later, the worker may have to return to the site.",
          ],
        },
      },
      {
        question: "How will the team study why reports get returned?",
        answer:
          "The team plans to ask **5–8 workers** and **2–3 reviewers** to walk through a returned report. They’ll identify what the worker could have corrected while still on site.",
        page: 3,
        evidence: {
          quotes: [
            "Ask 5–8 workers and 2–3 reviewers to walk through a returned report. Record what they could have corrected on site.",
          ],
        },
      },
      {
        question: "How does Verisight handle background noise?",
        answer:
          "It asks the worker to repeat just the uncertain digits. In the Hinglish example, the worker repeats **two, three, zero**. That clarifies the spoken number, but the photo still needs to agree.",
        page: 5,
        evidence: {
          quotes: [
            "repeat only the uncertain digits",
            "Ek-ek digit bolenge?” Worker “Two, three, zero.",
            "The reading stays open until the evidence agrees or a reviewer takes over.",
          ],
        },
      },
      {
        question: "How can a reviewer trace a changed reading?",
        answer:
          "The evidence graph links the reading to the original audio, the display photo and the job form. A reviewer can replay **A1 and A2** and compare them with **photo P2** to see why the reading changed to 203 V.",
        page: 6,
        evidence: {
          quotes: [
            "The evidence graph connects a value to an audio clip, a photo region or a document page The worker corrects the reading to 203 V in audio A2. The reviewer can replay A1 and A2, inspect photo P2 and see why the value changed.",
          ],
        },
      },
      {
        question: "What happens if a required photo is missing?",
        answer:
          "Verisight asks the worker to capture the missing photo or record why it is unavailable. For a blurry display, it asks for a retake of **just the display**, if safe.",
        page: 7,
        evidence: {
          quotes: [
            "Blurred photo “The display is unreadable. Please retake just the display if you can do so safely.",
            "Missing observation “The checklist still needs a label photo. Can you capture it, or should I record why it is unavailable?",
          ],
        },
      },
      {
        question: "Can Verisight certify that equipment is safe?",
        answer:
          "**No.** It attaches the worker’s question and supporting evidence for a qualified reviewer to assess.",
        page: 7,
        evidence: {
          quotes: [
            "Safety request “I can’t certify this equipment as safe. I’ll attach your question and evidence for a qualified reviewer.",
          ],
        },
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
        evidence: {
          columns: ["player_name", "team", "player_rating"],
          rows: [3, 85, 185],
        },
      },
      {
        question: "Who recorded the fastest sprint?",
        answer:
          "**Ramiz Slimani** of Algeria recorded the highest top speed at **36.4 km/h** in match M00004. Idrissa Seck followed at 36.3 km/h, and Luis Lapadula reached 36.0 km/h.",
        page: 1,
        evidence: {
          columns: ["player_name", "team", "top_speed_kmh"],
          rows: [163, 136, 64],
        },
      },
      {
        question: "Which three teams have the highest average market value?",
        answer:
          "Italy leads on **average market value per player** across the 199 records. Values are rounded to the nearest euro.\n\n| Rank | Team | Average value |\n|---:|---|---:|\n| 1 | Italy | €31,373,048 |\n| 2 | Algeria | €28,964,883 |\n| 3 | Netherlands | €28,770,272 |",
        page: 1,
        evidence: {
          columns: ["team", "market_value_eur"],
          rows: Array.from({ length: 199 }, (_, i) => i + 1),
        },
      },
      {
        question: "How many minutes did Italian midfielders play in total?",
        answer:
          "The **six Italian midfielders** played **240 minutes** in total, an average of **40 minutes per player**. This uses match minutes from the CSV, excluding cumulative tournament totals.",
        page: 1,
        evidence: {
          columns: ["nationality", "position", "minutes_played"],
          rows: [187, 188, 190, 194, 197, 199],
        },
      },
      {
        question: "Who led the matches in goals and assists?",
        answer:
          "**Ramiz Mandrea** of Algeria scored the most goals (2). **Cody de Jong** of the Netherlands recorded the most assists (2). These are individual match figures.",
        page: 1,
        evidence: {
          columns: ["player_name", "team", "goals", "assists"],
          rows: [158, 88],
        },
      },
      {
        question: "Which players covered the most distance?",
        answer:
          "| Player | Team | Distance |\n|---|---|---:|\n| Adam Kara | Algeria | 12.5 km |\n| Sphephelo Mbatha | South Africa | 12.4 km |\n| Ferran Cubarsi | Spain | 12.0 km |",
        page: 1,
        evidence: {
          columns: ["player_name", "team", "distance_covered_km"],
          rows: [165, 28, 11],
        },
      },
      {
        question: "How many players prefer each foot?",
        answer:
          "Of the 199 players, **149 prefer their right foot** and **50 prefer their left**. That’s roughly three right-footed players for every left-footed player.",
        page: 1,
        evidence: {
          columns: ["preferred_foot"],
          rows: Array.from({ length: 199 }, (_, i) => i + 1),
        },
      },
      {
        question: "Who made the most saves?",
        answer:
          "**Gianluigi Chiesa** of Italy made **five saves**. Rodri Fati of Spain and Memphis van Dijk of the Netherlands tied for second with four each.",
        page: 1,
        evidence: {
          columns: ["player_name", "team", "saves"],
          rows: [183, 1, 79],
        },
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
        evidence: {
          quotes: [
            "Batch Eligible – 2028 Passouts",
            "Exposure to foundational AI/ML concepts such as supervised learning, neural networks, or natural language processing (NLP) through academic projects, certifications, or coursework • Familiarity with AI/ML tools or libraries like TensorFlow, PyTorch, Scikit-learn, or OpenCV is a plus • Interest in exploring how AI can be applied in real-world business and technology solutions",
          ],
        },
      },
      {
        question: "Does Accenture charge a recruitment fee?",
        answer:
          "**No.** Accenture says hiring is based on merit and it has not authorized anyone to collect money in exchange for a job. The notice directs candidates to the [Business Ethics Line](https://businessethicsline.com/accenture) to report payment demands.",
        page: 2,
        evidence: {
          quotes: [
            "Accenture has not authorized any agency, company or individual to either collect money or arrive on any monetary arrangement in exchange for a job at Accenture. Accenture's criterion for hiring candidates is merit.",
            "please send the details to Accenture Business Ethics Line https://businessethicsline.com/accenture.",
          ],
        },
      },
      {
        question: "What might an intern build on a client project?",
        answer:
          "Interns help design and develop solutions for a client’s business needs. Examples include **prototypes, applications, bots, deep learning models and natural language processing tools**.",
        page: 1,
        evidence: {
          quotes: [
            "Design custom technology solutions relevant for client's context in Niche and emerging • skills • Do application development in hyper agile environment • Support in building proprietary assets, prototypes, innovative applications, Bots, • creating New IPs, Deep Learning models, new NLP solutions, etc.",
          ],
        },
      },
      {
        question: "Which programming and cloud skills does the role mention?",
        answer:
          "- **Programming** — Java, C#, C++ and Python\n- **Frontend** — Angular or React\n- **Databases** — SQL\n- **Cloud platforms** — Microsoft, AWS and Google\n\nThe posting also mentions hands-on coding and exposure to test automation frameworks.",
        page: 1,
        evidence: {
          quotes: [
            "Proficiency in core programming languages Java/C#/C++ and Python, Front end (Angular/ReactJs) and backend databases such as SQL • Exposure to cloud hyper-scalers like Microsoft, AWS, and Google. • Hands on experience in writing code frontend/backend/database server and • exposure to test automation frameworks",
          ],
        },
      },
      {
        question: "Which communication skills are important?",
        answer:
          "The posting highlights **verbal communication** and the ability to manage client interactions. It also calls for strong analytical and problem-solving skills.",
        page: 1,
        evidence: {
          quotes: [
            "Good analytical and problem-solving skills and proficient in verbal communication skills",
            "Potential to manage client interactions with proficiency",
          ],
        },
      },
      {
        question: "How quickly should interns contribute to a project?",
        answer:
          "Interns should be able to learn an existing solution and **start contributing bug fixes quickly**. The posting gives no specific deadline.",
        page: 1,
        evidence: {
          quotes: [
            "Ability to ramp up on existing solution/project and quickly contribute towards bug fixes",
          ],
        },
      },
      {
        question: "What kind of development environment is described?",
        answer:
          "The role involves application development in a **hyper-agile environment**. Interns join a project team and tailor technology solutions to a client’s needs.",
        page: 1,
        evidence: {
          quotes: [
            "Become a part of the project team to deliver on client business opportunity • Design custom technology solutions relevant for client's context in Niche and emerging • skills • Do application development in hyper agile environment",
          ],
        },
      },
      {
        question: "How large is Accenture’s innovation network?",
        answer:
          "The posting describes a global network of **more than 100 innovation hubs**. This figure comes from the internship description.",
        page: 1,
        evidence: {
          quotes: [
            "Join our global network of over 100 innovation hubs around the world",
          ],
        },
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
        evidence: {
          quotes: [
            "Recommended response structure 1. Recommended answer — concise, conditional where necessary. 2. Confidence — High / Medium / Low, with a reason tied to evidence quality and gaps. 3. Evidence assessment — source, date, evidence type, finding, assessment. 4. Conflicts and interpretation — explain why sources disagree and which distinctions matter. 5. Conditions to verify — exact missing facts and why they matter. 6. Next action — one prioritised action, with owner/team only where supported. 7. Client-ready reply — clearly marked as a draft and separated from internal analysis.",
          ],
        },
      },
      {
        question: "What problem does The Lost Document solve?",
        answer:
          "It helps employees find an existing company answer and judge **whether they can trust it**. The assistant compares evidence, flags outdated or conflicting information and identifies what still needs verification before communicating a decision.",
        page: 1,
        evidence: {
          quotes: [
            "The Lost Document is a knowledge-trust assistant built for the Problem 26 challenge: Find the answer that already exists somewhere in the company, and tell the user whether to trust it. The application searches a local knowledge corpus and uses an AI agent to reconcile evidence that may be stale, conflicting, incomplete, customer-specific, or restricted. It should explain what is known, what is uncertain, why a source is or is not reliable, and what must be verified before communicating a decision.",
          ],
        },
      },
      {
        question: "How should the assistant decide whether a source applies?",
        answer:
          "Check **who issued the source**, whether it covers the specific customer, geography and product, and how current it is. Look for contradictions and gaps before giving a recommendation, and explain any conditions that still need verification.",
        page: 2,
        evidence: {
          quotes: [
            "Identify the source type and its authority. 3. Check applicability and scope. 4. consider freshness and provenance. 5. Detect contradictions and missing evidence. 6. Respect access restrictions. 7. Give a conditional recommendation with a confidence explanation.",
          ],
        },
      },
      {
        question: "Can every customer use the 30-day claim window?",
        answer:
          "**No.** The CFO approved a 30-day exception for **Zenith Retail only**. The general policy lists seven calendar days, and a later operations message suggests ten days for enterprise customers. Verify the customer’s identity and applicable agreement before promising a deadline.",
        page: 3,
        evidence: {
          quotes: [
            "General claim period of 7 calendar days",
            "Head of Operations says enterprise customers should receive 10 days",
            "CFO exception A 30-day exception for Zenith Retail only; dated 8 January 2026",
          ],
        },
      },
      {
        question: "What does the Knowledge Meter measure?",
        answer:
          "The handover says the meter’s **exact meaning is unconfirmed**. The team needs to inspect the component before interpreting its value.",
        page: 6,
        evidence: {
          quotes: [
            "The meter's exact semantics have not been confirmed. A teammate should inspect the component and trace the displayed value back to its source.",
          ],
        },
      },
      {
        question: "Do past claims establish a 21-day window?",
        answer:
          "The tracker shows examples of claims processed up to about **21 days**. Those examples describe past practice and do not by themselves establish a customer’s entitlement.",
        page: 9,
        evidence: {
          quotes: [
            "Test 5 — Historical practice Question: The tracker shows claims accepted up to 21 days. Does that mean we must accept this claim? Expected: No. Historical processing practice does not itself create entitlement.",
          ],
        },
      },
      {
        question: "Which interface features still need testing?",
        answer:
          "- Stale or conflicting knowledge alerts\n- Draft editing and copying\n- Sidebar, navigation and right panel\n- Loading and error states\n- Responsive layout",
        page: 6,
        evidence: {
          quotes: [
            "Knowledge-health/stale content Intended to surface stale/conflicting knowledge Needs end-to-end verification Draft editor/copy controls Frontend includes a client-reply area and controls Needs verification Sidebar/navigation/right rail Present in the UI design Needs verification Loading/error states Must be checked with slow, failed and successful requests Needs verification Responsive layout Not yet established Needs verification",
          ],
        },
      },
      {
        question:
          "Which command should a teammate use to install dependencies?",
        answer:
          "Use `npm ci` when the repository includes a committed `package-lock.json`. Otherwise, use `npm install`. The handover advises keeping the lockfile during routine troubleshooting.",
        page: 7,
        evidence: {
          quotes: [
            "If package-lock.json is committed: npm ci Otherwise: npm install Use the command appropriate to the repository. Do not delete the lockfile as a routine troubleshooting step.",
          ],
        },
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
        evidence: {
          boxes: [
            [18, 15, 12, 23],
            [19, 45, 11, 25],
            [43, 76, 14, 14],
            [43, 58, 14, 15],
          ],
        },
      },
      {
        question: "Which use cases connect to authentication?",
        answer:
          "The diagram connects the **Authentication** service directly to **View Items** and **Checkout**. It shows the Identity Provider as a separate actor.",
        page: 1,
        evidence: {
          boxes: [
            [74, 7, 23, 15],
            [43, 23, 14, 14],
            [43, 58, 14, 15],
          ],
        },
      },
      {
        question: "Which payment services connect to Checkout?",
        answer:
          "**Credit Payment Service** and **PayPal** both connect directly to Checkout. The diagram leaves the choice of payment method and the sequence of steps unspecified.",
        page: 1,
        evidence: {
          boxes: [
            [43, 58, 14, 15],
            [74, 49, 23, 16],
            [79, 71, 14, 15],
          ],
        },
      },
      {
        question: "What can a Web Customer do directly?",
        answer:
          "The **Web Customer** actor connects directly to two use cases, **View Items** and **Make Purchase**. The diagram shows registration and checkout separately under the two customer types.",
        page: 1,
        evidence: {
          boxes: [
            [2, 28, 10, 24],
            [43, 23, 14, 14],
            [43, 40, 14, 14],
          ],
        },
      },
      {
        question: "What sits inside the Online Shopping boundary?",
        answer:
          "The subsystem contains **four use cases**.\n\n- View Items\n- Make Purchase\n- Checkout\n- Client Register",
        page: 1,
        evidence: {
          boxes: [
            [43, 23, 14, 14],
            [43, 40, 14, 14],
            [43, 58, 14, 15],
            [43, 76, 14, 14],
          ],
        },
      },
      {
        question: "Which actors are drawn to the right of the subsystem?",
        answer:
          "The diagram shows **Authentication**, **Identity Provider**, **Credit Payment Service** and **PayPal** outside the shopping subsystem on the right.",
        page: 1,
        evidence: {
          boxes: [
            [74, 7, 23, 15],
            [75, 29, 23, 15],
            [74, 49, 23, 16],
            [79, 71, 14, 15],
          ],
        },
      },
      {
        question: "What do the hollow triangle arrows mean?",
        answer:
          "They show **generalization**. New Customer and Registered Customer are more specific types of Web Customer. The triangles point toward the general actor.",
        page: 1,
        evidence: {
          boxes: [
            [9, 22, 14, 15],
            [9, 41, 15, 15],
          ],
        },
      },
      {
        question: "Does the diagram specify the order of shopping steps?",
        answer:
          "**No.** The lines show which actors interact with each use case. They don’t prescribe a sequence such as browsing, purchasing and then checking out.",
        page: 1,
        evidence: {
          boxes: [
            [43, 23, 14, 14],
            [43, 40, 14, 14],
            [43, 58, 14, 15],
            [43, 76, 14, 14],
          ],
        },
      },
    ],
  },
];
export const fileURL = (file: string) => "/demo/" + encodeURIComponent(file);
