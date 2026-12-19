#!/usr/bin/env python3
"""Insert one event into an existing newest-first worklog."""
import os
import re
import stat
import sys
import tempfile
from pathlib import Path


def fail():
    print('Cannot safely insert event; use a targeted edit.', file=sys.stderr)
    raise SystemExit(1)


def headings(text):
    found, offset, fence = [], 0, None
    comment = False
    for line in text.splitlines(keepends=True):
        bare = line.rstrip('\n')
        if fence:
            if re.match(r'^ {0,3}' + re.escape(fence[0]) + '{' + str(fence[1]) + r',}\s*$', bare):
                fence = None
        else:
            if '<!--' in bare or '-->' in bare or comment:
                if re.match(r'^ {0,3}#{1,2}(?:[ \t]|$)', bare):
                    fail()
                if '<!--' in bare:
                    if comment or bare.count('<!--') != 1:
                        fail()
                    comment = True
                if '-->' in bare:
                    if not comment or bare.count('-->') != 1:
                        fail()
                    comment = False
            else:
                m = re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$', bare)
                if m:
                    if m.group(1)[0] == '`' and '`' in m.group(2):
                        fail()
                    fence = (m.group(1)[0], len(m.group(1)))
                elif re.match(r'^ {0,3}#{1,2}(?:[ \t]|$)', bare):
                    # Accept only canonical headings, in both input and history.
                    if not re.fullmatch(r'#{1,2} [^\s].*[^\s]|#{1,2} [^\s]', bare) or re.search(r'[ \t]#+$', bare):
                        fail()
                    found.append((offset, bare))
        offset += len(line)
    if fence or comment:
        fail()
    return found


def main():
    if len(sys.argv) != 2:
        fail()
    path = Path(sys.argv[1]) / 'worklog.md'
    try:
        if path.is_symlink():
            fail()
        st = path.stat()
        if not stat.S_ISREG(st.st_mode):
            fail()
        original = path.read_bytes()
        raw = original.decode('utf-8')
        incoming = sys.stdin.buffer.read().decode('utf-8')
    except (OSError, UnicodeError):
        fail()
    if '\x00' in raw or '\x00' in incoming:
        fail()
    newline = '\r\n' if '\r\n' in raw else '\n'
    if '\r' in raw.replace('\r\n', '') or (newline == '\r\n' and '\n' in raw.replace('\r\n', '')):
        fail()
    text = raw.replace('\r\n', '\n')
    event = incoming.replace('\r\n', '\n').strip('\n')
    if '\r' in event:
        fail()
    eheads = headings(event)
    if len(eheads) != 1 or eheads[0][0] != 0 or not re.fullmatch(r'##\s+\S.*', eheads[0][1]) or not event.partition('\n')[2].strip():
        fail()
    if not re.match(r'^# \S[^\n]*(?:\n|$)', text):
        fail()
    allheads = headings(text)
    if not allheads or any(not h.startswith('## ') for _, h in allheads[1:]):
        fail()
    entries = allheads[1:]
    title = eheads[0][1]
    matches = [i for i, (_, h) in enumerate(entries) if h == title]
    if len(matches) > 1:
        fail()
    if matches:
        i = matches[0]
        end = entries[i + 1][0] if i + 1 < len(entries) else len(text)
        if text[entries[i][0]:end].strip('\n') == event:
            return
        fail()
    pos = entries[0][0] if entries else len(text)
    prefix = text[:pos]
    if not entries:
        prefix += '' if prefix.endswith('\n\n') else ('\n' if prefix.endswith('\n') else '\n\n')
    output = (prefix + event + '\n\n' + text[pos:]).replace('\n', newline).encode('utf-8')
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(prefix='.worklog-', dir=path.parent)
        with os.fdopen(fd, 'wb') as f:
            os.chmod(tmp, stat.S_IMODE(st.st_mode))
            f.write(output)
        current = path.lstat()
        if not stat.S_ISREG(current.st_mode) or (current.st_dev, current.st_ino, current.st_mode) != (st.st_dev, st.st_ino, st.st_mode) or path.read_bytes() != original:
            fail()
        os.replace(tmp, path)
        tmp = None
    except OSError:
        fail()
    finally:
        if tmp:
            os.unlink(tmp)


if __name__ == '__main__':
    main()
