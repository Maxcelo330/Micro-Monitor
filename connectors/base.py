from pathlib import Path
import json

class JsonInboxAdapter:
    """Provider-neutral bridge: authorized source adapters may emit validated JSON here."""
    def __init__(self, inbox: Path): self.inbox = inbox
    def submit(self, records):
        self.inbox.mkdir(parents=True, exist_ok=True)
        tmp = self.inbox / 'incoming.tmp'
        tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')
        tmp.replace(self.inbox / 'incoming.json')
