from pathlib import Path
import sqlite3
import tempfile
import unittest

from vault_core import VaultEngine, VaultError, sha, ReadConnection
from vault_workspaces import workspace_plan, repair_workspaces, validate_choice


class WorkspaceRepairTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='vault-cwd-test-')
        self.root = Path(self.temp.name)
        self.source = self.root / 'Servico' / '.codex'; self.source.mkdir(parents=True)
        self.target = self.root / 'Pessoal' / '.codex'; self.target.mkdir(parents=True)
        self.base = self.root / 'Pessoal' / 'Documents'
        self.project = self.base / 'Codex'; (self.project / '2026-12-02' / 'ca').mkdir(parents=True)
        self.old = self.root / 'Servico' / 'Documents' / 'Codex'
        self.ids = ['01a236c7-1e3b-7f62-a92a-b734f33830ad', '01a1d021-d712-7ce1-8234-ab1e6581d194']
        self.manifest = {'source_profile':str(self.source), 'projects':[{'source':str(self.old),'name':'Codex'}],
                         'chats':[{'id':cid,'title':str(n)} for n,cid in enumerate(self.ids)]}
        self.state = self.target / 'state_5.sqlite'
        with sqlite3.connect(self.state, factory=ReadConnection) as db:
            db.execute('CREATE TABLE threads(id TEXT PRIMARY KEY,cwd TEXT,title TEXT,updated_at_ms INTEGER)')
            for cid, date in zip(self.ids, ['2026-12-02', '2026-11-12']):
                db.execute('INSERT INTO threads VALUES(?,?,?,?)',(cid,str(self.old/date/'ca'),'Title preserved',1234))
            db.execute('CREATE TABLE extra_messages(message TEXT)')
            db.execute('INSERT INTO extra_messages VALUES(?)',('New message after import — preserve me',))
        self.history = self.target/'thread_history_1.sqlite'; self.history.write_bytes(b'new history added in Pessoal')
        self.rollout = self.target/'continuation.jsonl'; self.rollout.write_bytes(b'new continuation must stay byte identical\n')
        self.history_hash = sha(self.history); self.rollout_hash = sha(self.rollout)
        self.engine = VaultEngine(guard=lambda:None)

    def tearDown(self): self.temp.cleanup()

    def rows(self):
        with sqlite3.connect(self.state, factory=ReadConnection) as db: return db.execute('SELECT * FROM threads ORDER BY id').fetchall()

    def choices(self):
        plan = workspace_plan(self.manifest,self.target,self.base)
        return [dict(row,after=row['after'] or str(self.project)) for row in plan['rows']]

    def test_repair_preserves_new_messages_and_only_updates_cwd(self):
        before = self.rows()
        plan = workspace_plan(self.manifest,self.target,self.base)
        self.assertTrue(plan['rows'][0]['after'])
        self.assertIsNone(plan['rows'][1]['after'])
        result = repair_workspaces(self.engine,self.manifest,self.target,self.base,self.choices())
        self.assertEqual(2,result['changed'])
        self.assertEqual([(r[0],r[2],r[3]) for r in before],[(r[0],r[2],r[3]) for r in self.rows()])
        with sqlite3.connect(self.state, factory=ReadConnection) as db:
            self.assertEqual('New message after import — preserve me',db.execute('SELECT message FROM extra_messages').fetchone()[0])
            self.assertEqual({'threads','extra_messages'},{r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")})
        self.assertEqual(self.history_hash,sha(self.history)); self.assertEqual(self.rollout_hash,sha(self.rollout))
        self.assertTrue((Path(result['recovery'])/'state-before.sqlite').is_file())
        self.assertTrue(all(not r['after'] for r in workspace_plan(self.manifest,self.target,self.base)['rows']))

    def test_invalid_or_outside_destination_and_source_profile_rejected(self):
        row = workspace_plan(self.manifest,self.target,self.base)['rows'][1]
        with self.assertRaises(VaultError): validate_choice(row,self.root)
        with self.assertRaises(VaultError): validate_choice(row,self.project/'missing')
        with self.assertRaises(VaultError): workspace_plan(self.manifest,self.source,self.base)

    def test_mid_transaction_failure_rolls_back_every_cwd(self):
        with sqlite3.connect(self.state, factory=ReadConnection) as db:
            db.execute("CREATE TRIGGER reject_second BEFORE UPDATE ON threads WHEN NEW.id='"+self.ids[1]+"' BEGIN SELECT RAISE(ABORT,'injected failure'); END")
        before = self.rows()
        with self.assertRaises(sqlite3.IntegrityError): repair_workspaces(self.engine,self.manifest,self.target,self.base,self.choices())
        self.assertEqual(before,self.rows()); self.assertEqual(self.history_hash,sha(self.history))

    def test_changes_after_preview_are_not_silently_overridden(self):
        choices = self.choices()
        with sqlite3.connect(self.state, factory=ReadConnection) as db: db.execute('UPDATE threads SET cwd=? WHERE id=?',(str(self.project),self.ids[0]))
        before = self.rows()
        with self.assertRaises(VaultError): repair_workspaces(self.engine,self.manifest,self.target,self.base,choices)
        self.assertEqual(before,self.rows())

    def test_native_trigger_cannot_change_other_metadata(self):
        with sqlite3.connect(self.state, factory=ReadConnection) as db:
            db.execute("CREATE TRIGGER change_title AFTER UPDATE ON threads BEGIN UPDATE threads SET title='unexpected' WHERE id=NEW.id; END")
        before = self.rows()
        with self.assertRaises(VaultError): repair_workspaces(self.engine,self.manifest,self.target,self.base,self.choices())
        self.assertEqual(before,self.rows())

    def test_native_extended_windows_path_prefix(self):
        with sqlite3.connect(self.state, factory=ReadConnection) as db:
            db.execute('UPDATE threads SET cwd=? WHERE id=?',('\\\\?\\'+str(self.old/'2026-12-02'/'ca'),self.ids[0]))
        row = workspace_plan(self.manifest,self.target,self.base)['rows'][0]
        self.assertEqual(str(self.project/'2026-12-02'/'ca'),row['after'])
        result = repair_workspaces(self.engine,self.manifest,self.target,self.base,[row])
        self.assertEqual(1,result['changed'])


if __name__ == '__main__': unittest.main(verbosity=2)

