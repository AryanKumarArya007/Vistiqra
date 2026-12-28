from .cache import PAGE_CACHE_DIR
from .cache import hash_bytes
from .cache import load_json_cache
from .cache import save_json_cache
from .models import groq_vision_client
from .models import vision_model
from PIL import Image
from .ocr import lines
import base64
import os



def classify_image_type(image_path: str) -> tuple[str, str]:
    """
    Two-stage classification.

    Stage 1: Is this plain running text OR visual content?
    Stage 2: If visual, what sub-type is it?

    Returns tuple: (broad_type, sub_type)

    broad_type: "text_image" | "visual_content"
    sub_type  : "plain_text" | "photo" | "diagram" | "chart" |
                "table" | "invoice" | "mixed"
    """

    try:
        img = Image.open(image_path).convert("RGB")

        # -----------------------------------------------
        # STAGE 1: Broad classification
        # -----------------------------------------------

        stage1_prompt = """Look at this image carefully.

Classify it into ONE of these two categories:

text_image     — The image contains ONLY paragraphs of plain running text 
                 with no tables, no diagrams, no charts, no drawings, 
                 no logos, no photos. Pure text document pages only.

visual_content — The image contains ANY of: diagrams, flowcharts, 
                 charts, graphs, tables, invoices, photos, drawings,
                 UML diagrams, architecture diagrams, maps, forms,
                 or any combination of text WITH visual structure.
                 When in doubt, choose this.

Reply with ONLY one word: text_image OR visual_content"""

        with open(image_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")
        ext = image_path.split(".")[-1].lower()
        mime = "image/png" if ext == "png" else "image/jpeg"

        response1 = groq_vision_client.chat.completions.create(
            model=vision_model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{image_data}"},
                        },
                        {"type": "text", "text": stage1_prompt},
                    ],
                }
            ],
            max_tokens=10,
        )
        broad_type = response1.choices[0].message.content.strip().lower()

        if broad_type not in {"text_image", "visual_content"}:
            broad_type = "visual_content"  # default to visual when unsure

        print(f"  [Classify Stage 1] broad_type = {broad_type}")

        # If plain text, no need for stage 2
        if broad_type == "text_image":
            return ("text_image", "plain_text")

        # -----------------------------------------------
        # STAGE 2: Sub-classify the visual content
        # -----------------------------------------------

        stage2_prompt = """Look at this image and classify it into ONE of these sub-types:

photo        — Real-world photograph (people, places, objects, machines).
               No diagrams or data visualization.

diagram      — Any structural or process diagram including:
               flowcharts, UML diagrams (use case, class, sequence, 
               activity, state machine, component, deployment),
               ER diagrams, DFD, BPMN, swimlane, network topology,
               architecture diagrams, circuit diagrams, mind maps.

chart        — Data visualization: bar chart, line graph, pie chart,
               scatter plot, histogram, heatmap, Gantt chart,
               bubble chart, area chart, radar chart.

table        — Rows and columns of structured data. Includes 
               scanned tables, invoice line items, comparison tables,
               data grids, forms with fields.

invoice      — A commercial document showing items, quantities, 
               prices, totals, vendor/buyer details. May contain
               both tables and text blocks.

mixed        — Contains multiple types above together 
               (e.g. a page with both a diagram AND a table,
               or text with embedded charts).

Reply with ONLY one word from: photo, diagram, chart, table, invoice, mixed"""

        response2 = groq_vision_client.chat.completions.create(
            model=vision_model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{image_data}"},
                        },
                        {"type": "text", "text": stage2_prompt},
                    ],
                }
            ],
            max_tokens=10,
        )
        sub_type = response2.choices[0].message.content.strip().lower()

        valid_sub = {"photo", "diagram", "chart", "table", "invoice", "mixed"}

        if sub_type not in valid_sub:
            sub_type = "diagram"  # default to diagram when unsure

        print(f"  [Classify Stage 2] sub_type = {sub_type}")

        return (broad_type, sub_type)

    except Exception as e:
        print(f"  [Classify] Failed: {e}")
        return ("visual_content", "diagram")  # safe default


