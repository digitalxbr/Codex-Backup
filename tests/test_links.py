import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from vault_core import ReadConnection
from vault_links import RestoredLinks, rebase_history, stage_rollouts


class RestoredLinkTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.project = self.root / 'Pessoal Teste' / 'Codex'
        self.project.mkdir(parents=True)
        self.file = self.project / 'check (1).txt'
        self.file.write_text('chegou', encoding='utf-8')
        self.links = RestoredLinks({r'C:\Users\Servico\Documents\Codex': self.project}, {},
                                   r'C:\Users\Servico\.codex', r'C:\Users\Pessoal\.codex')

    def test_local_links_with_spaces_line_numbers_and_file_uri(self):
        plain = '[check](C:/Users/Servico/Documents/Codex/check (1).txt:42)'
        uri = '[check](<file:///C:/Users/Servico/Documents/Codex/check%20%281%29.txt#L42>)'
        new = self.links.text(plain + '\n' + uri)
        self.assertIn('check%20%281%29.txt:42>', new)
        self.assertIn(self.file.as_uri() + '#L42>', new)
        self.assertNotIn('C:/Users/Servico/Documents/Codex/', new)
        self.assertEqual(new, self.links.text(new))

    def test_missing_target_and_fallback_cwd(self):
        text = '[private](C:/Users/Servico/Downloads/old.txt) [web](https://example.com/file)'
        self.assertEqual('[private] (arquivo indisponível no destino) [web](https://example.com/file)',
                         self.links.text(text))
        self.assertEqual(str(self.project), self.links.cwd(r'C:\Users\Servico\Documents\Codex\old\ca'))

    def test_changed_line_rebases_continuation_and_sqlite_offsets(self):
        parent = '00000000-0000-0000-0000-000000000001'
        child = '00000000-0000-0000-0000-000000000002'
        source_parent = self.root / f'rollout-{parent}.jsonl'
        source_child = self.root / f'rollout-{child}.jsonl'
        stage = self.root / 'stage'; stage.mkdir()
        first = b'{"ordinal":0,"type":"session_meta","payload":{}}\n'
        record = {'ordinal': 1, 'type': 'response_item', 'payload': {'type': 'message', 'role': 'assistant',
                  'content': [{'type': 'output_text', 'text': '[check](<C:/Users/Servico/Documents/Codex/check (1).txt>)'}]}}
        original = first + json.dumps(record).encode() + b'\n'
        source_parent.write_bytes(original)
        base = {'thread_id': parent, 'end_byte_offset': len(original), 'end_ordinal_exclusive': 2}
        source_child.write_bytes(json.dumps({'ordinal': 2, 'type': 'session_meta', 'payload': {'history_base': base}}).encode() + b'\n')
        files, offsets = stage_rollouts([source_child, source_parent], stage, self.links, lambda _: None)
        length = len(files[parent].read_bytes())
        self.assertNotEqual(len(original), length)
        self.assertEqual(length, json.loads(files[child].read_bytes())['payload']['history_base']['end_byte_offset'])
        self.assertEqual(original, source_parent.read_bytes())
        with sqlite3.connect(':memory:', factory=ReadConnection) as db:
            db.execute('CREATE TABLE thread_turns (thread_id TEXT, rollout_byte_offset INTEGER, rollout_end_byte_offset INTEGER)')
            db.execute('CREATE TABLE thread_history_projection_state (thread_id TEXT, next_rollout_byte_offset INTEGER)')
            db.execute('INSERT INTO thread_turns VALUES (?,?,?)', (parent, len(first), len(original)))
            db.execute('INSERT INTO thread_history_projection_state VALUES (?,?)', (parent, len(original)))
            rebase_history(db, offsets)
            self.assertEqual((len(first), length), db.execute('SELECT rollout_byte_offset, rollout_end_byte_offset FROM thread_turns').fetchone())
            self.assertEqual(length, db.execute('SELECT next_rollout_byte_offset FROM thread_history_projection_state').fetchone()[0])


if __name__ == '__main__':
    unittest.main(verbosity=2)
