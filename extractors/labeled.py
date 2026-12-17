"""Suggest only explicitly labelled values; all results require human review."""
import re
from datetime import datetime

LABELS = {
    'equipment': r'equipo',
    'point': r'punto(?:\s+de\s+muestreo)?',
    'result': r'resultado(?:\s+(?:reportado|informado))?',
    'person': r'responsable(?:\s+(?:del\s+muestreo|de\s+muestreo|del\s+saneamiento))?',
    'action': r'acci[oó]n(?:\s+informada)?',
    'activity': r'actividad(?:\s+reportada)?',
    'sampled_at': r'fecha\s+(?:y\s+hora\s+)?(?:de\s+)?muestreo',
    'result_date': r'fecha\s+(?:del\s+)?resultado',
}
PATTERNS = {key: re.compile(r'^\s*' + label + r'\s*:\s*(.+?)\s*$', re.IGNORECASE) for key, label in LABELS.items()}

def clean_date(value, with_time):
    pattern = r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}' if with_time else r'\d{4}-\d{2}-\d{2}'
    if not re.fullmatch(pattern, value): return None
    try:
        date = datetime.strptime(value.replace('T',' '), '%Y-%m-%d %H:%M' if with_time else '%Y-%m-%d')
        return date.strftime('%Y-%m-%dT%H:%M' if with_time else '%Y-%m-%d')
    except ValueError: return None

def suggest(parts):
    """parts contains (origin, text); never persist, decide, or invent a field."""
    found = {field: [] for field in PATTERNS}
    for origin, text in parts:
        for line in str(text or '').splitlines():
            for field, pattern in PATTERNS.items():
                match = pattern.fullmatch(line)
                if not match: continue
                value = match.group(1).strip()
                if not value or len(value) > 1000: continue
                if field in ('sampled_at', 'result_date'):
                    parsed = clean_date(value, field == 'sampled_at')
                    if not parsed: continue
                    value = parsed
                found[field].append({'value':value, 'origin':origin, 'excerpt':line.strip()[:1200]})
    suggestions = {}
    for field, candidates in found.items():
        unique = {x['value'].casefold() for x in candidates}
        if len(unique) == 1:
            suggestions[field] = {'value':candidates[0]['value'], 'evidence':candidates[:10], 'ambiguous':False}
        elif len(unique) > 1:
            suggestions[field] = {'value':'', 'evidence':candidates[:10], 'ambiguous':True}
    return suggestions
