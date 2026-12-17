"""Split exported chat text for review while preserving the full original."""
import re

# Known Android and iOS exports. Date/time are kept as text, not interpreted.
HEADER = re.compile(
    r'^\s*[\u200e\u200f\u202a-\u202e]*'
    r'(?:\[\d{1,2}[./-]\d{1,2}[./-]\d{2,4},?\s+\d{1,2}:\d{2}(?::\d{2})?[^\]\n]{0,12}\]\s+'
    r'|\d{1,2}[./-]\d{1,2}[./-]\d{2,4},?\s+\d{1,2}:\d{2}(?::\d{2})?[^\n]{0,12}\s+-\s+).+'
)

def split_chat(body):
    chunks=[]
    current=[]
    for line in str(body or '').splitlines(keepends=True):
        if HEADER.match(line) and current:
            chunks.append(''.join(current))
            current=[]
        current.append(line)
    if current: chunks.append(''.join(current))
    return chunks
