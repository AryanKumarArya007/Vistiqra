import re


def extract_metadata(text):

    metadata = {}

    # -----------------------
    # Currency
    # -----------------------

    currency_pattern = r"(₹|\$|€|Rs\.?|INR)"

    metadata["contains_currency"] = bool(re.search(currency_pattern, text))

    # -----------------------
    # Date
    # -----------------------

    date_pattern = r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"

    metadata["contains_date"] = bool(re.search(date_pattern, text))

    # -----------------------
    # Percentage
    # -----------------------

    metadata["contains_percentage"] = bool(re.search(r"\d+\s*%", text))

    # -----------------------
    # Quantity
    # -----------------------

    metadata["contains_quantity"] = bool(
        re.search(r"\bqty\b|\bquantity\b", text.lower())
    )

    # -----------------------
    # Table Detection
    # -----------------------

    metadata["contains_table"] = text.count("|") > 3 or text.count("\t") > 3

    # Vision LLM content tagging
    metadata["is_vision_content"] = "[VISION ANALYSIS" in text

    # Extract sub_type from vision analysis header
    # e.g. "[VISION ANALYSIS - DIAGRAM]" → "diagram"
    sub_type_match = re.search(r"\[VISION ANALYSIS - ([A-Z_]+)\]", text)

    metadata["diagram_type"] = (
        sub_type_match.group(1).lower() if sub_type_match else "none"
    )

    # ---------------------------------------------------
    # FIX 2: Detect which PATH/section this chunk belongs to
    # Looks for PATH A / PATH B / PATH C style labels
    # Also handles Step 1 / Step 2 / Algorithm sections
    # ---------------------------------------------------
    diagram_path = "none"

    path_patterns = [
        (r"PATH\s+A\b", "PATH_A"),
        (r"PATH\s+B\b", "PATH_B"),
        (r"PATH\s+C\b", "PATH_C"),
        (r"PATH\s+D\b", "PATH_D"),
        (r"\bSTEP\s+1\b", "STEP_1"),
        (r"\bSTEP\s+2\b", "STEP_2"),
        (r"\bSTEP\s+3\b", "STEP_3"),
        (r"\bSTEP\s+4\b", "STEP_4"),
        (r"LOGIN|CREDENTIAL", "LOGIN_FLOW"),
        (r"CHEQUE|CHQUE", "CHEQUE_FLOW"),
        (r"TRANSACTION|WITHDRAW|PAYMENT", "TRANSACTION_FLOW"),
        (r"E.BANKING|EBANKING|SMART.CARD", "EBANKING_FLOW"),
        (r"BALANCE", "BALANCE_FLOW"),
        (r"START|INITIAL|BEGIN", "START_FLOW"),
        (r"END|FINAL|TERMINAT", "END_FLOW"),
    ]

    matched_paths = []

    for pattern, label in path_patterns:

        if re.search(pattern, text, re.IGNORECASE):
            matched_paths.append(label)

    if matched_paths:
        diagram_path = "|".join(matched_paths[:3])  # store up to 3 matches

    metadata["diagram_path"] = diagram_path

    # -----------------------
    # Section Detection
    # -----------------------

    lines = text.split("\n")

    metadata["section"] = lines[0][:100] if lines else "Unknown"

    # -----------------------
    # Tags
    # -----------------------

    tags = []

    keywords = [
        "camera",
        "vision",
        "inspection",
        "cost",
        "schedule",
        "server",
        "database",
        "software",
        "hardware",
        "bom",
    ]

    lower_text = text.lower()

    for word in keywords:

        if word in lower_text:
            tags.append(word)

    metadata["tags"] = tags if len(tags) > 0 else ["none"]

    # -----------------------
    # Entities
    # -----------------------

    entities = []

    entity_pattern = r"\b[A-Z][a-zA-Z0-9\-]{2,}\b"

    matches = re.findall(entity_pattern, text)

    entities.extend(list(set(matches[:15])))

    if entities:
        metadata["entities"] = entities

    return metadata





