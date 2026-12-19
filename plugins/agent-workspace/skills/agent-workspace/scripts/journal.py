#!/usr/bin/env python3
"""Private, opt-in session journal. Hook failures never interrupt the host."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time

ID = re.compile(r'^[A-Za-z0-9_-]{1,128}$')
EVENTS = {'UserPromptSubmit', 'PostToolUse', 'SubagentStart', 'SubagentStop', 'Stop', 'PreCompact', 'SessionStart'}


def config():
    home = Path.home()
    c = json.loads((home / '.config/agent-workspace/journal.json').read_text(encoding='utf-8'))
    if c.get('enabled') is not True:
        raise ValueError('disabled')
    for key in ('root', 'records', 'owners'):
        p = Path(c[key])
        if not p.is_absolute() or p.resolve() != p:
            raise ValueError('invalid path')
        c[key] = p
    if not c['records'].is_relative_to(c['root']) or not isinstance(c.get('node'), str) or not c['node']:
        raise ValueError('invalid config')
    c['retention_days'] = max(1, min(int(c.get('retention_days', 30)), 365))
    c['max_events'] = max(1, min(int(c.get('max_events', 10000)), 100000))
    return c


def inside(path, root):
    return Path(path).resolve().is_relative_to(root)


def database(c):
    base = Path.home() / '.local/state/agent-workspace'
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    if base.resolve() != base:
        raise ValueError('invalid state directory')
    os.chmod(base, 0o700)
    name = hashlib.sha256(str(c['root']).encode()).hexdigest()[:24] + '.sqlite3'
    path = base / name
    if path.is_symlink():
        raise ValueError('invalid state')
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    os.close(fd)
    os.chmod(path, 0o600)
    db = sqlite3.connect(path, timeout=5)
    db.execute('CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, session TEXT, kind TEXT, stamp INTEGER, prompt TEXT, source TEXT, host TEXT, ref TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS metadata (id TEXT PRIMARY KEY, category TEXT, outcome TEXT, agent TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS checkpoints (session TEXT, key TEXT, event_id TEXT, PRIMARY KEY(session, key))')
    db.execute('CREATE TABLE IF NOT EXISTS proofs (id TEXT PRIMARY KEY)')
    db.execute('CREATE TABLE IF NOT EXISTS fingerprints (id TEXT PRIMARY KEY, fingerprint TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS bindings (session TEXT PRIMARY KEY, task_hash TEXT)')
    return db


def valid(s):
    return isinstance(s, str) and ID.fullmatch(s) is not None


def session(arg):
    codex = os.environ.get('CODEX_THREAD_ID')
    claude = os.environ.get('CLAUDE_CODE_SESSION_ID') or os.environ.get('AW_JOURNAL_SESSION_ID')
    if not arg and codex and claude:
        raise ValueError('ambiguous session')
    s = arg or codex or claude
    if not valid(s):
        raise ValueError('session required')
    return s


def hook(host, override):
    c = config()
    data = json.load(sys.stdin)
    s = override or data.get('session_id')
    kind = data.get('hook_event_name')
    if not valid(s) or kind not in EVENTS or not inside(data['cwd'], c['root']):
        return
    # Child contexts are not permitted to store prompt text or mutate task records.
    child = bool(data.get('agent_id') or data.get('agent_type') or data.get('parent_session_id'))
    ref = data.get('prompt_id') if host == 'claude' else data.get('turn_id')
    if not valid(ref):
        ref = ''
    identity = [host, s, kind, ref, data.get('tool_use_id', ''), data.get('agent_id', ''), data.get('tool_name', ''), hashlib.sha256(data.get('prompt', '').encode('utf-8')).hexdigest() if isinstance(data.get('prompt', ''), str) else '']
    identity.extend([data.get('source'), data.get('trigger')])
    fingerprint = hashlib.sha256(json.dumps(identity, ensure_ascii=True).encode()).hexdigest()
    ident = fingerprint[:24]
    prompt = None
    if kind == 'UserPromptSubmit' and not child and isinstance(data.get('prompt'), str):
        prompt = hashlib.sha256(data['prompt'].encode('utf-8')).hexdigest()
    source = None
    p = data.get('transcript_path')
    allowed = Path.home() / ('.claude/projects' if host == 'claude' else '.codex/sessions')
    if kind == 'UserPromptSubmit' and not child and isinstance(p, str) and inside(p, allowed) :
        source = str(Path(p).resolve())
    db = database(c)
    with db:
        db.execute('BEGIN IMMEDIATE')
        cutoff = int(time.time()) - c['retention_days'] * 86400
        db.execute('DELETE FROM events WHERE stamp < ?', (cutoff,))
        db.execute('DELETE FROM bindings WHERE session NOT IN (SELECT DISTINCT session FROM events)')
        if not ref and kind in ('SessionStart', 'Stop', 'PreCompact'):
            last = db.execute('SELECT e.id, f.fingerprint FROM events e LEFT JOIN fingerprints f ON e.id=f.id WHERE e.session=? AND e.host=? ORDER BY e.rowid DESC LIMIT 1', (s, host)).fetchone()
            if last and last[1] == fingerprint:
                ident = last[0]
            else:
                ident = hashlib.sha256((fingerprint + (last[0] if last else '')).encode()).hexdigest()[:24]
        db.execute('INSERT OR IGNORE INTO events VALUES (?,?,?,?,?,?,?,?)', (ident, s, kind, int(time.time()), prompt, source, host, ref))
        db.execute('INSERT OR IGNORE INTO fingerprints VALUES (?,?)', (ident, fingerprint))
        if not child and kind in ('SessionStart', 'Stop', 'UserPromptSubmit', 'PostToolUse'):
            db.execute('INSERT OR IGNORE INTO proofs VALUES (?)', (ident,))
        name = data.get('tool_name', '')
        categories = {'Bash': 'shell', 'shell': 'shell', 'exec_command': 'shell', 'Read': 'read', 'read_file': 'read', 'Write': 'write', 'Edit': 'write', 'apply_patch': 'write', 'Grep': 'search', 'Glob': 'search', 'web_search': 'web'}
        category = categories.get(name, 'other') if kind == 'PostToolUse' else None
        error = data.get('is_error')
        outcome = ('failure' if error else 'success') if isinstance(error, bool) else None
        agent = data.get('agent_id')
        agent = hashlib.sha256(agent.encode('utf-8')).hexdigest()[:16] if valid(agent) else None
        db.execute('INSERT OR IGNORE INTO metadata VALUES (?,?,?,?)', (ident, category, outcome, agent))
        db.execute('DELETE FROM events WHERE rowid IN (SELECT rowid FROM events ORDER BY stamp DESC, rowid DESC LIMIT -1 OFFSET ?)', (c['max_events'],))
        db.execute('DELETE FROM metadata WHERE id NOT IN (SELECT id FROM events)')
        db.execute('DELETE FROM fingerprints WHERE id NOT IN (SELECT id FROM events)')
        db.execute('DELETE FROM proofs WHERE id NOT IN (SELECT id FROM events)')
        db.execute('DELETE FROM bindings WHERE session NOT IN (SELECT DISTINCT session FROM events)')
        db.execute('DELETE FROM checkpoints WHERE event_id IS NULL OR event_id NOT IN (SELECT id FROM events)')
    db.close()
    if host == 'claude' and kind == 'SessionStart' and os.environ.get('CLAUDE_ENV_FILE'):
        with open(os.environ['CLAUDE_ENV_FILE'], 'a', encoding='utf-8') as f:
            f.write('export AW_JOURNAL_SESSION_ID=' + s + '\n')


def content_text(content, typ):
    if isinstance(content, str) and typ == 'claude':
        return content
    if isinstance(content, list) and all(isinstance(x, dict) and x.get('type') == ('text' if typ == 'claude' else 'input_text') and isinstance(x.get('text'), str) for x in content):
        return '\n'.join(x['text'] for x in content)
    return None


def retrieve(source, host, ref, digest, session_id):
    if not source or not ref or not digest:
        raise ValueError('prompt unavailable')
    p = Path(source)
    allowed = Path.home() / ('.claude/projects' if host == 'claude' else '.codex/sessions')
    if not inside(p, allowed) or not p.is_file():
        raise ValueError('invalid transcript')
    matches, active = [], False
    with p.open(encoding='utf-8') as f:
        for line in f:
            try:
                row = json.loads(line)
            except (ValueError, UnicodeError):
                continue
            if host == 'claude':
                origin = row.get('origin')
                origin_ok = origin is None or (isinstance(origin, dict) and origin.get('kind') == 'human')
                message = row.get('message')
                role_ok = isinstance(message, dict) and (message.get('role') == 'user' or (message.get('role') is None and isinstance(origin, dict) and origin.get('kind') == 'human'))
                session_ok = (row.get('sessionId') == session_id and row.get('rowSource') == 'local') if origin is None else (row.get('sessionId') is None or row.get('sessionId') == session_id)
                if row.get('type') == 'user' and row.get('promptId') == ref and origin_ok and role_ok and session_ok and not row.get('isMeta') and not row.get('isSidechain'):
                    value = content_text(row.get('message', {}).get('content'), host)
                    if value is not None:
                        matches.append(value)
            else:
                payload = row.get('payload', {})
                if row.get('type') == 'event_msg' and payload.get('type') == 'task_started':
                    active = payload.get('turn_id') == ref
                elif active and row.get('type') == 'response_item' and payload.get('type') == 'message' and payload.get('role') == 'user':
                    value = content_text(payload.get('content'), host)
                    if value is not None:
                        matches.append(value)
    matches = [value for value in matches if hashlib.sha256(value.encode('utf-8')).hexdigest() == digest]
    if len(matches) != 1:
        raise ValueError('prompt missing or ambiguous')
    return matches[0]


def selected_quote(rows, prompt_id, line_spec, session_id):
    selected = [row for row in rows if row[0] == prompt_id and row[1] == 'UserPromptSubmit']
    if len(selected) != 1 or not line_spec or not re.fullmatch(r'[1-9][0-9]*(?:-[1-9][0-9]*)?', line_spec):
        raise ValueError('invalid quote')
    row = selected[0]
    text = retrieve(row[3], row[4], row[5], row[2], session_id)
    span = [int(x) for x in line_spec.split('-')]
    start, end = span[0], span[-1]
    lines = text.splitlines()
    if end < start or end > len(lines) or end - start > 30:
        raise ValueError('invalid lines')
    return lines[start-1:end]


def task_hash(c, value):
    task = Path(value).absolute()
    if task.is_symlink() or task.resolve() != task or task.parent != c['records'] or not task.is_dir():
        raise ValueError('invalid task')
    owner = c['owners'] / task.name
    if owner.is_symlink() or not owner.is_file() or owner.read_text(encoding='utf-8').split()[0] != c['node']:
        raise ValueError('owner mismatch')
    return hashlib.sha256(str(task).encode('utf-8')).hexdigest()


def instant(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError('invalid timestamp')
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError('timezone required')
    return parsed.astimezone(timezone.utc)


def search(db, c, a, cutoff):
    if not 1 <= a.limit <= 100:
        raise ValueError('invalid limit')
    after, before = instant(a.after), instant(a.before)
    if after and before and after >= before:
        raise ValueError('invalid range')
    keyword = None
    if a.keyword:
        keyword = sys.stdin.read(4097)
        if len(keyword) > 4096 or not keyword:
            raise ValueError('invalid keyword')
        keyword = keyword.rstrip('\r\n').casefold()
        if not keyword:
            raise ValueError('invalid keyword')
    if a.task:
        sessions = [r[0] for r in db.execute('SELECT session FROM bindings WHERE task_hash=?', (task_hash(c, a.task),))]
    else:
        sessions = [session(a.session)]
    incomplete = not sessions
    groups = {}
    for s in sessions:
        hosts = db.execute('SELECT DISTINCT host FROM events WHERE session=? AND stamp>=?', (s, cutoff)).fetchall()
        if len(hosts) != 1 or hosts[0][0] not in ('claude', 'codex'):
            incomplete = True
            continue
        rows = db.execute("SELECT e.id,e.source,e.host,e.ref,e.prompt FROM events e JOIN proofs p ON p.id=e.id WHERE e.session=? AND e.kind='UserPromptSubmit' AND e.stamp>=?", (s, cutoff)).fetchall()
        count = db.execute("SELECT COUNT(*) FROM events WHERE session=? AND kind='UserPromptSubmit' AND stamp>=?", (s, cutoff)).fetchone()[0]
        if count != len(rows):
            incomplete = True
        if not rows:
            incomplete = True
        for ident, source, host, ref, digest in rows:
            if not source or not valid(ref) or not digest:
                incomplete = True
                continue
            groups.setdefault((source, host, s), []).append((ident, ref, digest))
    results = []
    truncated = False
    for (source, host, s), indexed in groups.items():
        allowed = Path.home() / ('.claude/projects' if host == 'claude' else '.codex/sessions')
        path = Path(source)
        if not inside(path, allowed) or not path.is_file():
            incomplete = True
            continue
        refs = {}
        for ident, ref, digest in indexed:
            refs.setdefault(ref, []).append((ident, digest))
        found = {ident: [] for entries in refs.values() for ident, _ in entries}
        assistants = {ident: [] for entries in refs.values() for ident, _ in entries}
        assistant_truncated = set()
        assistant_count = 0
        def candidate(ident, role, value, stamp):
            nonlocal incomplete
            try:
                when = instant(stamp)
                if when is None:
                    raise ValueError('missing timestamp')
            except (TypeError, ValueError):
                incomplete = True
                return None
            folded = value.casefold()
            if (after and when < after) or (before and when >= before) or (keyword is not None and keyword not in folded):
                return None
            item = {'timestamp': when.isoformat(), 'role': role, 'id': ident, 'session': s, 'host': host}
            if a.excerpt:
                folded_pos = folded.find(keyword) if keyword else 0
                pos, offset = 0, 0
                for char in value:
                    if offset + len(char.casefold()) > folded_pos:
                        break
                    offset += len(char.casefold())
                    pos += 1
                start = max(0, pos - 80)
                item['excerpt'] = value[start:start + 240]
                item['clipped'] = start > 0 or start + 240 < len(value)
            return item
        active = None
        verified_user = None
        invalid_session = False
        verified_session = False
        try:
            with path.open(encoding='utf-8') as f:
                for line in f:
                    try:
                        row = json.loads(line)
                        if not isinstance(row, dict):
                            incomplete = True
                            active = None
                            verified_user = None
                            continue
                    except (ValueError, UnicodeError):
                        incomplete = True
                        active = None
                        verified_user = None
                        continue
                    if host == 'claude':
                        ref = row.get('promptId')
                        if (a.role in ('assistant', 'all') and row.get('type') == 'assistant'
                                and row.get('sessionId') in (None, s) and not ref
                                and not row.get('isMeta') and not row.get('isSidechain')):
                            incomplete = True
                        if ref not in refs or row.get('isMeta') or row.get('isSidechain'):
                            continue
                        message = row.get('message')
                        if not isinstance(message, dict):
                            incomplete = True
                            continue
                        origin = row.get('origin')
                        session_ok = (row.get('sessionId') == s and row.get('rowSource') == 'local') if origin is None else (isinstance(origin, dict) and origin.get('kind') == 'human' and row.get('sessionId') in (None, s))
                        role_ok = message.get('role') == 'user' or (message.get('role') is None and isinstance(origin, dict) and origin.get('kind') == 'human')
                        if row.get('type') == 'user' and session_ok and role_ok:
                            value = content_text(message.get('content'), host)
                            if value is not None:
                                digest = hashlib.sha256(value.encode('utf-8')).hexdigest()
                                for ident, expected in refs[ref]:
                                    if digest == expected:
                                        found[ident].append(candidate(ident, 'user', value, row.get('timestamp')))
                                        if len(found[ident]) > 1:
                                            found[ident] = found[ident][:2]
                            else:
                                incomplete = True
                        elif row.get('type') == 'assistant' and row.get('sessionId') == s and message.get('role') == 'assistant':
                            content = message.get('content')
                            if isinstance(content, list):
                                texts = [x.get('text') for x in content if isinstance(x, dict) and x.get('type') == 'text' and isinstance(x.get('text'), str)]
                                if a.role in ('assistant', 'all') and any(not isinstance(x, dict) or (x.get('type') == 'text' and not isinstance(x.get('text'), str)) for x in content):
                                    incomplete = True
                                if texts and len(refs[ref]) == 1:
                                    ident = refs[ref][0][0]
                                    item = candidate(ident, 'assistant', '\n'.join(texts), row.get('timestamp'))
                                    if item is not None:
                                        if assistant_count >= 4096:
                                            incomplete = True
                                            truncated = True
                                        else:
                                            assistants[ident].append(item)
                                            assistant_count += 1
                                            if len(assistants[ident]) > a.limit:
                                                assistant_truncated.add(ident)
                                                assistants[ident] = sorted(assistants[ident], key=lambda x: x['timestamp'], reverse=True)[:a.limit]
                                                assistant_count -= 1
                                elif texts:
                                    incomplete = True
                            elif a.role in ('assistant', 'all'):
                                incomplete = True
                    else:
                        payload = row.get('payload')
                        if row.get('type') == 'session_meta':
                            active = None
                            verified_user = None
                            if not isinstance(payload, dict) or (payload.get('id') is not None and payload.get('id') != s):
                                invalid_session = True
                            elif payload.get('id') == s:
                                verified_session = True
                            continue
                        if not isinstance(payload, dict):
                            active = None
                            verified_user = None
                            incomplete = True
                            continue
                        if row.get('type') == 'event_msg' and payload.get('type') == 'task_started':
                            active = payload.get('turn_id') if payload.get('turn_id') in refs else None
                            verified_user = None
                        elif row.get('type') == 'event_msg' and payload.get('type') in ('task_complete', 'turn_aborted'):
                            active = None
                            verified_user = None
                        elif (not active and row.get('type') == 'response_item' and payload.get('type') == 'message'
                              and payload.get('role') == 'assistant' and payload.get('phase') != 'analysis'
                              and a.role in ('assistant', 'all')):
                            incomplete = True
                        elif active and row.get('type') == 'response_item' and payload.get('type') == 'message':
                            if payload.get('role') == 'user':
                                value = content_text(payload.get('content'), host)
                                verified_user = None
                                if value is not None:
                                    digest = hashlib.sha256(value.encode('utf-8')).hexdigest()
                                    matches = [ident for ident, expected in refs[active] if digest == expected]
                                    if len(matches) == 1:
                                        verified_user = matches[0]
                                        found[verified_user].append(candidate(verified_user, 'user', value, row.get('timestamp')))
                                        found[verified_user] = found[verified_user][:2]
                                    elif len(matches) > 1:
                                        incomplete = True
                                else:
                                    incomplete = True
                            elif payload.get('role') == 'assistant' and payload.get('phase') in ('commentary', 'final_answer') and verified_user:
                                content = payload.get('content')
                                if isinstance(content, list) and all(isinstance(x, dict) and x.get('type') == 'output_text' and isinstance(x.get('text'), str) for x in content):
                                    item = candidate(verified_user, 'assistant', '\n'.join(x['text'] for x in content), row.get('timestamp'))
                                    if item is not None:
                                        if assistant_count >= 4096:
                                            incomplete = True
                                            truncated = True
                                        else:
                                            assistants[verified_user].append(item)
                                            assistant_count += 1
                                            if len(assistants[verified_user]) > a.limit:
                                                assistant_truncated.add(verified_user)
                                                assistants[verified_user] = sorted(assistants[verified_user], key=lambda x: x['timestamp'], reverse=True)[:a.limit]
                                                assistant_count -= 1
                                elif a.role in ('assistant', 'all'):
                                    incomplete = True
                            elif (payload.get('role') == 'assistant' and a.role in ('assistant', 'all')
                                  and payload.get('phase') not in ('analysis', 'commentary', 'final_answer')):
                                incomplete = True
                            elif (payload.get('role') == 'assistant' and a.role in ('assistant', 'all')
                                  and payload.get('phase') in ('commentary', 'final_answer') and not verified_user):
                                incomplete = True
            if invalid_session or (host == 'codex' and not verified_session):
                incomplete = True
                continue
            for ref, entries in refs.items():
                for ident, digest in entries:
                    if len(found[ident]) != 1:
                        incomplete = True
                        continue
                    candidates = []
                    if a.role in ('user', 'all') and found[ident][0] is not None:
                        candidates.append(found[ident][0])
                    if a.role in ('assistant', 'all'):
                        candidates.extend(assistants[ident])
                        if ident in assistant_truncated:
                            truncated = True
                    for item in candidates:
                        results.append(item)
                        results.sort(key=lambda x: x['timestamp'], reverse=True)
                        if len(results) > a.limit:
                            truncated = True
                        del results[a.limit:]
        except (OSError, UnicodeError):
            incomplete = True
    results.sort(key=lambda x: x['timestamp'], reverse=True)
    print(json.dumps({'results': results, 'incomplete': incomplete, 'truncated': truncated}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    h = sub.add_parser('hook'); h.add_argument('host', choices=['claude', 'codex']); h.add_argument('--session')
    r = sub.add_parser('recent'); r.add_argument('--session'); r.add_argument('--since'); r.add_argument('--limit', type=int, default=8); r.add_argument('--prompts', action='store_true')
    q = sub.add_parser('quote'); q.add_argument('prompt_id'); q.add_argument('--lines', required=True); q.add_argument('--session')
    k = sub.add_parser('checkpoint'); k.add_argument('task_dir'); k.add_argument('--title', required=True); k.add_argument('--quote'); k.add_argument('--lines'); k.add_argument('--session')
    b = sub.add_parser('bind'); b.add_argument('task_dir'); b.add_argument('--session')
    f = sub.add_parser('search')
    selector = f.add_mutually_exclusive_group()
    selector.add_argument('--task'); selector.add_argument('--session')
    f.add_argument('--after'); f.add_argument('--before'); f.add_argument('--keyword', action='store_true')
    f.add_argument('--limit', type=int, default=8); f.add_argument('--role', choices=['user', 'assistant', 'all'], default='all')
    f.add_argument('--excerpt', action='store_true')
    a = parser.parse_args()
    if a.command == 'hook':
        try:
            hook(a.host, a.session)
        except Exception:
            pass
        return
    c = config()
    if not inside(os.getcwd(), c['root']):
        raise ValueError('outside workspace')
    db = database(c)
    cutoff = int(time.time()) - c['retention_days'] * 86400
    if a.command == 'search':
        search(db, c, a, cutoff)
        return
    s = session(a.session)
    hosts = db.execute('SELECT DISTINCT host FROM events WHERE session=? AND stamp>=? LIMIT 2', (s, cutoff)).fetchall()
    if len(hosts) > 1:
        raise ValueError('ambiguous session')
    if a.command == 'recent':
        if not 1 <= a.limit <= 100:
            raise ValueError('invalid limit')
        since = a.since
        if not since and not a.prompts:
            marker = db.execute('SELECT event_id FROM checkpoints WHERE session = ? ORDER BY rowid DESC LIMIT 1', (s,)).fetchone()
            since = marker[0] if marker else None
        after = 0
        if since:
            marker = db.execute('SELECT rowid FROM events WHERE id = ? AND session = ? AND stamp >= ?', (since, s, int(time.time()) - c['retention_days'] * 86400)).fetchone()
            if not marker:
                raise ValueError('invalid or expired event ID')
            after = marker[0]
        prompt_filter = " AND e.kind='UserPromptSubmit' AND e.prompt IS NOT NULL AND e.source IS NOT NULL" if a.prompts else ''
        entries = db.execute('SELECT e.id, e.kind, m.category, m.outcome, m.agent FROM events e LEFT JOIN metadata m ON e.id=m.id WHERE e.session=? AND e.rowid>? AND e.stamp>=?' + prompt_filter + ' ORDER BY e.rowid DESC LIMIT ?', (s, after, cutoff, a.limit)).fetchall()[::-1]
        events, counts = [], {}
        for ident, kind, category, outcome, agent in entries:
            event = {'id': ident, 'kind': kind}
            for key, value in (('category', category), ('outcome', outcome), ('agent', agent)):
                if value:
                    event[key] = value
            events.append(event)
            counts[kind] = counts.get(kind, 0) + 1
        print(json.dumps({'counts': counts, 'prompts': [e['id'] for e in events if e['kind'] == 'UserPromptSubmit'], 'events': events}))
        return
    if a.command == 'quote':
        rows = db.execute('SELECT id, kind, prompt, source, host, ref FROM events WHERE id=? AND session=? AND stamp>=?', (a.prompt_id, s, cutoff)).fetchall()
        print('\n'.join(selected_quote(rows, a.prompt_id, a.lines, s)))
        return
    task = Path(a.task_dir).absolute()
    if task.is_symlink() or task.resolve() != task or task.parent != c['records'] or not task.is_dir():
        raise ValueError('invalid task')
    owner = c['owners'] / task.name
    if owner.is_symlink() or not owner.is_file() or owner.read_text(encoding='utf-8').split()[0] != c['node']:
        raise ValueError('owner mismatch')
    if a.command == 'bind':
        db.execute('BEGIN IMMEDIATE')
        hosts = db.execute('SELECT DISTINCT host FROM events WHERE session=? AND stamp>=? LIMIT 2', (s, cutoff)).fetchall()
        proof = db.execute('SELECT 1 FROM events e JOIN proofs p ON e.id=p.id WHERE e.session=? AND e.stamp>=? LIMIT 1', (s, cutoff)).fetchone()
        if len(hosts) != 1 or not proof:
            raise ValueError('session lacks main event')
        task_hash = hashlib.sha256(str(task).encode('utf-8')).hexdigest()
        binding = db.execute('SELECT task_hash FROM bindings WHERE session=?', (s,)).fetchone()
        if binding and binding[0] != task_hash:
            raise ValueError('session already bound')
        db.execute('INSERT OR IGNORE INTO bindings VALUES (?,?)', (s, task_hash))
        db.commit()
        return
    if not a.title.strip() or '\n' in a.title or '\r' in a.title:
        raise ValueError('invalid title')
    body = sys.stdin.read(16385)
    if len(body) > 16384 or not body.strip():
        raise ValueError('invalid body')
    if a.quote:
        if c.get('allow_log_quotes') is not True:
            raise ValueError('worklog quotes disabled')
        rows = db.execute('SELECT id, kind, prompt, source, host, ref FROM events WHERE id=? AND session=? AND stamp>=?', (a.quote, s, cutoff)).fetchall()
        body += '\n\nSubmitted prompt excerpt:\n' + '\n'.join('> ' + line for line in selected_quote(rows, a.quote, a.lines, s))
    elif a.lines:
        raise ValueError('quote required')
    event = '## ' + a.title.strip() + '\n\n' + body.strip() + '\n'
    worklog = task / 'worklog.md'
    if worklog.is_symlink() or not worklog.is_file() or worklog.resolve().parent != task:
        raise ValueError('invalid worklog')
    db.execute('BEGIN IMMEDIATE')
    cutoff = int(time.time()) - c['retention_days'] * 86400
    db.execute('DELETE FROM bindings WHERE session NOT IN (SELECT DISTINCT session FROM events WHERE stamp>=?)', (cutoff,))
    hosts = db.execute('SELECT DISTINCT host FROM events WHERE session=? AND stamp>=? LIMIT 2', (s, cutoff)).fetchall()
    proof = db.execute('SELECT 1 FROM events e JOIN proofs p ON e.id=p.id WHERE e.session=? AND e.stamp>=? LIMIT 1', (s, cutoff)).fetchone()
    if len(hosts) != 1 or not proof:
        raise ValueError('session lacks main event')
    task_hash = hashlib.sha256(str(task).encode('utf-8')).hexdigest()
    binding = db.execute('SELECT task_hash FROM bindings WHERE session=?', (s,)).fetchone()
    if binding and binding[0] != task_hash:
        raise ValueError('session already bound')
    db.execute('INSERT OR IGNORE INTO bindings VALUES (?,?)', (s, task_hash))
    marker = db.execute('SELECT id FROM events WHERE session=? AND stamp>=? ORDER BY rowid DESC LIMIT 1', (s, cutoff)).fetchone()
    if not marker:
        raise ValueError('unknown or expired session')
    checkpoint_key = hashlib.sha256((str(task) + '\0' + a.title.strip()).encode('utf-8')).hexdigest()
    helper = Path(__file__).with_name('insert_worklog.py')
    result = subprocess.run([sys.executable, '-I', str(helper), str(task)], input=event, text=True, encoding='utf-8', stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode:
        raise ValueError('checkpoint failed')
    db.execute('INSERT OR IGNORE INTO checkpoints VALUES (?,?,?)', (s, checkpoint_key, marker[0]))
    db.execute('DELETE FROM checkpoints WHERE rowid IN (SELECT rowid FROM checkpoints ORDER BY rowid DESC LIMIT -1 OFFSET ?)', (c['max_events'],))
    db.commit()


if __name__ == '__main__':
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    try:
        main()
    except Exception:
        print('Journal: operation failed', file=sys.stderr)
        sys.exit(1)
