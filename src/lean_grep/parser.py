"""Lean 4 file parser: extracts declarations from .lean source files."""

import os
import re

from .models import Declaration

# Matches a declaration header at column 0.
# Groups: (1) keyword
DECL_RE = re.compile(
    r'^'
    r'(?:@\[[^\]]*\]\s*)*'                          # zero or more @[...] attrs
    r'(?:(?:noncomputable|private|protected)\s+)*'  # zero or more modifiers
    r'(theorem|lemma|def|instance|class|structure|abbrev)'
    r'\s+',
    re.UNICODE,
)

# Finds the first signature terminator in collected text.
TERM_RE = re.compile(
    r':=\s*by\b'
    r'|:=\s*where\b'
    r'|:=\s*\{'
    r'|:=\s*sorry\b'
    r'|:=\s*fun\b'
    r'|:='
    r'|\bwhere\s*$',
    re.MULTILINE,
)

NS_START_RE = re.compile(r'^\s*namespace\s+(\S+)')
NS_END_RE   = re.compile(r'^\s*end\s+(\S+)?')


def _extract_name(rest: str) -> tuple[str, str]:
    """Return (name, text_after_name) from the text following 'keyword '."""
    m = re.match(r'(\S+)', rest, re.UNICODE)
    if not m:
        return '', rest
    token = m.group(1)
    if token and token[0] in ':({[':
        # Anonymous (e.g. `instance : Foo where`)
        return '', rest
    return token, rest[m.end():]


def _collect_signature(initial: str, lines: list[str], start: int) -> tuple[str, int]:
    """
    Accumulate signature text starting from *initial* (rest of the declaration
    line after the name), appending indented continuation lines.

    Returns (signature_string, next_line_index).
    """
    text = initial.rstrip('\n')
    idx  = start

    while True:
        m = TERM_RE.search(text)
        if m:
            return text[:m.start()].strip(), idx

        # Try to consume one more continuation line.
        if idx < len(lines):
            nxt = lines[idx]
            if nxt and nxt[0] in ' \t' and nxt.strip() and not DECL_RE.match(nxt):
                text += '\n' + nxt.rstrip('\n')
                idx += 1
                continue

        # No terminator and no more continuation — return what we have.
        return text.strip(), idx


def _extract_docstring(stripped: str, lines: list[str], i: int) -> tuple[str, int]:
    """
    Parse a docstring starting at line i (stripped already checked to start
    with '/--').  Returns (docstring_text, next_i).
    """
    content = stripped[3:]  # drop '/--'
    close = content.find('-/')
    if close != -1:
        return content[:close].strip(), i + 1

    # Multi-line docstring.
    parts = [content.rstrip()]
    i += 1
    while i < len(lines):
        dl = lines[i].strip()
        close = dl.find('-/')
        if close != -1:
            parts.append(dl[:close].strip())
            return '\n'.join(parts).strip(), i + 1
        parts.append(dl)
        i += 1
    return '\n'.join(parts).strip(), i


def parse_file(path: str) -> list[Declaration]:
    """Parse a single .lean file and return all top-level declarations found."""
    with open(path, encoding='utf-8') as fh:
        lines = fh.readlines()

    declarations: list[Declaration] = []
    namespace_stack: list[str] = []
    in_block_comment = False
    pending_docstring: str | None = None

    i = 0
    while i < len(lines):
        line    = lines[i]
        stripped = line.strip()

        # ── Block comment body ────────────────────────────────────────────
        if in_block_comment:
            if '-/' in line:
                in_block_comment = False
            i += 1
            continue

        # ── Docstring  /-- … -/ ──────────────────────────────────────────
        if stripped.startswith('/--'):
            pending_docstring, i = _extract_docstring(stripped, lines, i)
            continue

        # ── Block comment start  /- … (not docstring) ────────────────────
        if stripped.startswith('/-'):
            # Check whether it closes on the same line.
            rest_after_open = stripped[2:]
            if '-/' not in rest_after_open:
                in_block_comment = True
            i += 1
            continue

        # ── Namespace push ────────────────────────────────────────────────
        ns_m = NS_START_RE.match(line)
        if ns_m:
            namespace_stack.append(ns_m.group(1))
            pending_docstring = None
            i += 1
            continue

        # ── Namespace / section end ───────────────────────────────────────
        end_m = NS_END_RE.match(line)
        if end_m:
            end_name = end_m.group(1)
            if end_name and end_name in namespace_stack:
                # Pop down to and including end_name.
                while namespace_stack and namespace_stack[-1] != end_name:
                    namespace_stack.pop()
                if namespace_stack:
                    namespace_stack.pop()
            pending_docstring = None
            i += 1
            continue

        # ── Declaration ───────────────────────────────────────────────────
        decl_m = DECL_RE.match(line)
        if decl_m:
            keyword  = decl_m.group(1)
            rest     = line[decl_m.end():]
            name, sig_text = _extract_name(rest)

            signature, next_i = _collect_signature(sig_text, lines, i + 1)

            ns  = '.'.join(namespace_stack) if namespace_stack else None
            qname = (ns + '.' + name) if (ns and name) else (name or ns or '')

            declarations.append(Declaration(
                name           = name,
                qualified_name = qname,
                kind           = keyword,
                file           = path,
                line           = i + 1,
                signature      = signature,
                docstring      = pending_docstring,
                namespace      = ns,
            ))
            pending_docstring = None
            i = next_i
            continue

        # ── Everything else ───────────────────────────────────────────────
        # Reset pending docstring unless this line is a blank line, a
        # single-line comment, or an attribute-only line.
        if stripped and not stripped.startswith('--') and not stripped.startswith('@['):
            pending_docstring = None
        i += 1

    return declarations


def parse_directory(root: str) -> list[Declaration]:
    """Walk *root* recursively and parse every .lean file found."""
    result: list[Declaration] = []
    for dirpath, _, filenames in os.walk(root):
        for fn in sorted(filenames):
            if fn.endswith('.lean'):
                result.extend(parse_file(os.path.join(dirpath, fn)))
    return result
