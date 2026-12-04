from pathlib import Path
from contextlib import closing
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import sqlite3

from vault_core import Catalog


def response(text, scope='scope'):
    return {'type': 'response_item', '_vault_scope': scope, 'payload': {
        'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': text}]}}


def event(text):
    return {'type': 'event_msg', '_vault_scope': 'scope', 'payload': {
        'type': 'item_completed', 'item': {'type': 'agentMessage', 'text': text}}}


class CatalogReaderTests(TestCase):
    def test_legacy_turns_survive_modern_turns_without_duplicate_responses(self):
        with TemporaryDirectory() as directory:
            catalog = Catalog(directory)
            boundary = {'type': 'event_msg', 'payload': {'type': 'task_started'}, '_vault_scope': 'scope'}
            records = [response('legado'), boundary, response('atual'), event('atual'), response('continuação', 'nova')]
            with patch.object(catalog, 'records', return_value=iter(records)):
                messages = catalog.messages(SimpleNamespace(id='chat'))
        self.assertEqual(['legado', 'atual', 'continuação'], [message.text for message in messages])

    def test_legacy_database_without_image_index_still_reads_rollout(self):
        with TemporaryDirectory() as directory:
            catalog = Catalog(directory)
            with closing(sqlite3.connect(catalog.history_file)) as history:
                history.execute('CREATE TABLE legacy (test INTEGER)')
            with patch.object(catalog, 'lineage', return_value=[(Path('rollout'), None)]), patch.object(catalog, 'records', return_value=iter([response('texto')])):
                messages = catalog.messages(SimpleNamespace(id='chat', canonical=Path('rollout')))
        self.assertEqual(['texto'], [message.text for message in messages])
