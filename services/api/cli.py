import sys
from rag.pipeline import KnowledgeBase

if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    base = KnowledgeBase(sys.argv[1] if len(sys.argv) > 1 else "mydir")
    history = []
    while True:
        try:
            query = input("You: ").strip()
            if query.lower() in {"exit", "quit"}:
                break
            if not query:
                continue
            reply = base.ask(query, history)
            print(reply["text"])
            history.extend(
                [
                    {"role": "user", "text": query},
                    {"role": "assistant", "text": reply["raw"]},
                ]
            )
        except (KeyboardInterrupt, EOFError):
            break
