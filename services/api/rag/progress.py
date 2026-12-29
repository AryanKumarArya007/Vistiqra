"""Process-local status messages. Never include extracted document text."""

send = None


def report(label):
    if send is not None:
        send({"progress": label})
