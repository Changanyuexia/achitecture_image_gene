"""Syntax-only DOT repair (2026-12-05): quote unquoted node identifiers that contain spaces or other non-ID
characters (the entity-first prompt often makes the model use names as bare IDs). Applied only when the original
does not parse; never changes labels' text, edges or attributes. Disclosed as post-hoc (designed after seeing 46
EOS-complete but unparsable entity-first drafts)."""
import re

ID = re.compile(r'^(?:[A-Za-z_\x80-￿][\w\x80-￿]*|-?(?:\.\d+|\d+(?:\.\d*)?)|"(?:[^"\\]|\\.)*"|<.*>)$', re.S)
KEYWORDS = {'graph', 'digraph', 'subgraph', 'node', 'edge', 'strict'}


def q(tok):
    t = tok.strip()
    if not t or ID.match(t) or t.lower() in KEYWORDS or t.startswith('subgraph') or t in '{}':
        return tok
    return ' "' + t.replace('"', '\\"') + '" '


def repair_line(line):
    s = line.rstrip()
    body, semi = (s[:-1], ';') if s.endswith(';') else (s, '')
    attr = ''
    m = re.search(r'\[[^\[\]]*\]\s*$', body)
    if m and '"' not in body[:m.start()]:
        body, attr = body[:m.start()], m.group(0)
    if '"' in body or '=' in body or body.strip().startswith(('//', '#', '}', '{')) or body.strip().endswith('{'):
        return line
    if '->' in body or '--' in body:
        op = '->' if '->' in body else '--'
        parts = body.split(op)
        indent = body[:len(body) - len(body.lstrip())]
        return indent + op.join(q(p).strip() if q(p) != p else p.strip() for p in parts).replace(op, f' {op} ') + (' ' + attr if attr else '') + semi
    if attr and body.strip():
        indent = body[:len(body) - len(body.lstrip())]
        return indent + q(body).strip() + ' ' + attr + semi
    return line


def repair(dot):
    return '\n'.join(repair_line(x) for x in dot.split('\n'))
