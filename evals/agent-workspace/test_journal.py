"""Synthetic smoke tests; all home and workspace state is temporary."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "agent-workspace"
SCRIPT = PLUGIN / "skills" / "agent-workspace" / "scripts" / "journal.py"
HOST = "codex" if (PLUGIN / ".codex-plugin").exists() else "claude"

class JournalSmoke(unittest.TestCase):
    def test_manifest(self):
        data = json.loads((PLUGIN / "hooks" / "hooks.json").read_text())
        for event in ("UserPromptSubmit", "PostToolUse", "SubagentStart", "SubagentStop", "Stop", "PreCompact", "SessionStart"):
            command = data["hooks"][event][0]["hooks"][0]["command"]
            self.assertIn("journal.py", command)
            self.assertTrue(command.endswith("hook " + HOST))

    def test_unconfigured_and_invalid_are_silent(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ.copy()
            env.update(HOME=tmp, USERPROFILE=tmp)
            for payload in ("not json", json.dumps({"hook_event_name": "UserPromptSubmit", "cwd": tmp, "session_id": "synthetic-session", "prompt": "untrusted text"})):
                result = subprocess.run(["python3", "-I", str(SCRIPT), "hook", HOST], input=payload, text=True, capture_output=True, env=env)
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertEqual(result.stderr, "")
                self.assertFalse((Path(tmp) / ".local" / "state" / "agent-workspace").exists())

class JournalIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.root = self.home / 'workspace'; self.root.mkdir()
        self.records = self.root / 'records'; self.records.mkdir()
        self.owners = self.home / 'owners'; self.owners.mkdir()
        self.task = self.records / 'task'; self.task.mkdir()
        self.log = self.task / 'worklog.md'
        self.old = '# Worklog\n\n## Previous\n\nOld history.\n'
        self.log.write_text(self.old)
        (self.owners / 'task').write_text('owner\n')
        self.env = os.environ.copy(); self.env.update(HOME=str(self.home), USERPROFILE=str(self.home))
        for key in ('CODEX_THREAD_ID', 'CLAUDE_CODE_SESSION_ID', 'AW_JOURNAL_SESSION_ID'):
            self.env.pop(key, None)
        config = self.home / '.config/agent-workspace/journal.json'; config.parent.mkdir(parents=True)
        config.write_text(json.dumps(dict(enabled=True, root=str(self.root), records=str(self.records), owners=str(self.owners), node='owner', retention_days=30, max_events=5, allow_log_quotes=True)))
        self.transcript = self.home / ('.claude/projects' if HOST == 'claude' else '.codex/sessions') / 'fixture.jsonl'
        self.transcript.parent.mkdir(parents=True)
        self.prompt = 'First line\nSecond line'
        if HOST == 'claude':
            self.rows = [dict(type='user', promptId='ref1', origin=dict(kind='human'), message=dict(content=self.prompt))]
        else:
            self.rows = [dict(type='event_msg', payload=dict(type='task_started', turn_id='ref1')), dict(type='response_item', payload=dict(type='message', role='user', content=[dict(type='input_text', text=self.prompt)]))]
        self.write_rows(self.rows)

    def write_rows(self, rows):
        self.transcript.write_text(''.join(json.dumps(row) + '\n' for row in rows))

    def run_journal(self, args, body=''):
        return subprocess.run(['python3', '-I', str(SCRIPT)] + args, input=body, text=True, capture_output=True, cwd=self.root, env=self.env)

    def event(self, kind='UserPromptSubmit', session='session1', **extra):
        data = dict(hook_event_name=kind, cwd=str(self.root), session_id=session, prompt_id='ref1', turn_id='ref1', prompt=self.prompt, transcript_path=str(self.transcript))
        data.update(extra)
        return self.run_journal(['hook', HOST], json.dumps(data))

    def recent(self, session='session1'):
        result = self.run_journal(['recent', '--session', session]); self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def checkpoint(self, prompt_id, title='Decision', session='session1'):
        return self.run_journal(['checkpoint', str(self.task), '--title', title, '--session', session, '--quote', prompt_id, '--lines', '2'], 'Recorded decision.')

    def test_replay_recovery_and_lazy_selected_quote(self):
        for kind in ('UserPromptSubmit', 'UserPromptSubmit', 'PreCompact', 'SessionStart'):
            r = self.event(kind); self.assertEqual((r.returncode, r.stdout, r.stderr), (0, '', ''))
        recent = self.recent(); self.assertEqual(recent['counts']['UserPromptSubmit'], 1)
        self.assertEqual(len(recent['prompts']), 1)
        self.assertEqual(self.recent('other')['prompts'], [])
        state = self.home / '.local/state/agent-workspace'
        for path in state.rglob('*'):
            if path.is_file(): self.assertNotIn(self.prompt.encode(), path.read_bytes())
        prompt_id = recent['prompts'][0]
        result = self.checkpoint(prompt_id); self.assertEqual(result.returncode, 0, result.stderr)
        text = self.log.read_text(); self.assertIn('> Second line', text); self.assertNotIn('> First line', text); self.assertIn(self.old.split('## Previous')[1], text)
        result = self.checkpoint(prompt_id); self.assertEqual(result.returncode, 0, result.stderr); self.assertEqual(self.log.read_text(), text)
        if os.name != 'nt':
            self.assertEqual(state.stat().st_mode & 0o077, 0)
            for path in state.glob('*.sqlite3'): self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_local_quote_and_default_no_log_quote(self):
        config = self.home / '.config/agent-workspace/journal.json'
        data = json.loads(config.read_text()); data.pop('allow_log_quotes'); config.write_text(json.dumps(data))
        self.event(); prompt_id = self.recent()['prompts'][0]
        result = self.run_journal(['quote', prompt_id, '--lines', '2', '--session', 'session1'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Second line', result.stdout); self.assertNotIn('First line', result.stdout)
        self.assertEqual(self.log.read_text(), self.old)
        self.assertNotEqual(self.checkpoint(prompt_id).returncode, 0)
        self.assertEqual(self.log.read_text(), self.old)

    @unittest.skipUnless(HOST == 'claude', 'Claude transcript shape')
    def test_claude_native_sdk_origin_and_session(self):
        row = dict(type='user', promptId='ref1', promptSource='sdk', rowSource='local', turnOrigin='sdk', isSidechain=False, sessionId='session1', message=dict(role='user', content=self.prompt))
        self.write_rows([row]); self.event(); prompt_id = self.recent()['prompts'][0]
        args = ['quote', prompt_id, '--lines', '2', '--session', 'session1']
        result = self.run_journal(args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, 'Second line\n')
        row['sessionId'] = 'other'; self.write_rows([row])
        self.assertNotEqual(self.run_journal(args).returncode, 0)
        self.assertEqual(self.log.read_text(), self.old)

    def test_missing_or_ambiguous_source_fails_closed(self):
        self.event(); prompt_id = self.recent()['prompts'][0]
        self.transcript.unlink()
        self.assertNotEqual(self.checkpoint(prompt_id).returncode, 0); self.assertEqual(self.log.read_text(), self.old)
        self.write_rows(self.rows + ([self.rows[-1]] if HOST == 'codex' else self.rows))
        self.assertNotEqual(self.checkpoint(prompt_id).returncode, 0); self.assertEqual(self.log.read_text(), self.old)

    def test_owner_and_path_restrictions(self):
        self.event(); prompt_id = self.recent()['prompts'][0]
        (self.owners / 'task').write_text('another-owner\n')
        self.assertNotEqual(self.checkpoint(prompt_id).returncode, 0); self.assertEqual(self.log.read_text(), self.old)
        outside = self.home / 'outside'; outside.mkdir(); (outside / 'worklog.md').write_text(self.old)
        result = self.run_journal(['checkpoint', str(outside), '--title', 'No', '--session', 'session1'], 'body')
        self.assertNotEqual(result.returncode, 0); self.assertEqual((outside / 'worklog.md').read_text(), self.old)

    def test_incremental_cursor_and_checkpoint(self):
        self.event('PostToolUse', tool_use_id='one')
        first = self.recent()['events'][0]['id']
        self.event('PostToolUse', tool_use_id='two')
        result = self.run_journal(['recent', '--session', 'session1', '--since', first])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(json.loads(result.stdout)['events']), 1)
        self.assertNotEqual(self.run_journal(['recent', '--session', 'other', '--since', first]).returncode, 0)
        self.assertNotEqual(self.run_journal(['recent', '--session', 'session1', '--since', 'missing']).returncode, 0)
        args = ['checkpoint', str(self.task), '--title', 'Incremental', '--session', 'session1']
        self.assertEqual(self.run_journal(args, 'Outcome.').returncode, 0)
        self.assertEqual(self.recent()['events'], [])
        self.event('PostToolUse', tool_use_id='three')
        self.assertEqual(self.run_journal(args, 'Outcome.').returncode, 0)
        self.assertEqual(len(self.recent()['events']), 1)

    def test_isolated_hook_ignores_project_pythonpath(self):
        marker = self.root / 'imported'
        (self.root / 'json.py').write_text('from pathlib import Path\nPath(' + repr(str(marker)) + ').write_text("executed")\n')
        self.env['PYTHONPATH'] = str(self.root)
        result = self.event()
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))
        self.assertFalse(marker.exists())

    def test_ambiguous_session_requires_override(self):
        self.event()
        self.env['CODEX_THREAD_ID'] = 'session1'
        self.env['CLAUDE_CODE_SESSION_ID'] = 'other'
        self.assertNotEqual(self.run_journal(['recent']).returncode, 0)
        self.assertEqual(self.run_journal(['recent', '--session', 'session1']).returncode, 0)

    def test_session_binds_first_task_and_child_only_cannot_bind(self):
        second = self.records / 'second'; second.mkdir()
        second_log = second / 'worklog.md'; second_log.write_text(self.old)
        (self.owners / 'second').write_text('owner\n')
        self.event()
        args = ['checkpoint', str(self.task), '--title', 'First', '--session', 'session1']
        self.assertEqual(self.run_journal(args, 'Outcome.').returncode, 0)
        args = ['checkpoint', str(second), '--title', 'Second', '--session', 'session1']
        self.assertNotEqual(self.run_journal(args, 'Outcome.').returncode, 0)
        self.assertEqual(second_log.read_text(), self.old)
        self.event('SubagentStart', session='childonly', agent_id='child')
        args = ['checkpoint', str(second), '--title', 'Child', '--session', 'childonly']
        self.assertNotEqual(self.run_journal(args, 'Outcome.').returncode, 0)
        self.assertEqual(second_log.read_text(), self.old)

    def test_no_ref_lifecycle_cycles_and_retry(self):
        config = self.home / '.config/agent-workspace/journal.json'
        data = json.loads(config.read_text()); data['max_events'] = 30; config.write_text(json.dumps(data))
        for kind, attrs in [('SessionStart', {'source': 'startup'}), ('PreCompact', {'trigger': 'manual'}), ('SessionStart', {'source': 'compact'}), ('PreCompact', {'trigger': 'manual'}), ('SessionStart', {'source': 'compact'}), ('SessionStart', {'source': 'compact'})]:
            result = self.event(kind, prompt_id=None, turn_id=None, **attrs)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, '', ''))
        events = self.recent()['events']
        self.assertEqual([event['kind'] for event in events], ['SessionStart', 'PreCompact', 'SessionStart', 'PreCompact', 'SessionStart'])

    def test_recent_prompts_across_checkpoint_and_tool_volume(self):
        config = self.home / '.config/agent-workspace/journal.json'
        data = json.loads(config.read_text()); data['max_events'] = 40; config.write_text(json.dumps(data))
        self.event(); prompt_id = self.recent()['prompts'][0]
        result = self.run_journal(['checkpoint', str(self.task), '--title', 'Marked', '--session', 'session1'], 'Outcome.')
        self.assertEqual(result.returncode, 0, result.stderr)
        for i in range(12): self.event('PostToolUse', tool_use_id='tool' + str(i))
        result = self.run_journal(['recent', '--session', 'session1', '--prompts'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(prompt_id, json.loads(result.stdout)['prompts'])
        self.assertNotIn(self.prompt, result.stdout)

    def test_recent_default_limit_and_unknown_session_checkpoint(self):
        config = self.home / '.config/agent-workspace/journal.json'
        data = json.loads(config.read_text()); data['max_events'] = 30; config.write_text(json.dumps(data))
        for i in range(12): self.event('PostToolUse', tool_use_id='event' + str(i))
        self.assertEqual(len(self.recent()['events']), 8)
        result = self.run_journal(['recent', '--session', 'session1', '--limit', '3'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(json.loads(result.stdout)['events']), 3)
        for limit in ('0', '101'):
            self.assertNotEqual(self.run_journal(['recent', '--session', 'session1', '--limit', limit]).returncode, 0)
        result = self.run_journal(['checkpoint', str(self.task), '--title', 'Unknown', '--session', 'unknown'], 'Outcome.')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.log.read_text(), self.old)

    def test_out_of_scope_and_retention_bound(self):
        self.event(cwd=str(self.home)); self.assertEqual(self.recent()['counts'], {})
        for i in range(8): self.event('PostToolUse', tool_use_id='tool' + str(i))
        self.assertLessEqual(sum(self.recent()['counts'].values()), 5)

if __name__ == "__main__":
    unittest.main()