def analyze_image_with_vision_llm(image_path: str, sub_type: str = "diagram") -> str:
    """
    Send image to Gemini Vision and get a rich semantic description.
    Uses universal diagram prompt for all diagram types,
    and a separate caption prompt for photos.
    """

    try:
        img = Image.open(image_path).convert("RGB")

        # -----------------------------------------------
        # PHOTO → Caption prompt
        # -----------------------------------------------

        if sub_type == "photo":

            prompt = """Describe this photograph in detail for use in a document search system.

1. What is the MAIN SUBJECT of the photo?
2. Describe KEY OBJECTS or elements visible.
3. Describe the SETTING or environment.
4. Note any TEXT visible in the photo.
5. Describe any PEOPLE present (without naming them).
6. Write a concise SUMMARY caption of what this photo shows.

Be specific and factual. Avoid assumptions."""

        # -----------------------------------------------
        # CHART → Data analysis prompt
        # -----------------------------------------------

        elif sub_type == "chart":

            prompt = """Analyze this data visualization in detail.

1. Identify the CHART TYPE (bar, line, pie, scatter, histogram, Gantt, heatmap, etc.).
2. Read the TITLE if present.
3. Read all AXIS LABELS and UNITS (X-axis, Y-axis).
4. Identify all DATA SERIES, categories, or legend items.
5. Extract SPECIFIC DATA VALUES you can read from the chart.
6. Describe KEY TRENDS: peaks, drops, patterns, anomalies.
7. Identify the HIGHEST and LOWEST values and where they occur.
8. Write a SUMMARY of what this chart communicates.

Be thorough and precise with numbers."""

        # -----------------------------------------------
        # TABLE / INVOICE → Structure extraction prompt
        # -----------------------------------------------

        elif sub_type in {"table", "invoice"}:

            prompt = """Analyze this structured document in detail.

1. Identify the DOCUMENT TYPE (invoice, data table, comparison table, form, etc.).
2. Extract any HEADER INFORMATION:
   - Document title, number, date
   - Vendor/buyer names and addresses
   - Any reference numbers or codes
3. Identify all COLUMN HEADERS of any tables present.
4. Extract ALL ROWS of data, preserving column alignment:
   Format each row as: Column1: Value | Column2: Value | ...
5. Extract any TOTALS, SUBTOTALS, TAX, or SUMMARY rows.
6. Extract any FOOTER INFORMATION:
   - Payment terms, due dates
   - Bank details, signatures
   - Notes or conditions
7. Write a SUMMARY of what this document contains.

Preserve structure and numbers exactly as shown."""

        # -----------------------------------------------
        # DIAGRAM → Universal diagram prompt (all types)
        # -----------------------------------------------

        else:  # diagram, mixed, or any unknown visual

            prompt = """Analyze this diagram in complete detail.

STEP 1 — IDENTIFY THE DIAGRAM TYPE:
Identify what kind of diagram this is, including:
- Flowchart, UML Use Case, UML Class, UML Sequence, UML Activity,
  UML State Machine, UML Component, UML Deployment,
  ER Diagram, DFD, BPMN, Swimlane, Network Topology,
  Architecture Diagram, Circuit Diagram, Mind Map,
  or any other type you recognize.

STEP 2 — LIST ALL COMPONENTS:
List every node, shape, actor, entity, component, or element visible.
For each one note:
- Its label or name
- Its shape (rectangle, diamond, oval, cylinder, stick figure, etc.)
- What it represents in this diagram type

STEP 3 — LIST ALL CONNECTIONS:
Describe every arrow, line, or link between components:
- What it connects (FROM → TO)
- The label on the arrow if any
- The direction and meaning of the connection

STEP 4 — DESCRIBE THE COMPLETE LOGIC OR STRUCTURE:
Describe the full meaning of the diagram:
- For process diagrams: describe the complete flow from start to end,
  including all decision branches, loops, and alternate paths
- For structural diagrams: describe all relationships and hierarchies
- For interaction diagrams: describe the sequence of interactions
- For data diagrams: describe the data flow or entity relationships

STEP 5 — WRITE THE EQUIVALENT IN PLAIN ENGLISH:
Write a step-by-step plain English description of everything
this diagram communicates, as if explaining it to someone
who cannot see the image.

Be thorough, precise, and structured."""

        # -----------------------------------------------
        # Call Vision LLM
        # -----------------------------------------------

        print(f"  [Vision] Analyzing as sub_type={sub_type}...")

        with open(image_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")
        ext = image_path.split(".")[-1].lower()
        mime = "image/png" if ext == "png" else "image/jpeg"

        response = groq_vision_client.chat.completions.create(
            model=vision_model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{mime};base64,{image_data}"},
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            max_tokens=2048,
        )
        description = response.choices[0].message.content.strip()

        print(f"  [Vision] Generated {len(description)} chars")

        return f"[VISION ANALYSIS - {sub_type.upper()}]\n{description}"

    except Exception as e:
        print(f"  [Vision] Analysis failed: {e}")
        return None


def _smart_image_to_text_uncached(image_path: str) -> str:
    """
    Hybrid router using two-stage classification.

    text_image  → OCR (faster, more accurate for plain text)
    everything else → Vision LLM (photos, diagrams, charts,
                      tables, invoices, mixed content)
    OCR is fallback if Vision LLM fails on any visual content.
    """

    broad_type, sub_type = classify_image_type(image_path)

    print(f"  [Router] broad={broad_type} | sub={sub_type}")

    # -----------------------------------------------
    # PLAIN TEXT IMAGE → OCR only
    # -----------------------------------------------

    if broad_type == "text_image":

        print(f"  [Router] Routing to OCR (plain text)")

        ocr_lines = lines(image_path)

        extracted = "\n".join(ocr_lines)

        print(f"  [Router] OCR extracted {len(extracted)} chars")

        return extracted

    # -----------------------------------------------
    # ALL VISUAL CONTENT → Vision LLM
    # (photos, diagrams, charts, tables, invoices, mixed)
    # -----------------------------------------------

    print(f"  [Router] Routing to Vision LLM (sub_type={sub_type})")

    result = analyze_image_with_vision_llm(image_path, sub_type)

    if result:
        return result

    # -----------------------------------------------
    # VISION LLM FAILED → OCR as emergency fallback
    # (at least extract whatever text is present)
    # -----------------------------------------------

    print(f"  [Router] Vision LLM failed, OCR emergency fallback")

    ocr_lines = lines(image_path)

    return "\n".join(ocr_lines)


def smart_image_to_text(image_path: str) -> str:
    """
    Cache-wrapped entry point. Keyed by the image's own content hash,
    so this works identically for full PDF-page renders (per-page
    granularity) and embedded images in docx/xlsx/pptx (per-image).
    A given image is only ever OCR'd / sent to the Vision LLM once;
    every later run with the same image bytes loads the cached text.
    """

    with open(image_path, "rb") as f:
        image_bytes = f.read()

    image_hash = hash_bytes(image_bytes)
    cache_path = os.path.join(PAGE_CACHE_DIR, f"{image_hash}.json")

    cached = load_json_cache(cache_path)
    if cached is not None:
        print(f"  [cache] OCR/Vision hit for image {image_hash}")
        return cached["text"]

    text = _smart_image_to_text_uncached(image_path)

    save_json_cache(cache_path, {"text": text})

    return text