def metadata_search(query, chunks):

    query_lower = query.lower()

    number_query = re.findall(r"-?\d+(?:\.\d+)?", query)

    metadata_docs = []

    for chunk in chunks:

        score = 0

        metadata = chunk.metadata

        # --------------------
        # NUMERIC MATCH
        # --------------------

        if number_query:

            query_num = float(number_query[0])

            row_min = metadata.get("row_numeric_min")

            row_max = metadata.get("row_numeric_max")

            if row_min is not None and row_max is not None:

                if row_min <= query_num <= row_max:

                    score += 25

        # --------------------
        # COLUMN NUMERIC MATCH
        # --------------------

        for key, value in metadata.items():

            if key.startswith("col_"):

                if value:

                    if value.lower() in query_lower:

                        score += 8

        # --------------------
        # GREATER THAN
        # --------------------

        if ">" in query or "greater than" in query_lower:

            if number_query:

                query_num = float(number_query[0])

                row_max = metadata.get("row_numeric_max")

                if row_max is not None and row_max > query_num:
                    score += 15

        # --------------------
        # LESS THAN
        # --------------------

        if "<" in query or "less than" in query_lower:

            if number_query:

                query_num = float(number_query[0])

                row_min = metadata.get("row_numeric_min")

                if row_min is not None and row_min < query_num:
                    score += 15

        # --------------------
        # BETWEEN
        # --------------------

        if "between" in query_lower and len(number_query) >= 2:

            low = float(number_query[0])
            high = float(number_query[1])

            row_min = metadata.get("row_numeric_min")

            row_max = metadata.get("row_numeric_max")

            if row_min is not None and row_max is not None:

                if row_max >= low and row_min <= high:

                    score += 20

        # --------------------
        # Tags
        # --------------------

        for tag in metadata.get("tags", []):

            if tag.lower() in query_lower:
                score += 5

        # --------------------
        # Entities
        # --------------------

        for entity in metadata.get("entities", []):

            if entity.lower() in query_lower:
                score += 3

        # --------------------
        # DIAGRAM PATH MATCH
        # --------------------

        diagram_path = metadata.get("diagram_path", "none")

        if diagram_path != "none" and metadata.get("is_vision_content"):

            # Summary chunk always gets a base boost
            if metadata.get("is_summary_chunk"):
                score += 20

            # Keyword → path matching
            path_keywords = {
                "cheque": ["CHEQUE_FLOW", "PATH_B", "TRANSACTION_FLOW"],
                "check": ["CHEQUE_FLOW", "PATH_B"],
                "payment": ["CHEQUE_FLOW", "TRANSACTION_FLOW", "PATH_B"],
                "withdraw": ["TRANSACTION_FLOW", "PATH_A"],
                "transaction": ["TRANSACTION_FLOW", "PATH_A"],
                "balance": ["BALANCE_FLOW", "PATH_A"],
                "login": ["LOGIN_FLOW", "STEP_2"],
                "credential": ["LOGIN_FLOW", "STEP_2"],
                "ebanking": ["EBANKING_FLOW", "PATH_C"],
                "smart card": ["EBANKING_FLOW", "PATH_C"],
                "transfer": ["TRANSACTION_FLOW", "PATH_A"],
            }

            for keyword, relevant_paths in path_keywords.items():

                if keyword in query_lower:

                    for rpath in relevant_paths:

                        if rpath in diagram_path:
                            score += 15
                            break

        # --------------------
        # Intent Keywords
        # --------------------

        if "cost" in query_lower or "price" in query_lower:

            if metadata.get("contains_currency"):
                score += 5

        if "percentage" in query_lower:

            if metadata.get("contains_percentage"):
                score += 5

        if "date" in query_lower:

            if metadata.get("contains_date"):
                score += 5

        if "table" in query_lower:

            if metadata.get("contains_table"):
                score += 5

        if score > 0:

            if metadata.get("type") == "table_row":

                print(
                    "NUMERIC MATCH:",
                    metadata.get("table_title"),
                    metadata.get("row_number"),
                    score,
                )

        if score > 0:

            metadata_docs.append((chunk, score))

    metadata_docs = sorted(metadata_docs, key=lambda x: x[1], reverse=True)

    return [doc for doc, score in metadata_docs[:10]]
