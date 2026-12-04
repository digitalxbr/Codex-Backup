from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
import subprocess
import tempfile
import time
import urllib.parse
import uuid
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

APP_VERSION = '1.2.35'
FORMAT = 'codex-vault/1'
UUID_RE = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}', re.I)
HISTORY_TABLES = ('thread_turns', 'thread_items', 'thread_realtime_items', 'thread_history_projection_state')
PATH_KEYS = {'path', 'savedpath', 'url', 'imageurl', 'filepath', 'imagepath'}
LINK_RE = re.compile(r'(!?\[[^\]\r\n]*\]\()(<[^>\r\n]+>|[^)\r\n]+)(\))')


class VaultError(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path: Path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def normalized_path(value):
    value = urllib.parse.unquote(str(value))
    if value.lower().startswith('file:'):
        value = urllib.parse.urlparse(value).path
        if len(value) > 3 and value[0] == '/' and value[2] == ':':
            value = value[1:]
    return value.removeprefix('\\\\?\\').replace('/', '\\').casefold()


def local_path(value):
    value = urllib.parse.unquote(str(value))
    if value.lower().startswith('file:'):
        value = urllib.parse.urlparse(value).path
        if len(value) > 3 and value[0] == '/' and value[2] == ':':
            value = value[1:]
    return Path(value.removeprefix('\\\\?\\'))


def default_home():
    return Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').expanduser().resolve()


def app_data():
    base = Path(os.environ.get('LOCALAPPDATA') or Path.home())
    root = base / 'CodexBackup'
    legacy = base / 'CodexVault'
    if not root.exists() and legacy.is_dir():
        try:
            legacy.rename(root)
        except OSError as exc:
            raise VaultError('Feche a versão anterior para migrar as configurações para Codex Backup.') from exc
    root.mkdir(parents=True, exist_ok=True)
    return root


class ReadConnection(sqlite3.Connection):
    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            self.close()


def connect_readonly(path):
    path = Path(path).resolve()
    wal = Path(str(path) + '-wal')
    shm = Path(str(path) + '-shm')
    if wal.exists() and wal.stat().st_size and not shm.exists():
        raise VaultError('O índice está em recuperação. Feche o Codex para examiná-lo com segurança.')
    uri = path.as_uri() + ('?mode=ro' if wal.exists() and wal.stat().st_size else '?mode=ro&immutable=1')
    connection = sqlite3.connect(uri, uri=True, timeout=5, factory=ReadConnection)
    connection.row_factory = sqlite3.Row
    return connection


def snapshot_db(source, destination):
    reader = connect_readonly(source)
    writer = sqlite3.connect(destination)
    try:
        reader.backup(writer)
        if writer.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise VaultError('O banco de dados não passou na verificação de integridade.')
    finally:
        writer.close(); reader.close()


def codex_processes():
    if os.name != 'nt':
        return []
    script = ("$ErrorActionPreference='Stop'; $found=@(Get-Process | "
              "Where-Object { $_.ProcessName -in @('codex','ChatGPT','codex-app-server') } | "
              "Select-Object ProcessName,Id); ConvertTo-Json -InputObject @($found) -Compress")
    result = subprocess.run(['powershell.exe', '-NoProfile', '-Command', script],
                            capture_output=True, encoding='utf-8', errors='replace',
                            creationflags=subprocess.CREATE_NO_WINDOW, timeout=25)
    if result.returncode != 0:
        raise VaultError('Não foi possível confirmar se o Codex está fechado.')
    text = result.stdout.strip()
    if not text:
        raise VaultError('A verificação de processos não retornou um resultado. Nenhum banco será alterado.')
    try:
        found = json.loads(text)
    except ValueError as exc:
        raise VaultError('A verificação de processos retornou uma resposta inesperada.') from exc
    return found if isinstance(found, list) else [found]


def require_closed():
    if codex_processes():
        raise VaultError('Feche completamente o Codex/ChatGPT, inclusive nos outros usuários, '
                         'e tente novamente. O Codex Backup pode continuar aberto.')


@contextlib.contextmanager
def open_rollout(path):
    path = Path(path)
    if path.name.endswith('.jsonl.zst'):
        from compression import zstd
        with zstd.open(path, 'rb') as stream:
            yield stream
    else:
        with path.open('rb') as stream:
            yield stream


def rollout_id(path):
    ids = UUID_RE.findall(Path(path).name)
    return ids[-1].lower() if ids else None


def header(path):
    with open_rollout(path) as stream:
        line = stream.readline(16 * 1024 * 1024)
        return json.loads(line).get('payload', {})


def schema(connection, table):
    row = connection.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row[0] if row else None


def history_schema(connection):
    return {table: schema(connection, table) for table in HISTORY_TABLES}


@dataclass
class Chat:
    id: str
    title: str
    canonical: Path
    files: list[Path]
    archived: bool = False
    updated: float = 0
    category: str = 'Conversa'
    messages: int = 0
    size: int = 0
    images: int = 0
    last_message: str = ''
    last_timestamp: str = ''
    warning: str = ''
    metadata: dict = field(default_factory=dict, repr=False)


@dataclass
class Message:
    role: str
    text: str
    timestamp: str = ''
    images: list[str] = field(default_factory=list)


class Catalog:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.by_rollout = {}
        self.chats = []
        self._media = None
        self._messages = {}
        self._file_stats = {}
        self.thread_schema = None
        self.state_file = self.root / 'state_5.sqlite'
        self.history_file = self.root / 'thread_history_1.sqlite'

    def scan(self, progress=None):
        progress = progress or (lambda text: None)
        groups = {}
        for folder in ('sessions', 'archived_sessions'):
            base = self.root / folder
            if not base.exists():
                continue
            for path in base.rglob('*'):
                if path.is_symlink() or not path.is_file() or not path.name.endswith(('.jsonl', '.jsonl.zst')):
                    continue
                rid = rollout_id(path)
                if not rid:
                    continue
                previous = self.by_rollout.get(rid)
                if previous and previous.name.endswith('.jsonl') and path.name.endswith('.zst'):
                    continue
                self.by_rollout[rid] = path
        for path in self.by_rollout.values():
            try:
                meta = header(path)
                sid = meta.get('id') or meta.get('session_id')
                if sid:
                    groups.setdefault(sid, []).append(path)
            except (OSError, ValueError):
                continue
        rows = {}
        if self.state_file.exists():
            with connect_readonly(self.state_file) as connection:
                self.thread_schema = schema(connection, 'threads')
                if self.thread_schema:
                    rows = {row['id']: dict(row) for row in connection.execute('SELECT * FROM threads')}
        self.chats = []
        for sid, files in groups.items():
            row = rows.get(sid, {})
            recorded = local_path(row.get('rollout_path', '')) if row.get('rollout_path') else None
            canonical = next((p for p in files if recorded and normalized_path(p) == normalized_path(recorded)), None)
            if canonical is None and recorded:
                canonical = next((p for p in files if p.name.removesuffix('.zst') == recorded.name.removesuffix('.zst')), None)
            canonical = canonical or max(files, key=lambda p: (p.name.count('_'), p.name))
            title = row.get('name') or row.get('title') or 'Conversa sem título'
            updated = row.get('updated_at_ms', 0) / 1000 if row.get('updated_at_ms') else row.get('updated_at', 0)
            chat = Chat(sid, title, canonical, files, bool(row.get('archived', 'archived_sessions' in canonical.parts)),
                        updated or canonical.stat().st_mtime, 'Projeto' if row.get('project_id') else 'Conversa',
                        size=sum(p.stat().st_size for p in files), metadata=row)
            progress('Lendo ' + title[:65])
            try:
                messages = self.messages(chat)
                chat.messages = sum(m.role in ('user', 'assistant') for m in messages)
                chat.images = sum(len(m.images) for m in messages)
                chat.last_message = next((m.text for m in reversed(messages) if m.text), '')[:160]
                chat.last_timestamp = messages[-1].timestamp if messages else ''
            except Exception as exc:
                chat.warning = str(exc)
            self.chats.append(chat)
        self.chats.sort(key=lambda c: c.updated, reverse=True)
        return self.chats

    def lineage(self, path, visited=None):
        visited = set() if visited is None else set(visited)
        rid = rollout_id(path)
        if rid in visited:
            raise VaultError('Referência circular entre continuações. Os arquivos foram preservados.')
        visited.add(rid)
        meta = header(path)
        base = meta.get('history_base')
        segments = []
        if base:
            ancestor = self.by_rollout.get(base['thread_id'].lower())
            if not ancestor:
                raise VaultError('Falta o arquivo inicial de uma continuação desta conversa.')
            ancestor_segments = self.lineage(ancestor, visited)
            cutoff = base['end_ordinal_exclusive']
            for ancestor_path, end in ancestor_segments:
                first_ordinal = None
                with open_rollout(ancestor_path) as stream:
                    first_ordinal = json.loads(stream.readline()).get('ordinal', 0)
                if first_ordinal < cutoff:
                    segments.append((ancestor_path, min(end, cutoff) if end is not None else cutoff))
        segments.append((path, None))
        return segments

    def records(self, chat):
        expected = None
        for path, end in self.lineage(chat.canonical):
            total_bytes = 0
            count = 0
            highest = None
            with open_rollout(path) as stream:
                for raw in stream:
                    record = json.loads(raw)
                    ordinal = record.get('ordinal')
                    if end is not None and ordinal is not None and ordinal >= end:
                        break
                    if ordinal is not None:
                        if expected is not None and ordinal != expected:
                            raise VaultError('A sequência da conversa tem uma lacuna no registro ' + str(expected))
                        expected = ordinal + 1
                        highest = ordinal
                    total_bytes += len(raw); count += 1
                    record['_vault_scope'] = rollout_id(path)
                    yield record
            if end is None:
                self._file_stats[str(path)] = {'bytes': total_bytes, 'records': count, 'next_ordinal': None if highest is None else highest + 1}

    def messages(self, chat):
        if chat.id in self._messages:
            return self._messages[chat.id]
        result = []
        fallback = []
        messages = []
        active_scope = None

        def finish_turn():
            has_events = any(message.role in ('user', 'assistant') for _, message in result)
            chosen = result if has_events else sorted(result + fallback, key=lambda entry: entry[0])
            messages.extend(message for _, message in chosen)
            result.clear()
            fallback.clear()

        pending_images = []
        generated_ids = set()
        generated = {}
        if self.history_file.exists():
            scopes = {rollout_id(path) for path, _ in self.lineage(chat.canonical)}
            with connect_readonly(self.history_file) as connection:
                fields = {row['name'] for row in connection.execute('PRAGMA table_info(thread_items)')}
                if {'thread_id', 'rollout_ordinal', 'item_json', 'item_type'} <= fields:
                    for row in connection.execute("SELECT thread_id,rollout_ordinal,item_json FROM thread_items WHERE item_type='imageGeneration' AND thread_id IN (" + ','.join('?' for _ in scopes) + ')', tuple(scopes)):
                        try:
                            item = json.loads(row['item_json'])
                        except (ValueError, TypeError):
                            continue
                        if isinstance(item, dict):
                            generated[(row['thread_id'], row['rollout_ordinal'])] = item
        for position, record in enumerate(self.records(chat)):
            payload = record.get('payload', {})
            kind = record.get('type')
            scope = record.get('_vault_scope')
            if scope != active_scope or (kind == 'event_msg' and payload.get('type') == 'task_started'):
                finish_turn()
                pending_images = []
                active_scope = scope
            timestamp = record.get('timestamp', '')
            body = payload.get('item', payload) if kind == 'response_item' else payload
            if kind == 'response_item' and body.get('type') == 'message' and body.get('role') in ('user', 'assistant'):
                text = '\n'.join(part.get('text', '') for part in body.get('content', []) if part.get('type') in ('input_text', 'output_text', 'text'))
                imgs = [part['image_url'] for part in body.get('content', []) if part.get('type') == 'input_image' and part.get('image_url')]
                fallback.append((position, Message(body['role'], text, timestamp, imgs)))
                if body['role'] == 'user':
                    pending_images = imgs
            if kind == 'event_msg' and payload.get('type') == 'item_completed':
                item = payload.get('item', {})
                item_kind = str(item.get('type', '')).replace('_', '').lower()
                if item_kind == 'usermessage':
                    content = item.get('content', [])
                    text = '\n'.join(part.get('text', '') for part in content if part.get('type') == 'text')
                    local = [part['path'] for part in content if str(part.get('type', '')).replace('_', '').lower() == 'localimage' and part.get('path')]
                    images = pending_images if len(pending_images) == len(local) and local else local
                    pending_images = []
                    result.append((position, Message('user', text, timestamp, images)))
                elif item_kind == 'agentmessage':
                    text = item.get('text')
                    if not isinstance(text, str):
                        content = item.get('content', [])
                        text = content if isinstance(content, str) else '\n'.join(
                            part.get('text', '') for part in content
                            if isinstance(part, dict) and str(part.get('type', '')).replace('_', '').lower() in ('text', 'outputtext'))
                    result.append((position, Message('assistant', text, timestamp)))
                elif item_kind == 'extension' and (record.get('_vault_scope'), record.get('ordinal')) not in generated:
                    def find_generated(value):
                        if isinstance(value, dict):
                            keys = set(value)
                            if ('saved_path' in keys or 'savedPath' in keys) and ('result' in keys or 'generation_id' in keys or 'generationId' in keys):
                                location = value.get('saved_path') or value.get('savedPath')
                                if location and location not in generated_ids:
                                    generated_ids.add(location)
                                result.append((position, Message('image', 'Imagem gerada', timestamp, [location])))
                            for child in value.values():
                                find_generated(child)
                        elif isinstance(value, list):
                            for child in value:
                                find_generated(child)
                    find_generated(item)
            generated_item = generated.get((record.get('_vault_scope'), record.get('ordinal')))
            if generated_item:
                location = generated_item.get('savedPath')
                if location and location not in generated_ids:
                    generated_ids.add(location)
                    result.append((position, Message('image', 'Imagem gerada', timestamp, [location])))
        finish_turn()
        self._messages[chat.id] = messages
        return self._messages[chat.id]

    def collect_media(self, selected, progress=None):
        progress = progress or (lambda text: None)
        media = {}
        blobs = {}
        references = {}
        selected_ids = {chat.id for chat in selected}
        def add(original, data):
            if not original or not data:
                return
            key = normalized_path(original)
            digest = hashlib.sha256(data).hexdigest()
            ext = '.png' if data.startswith(b'\x89PNG') else '.jpg' if data.startswith(b'\xff\xd8') else '.webp' if data[8:12] == b'WEBP' else local_path(original).suffix.lower()
            if ext not in ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.svg'):
                return
            name = digest + ext
            blobs[name] = data
            media[key] = {'original': original, 'asset': 'media/' + name, 'sha256': digest, 'bytes': len(data)}
        def image_parts(parts):
            found = []
            if not isinstance(parts, list):
                return found
            for part in parts:
                value = part.get('image_url') if isinstance(part, dict) and part.get('type') == 'input_image' else None
                if isinstance(value, str) and value.startswith('data:image/') and ';base64,' in value:
                    try:
                        found.append(base64.b64decode(value.split(',', 1)[1], validate=True))
                    except ValueError:
                        found.append(None)
            return found
        paths = []
        for chat in selected:
            paths.extend(path for path, _ in self.lineage(chat.canonical))
        for path in dict.fromkeys(paths):
            progress('Recolhendo imagens de ' + path.name[:45])
            pending = None
            views = []
            with open_rollout(path) as stream:
                for raw in stream:
                    record = json.loads(raw); payload = record.get('payload', {}); kind = record.get('type')
                    body = payload.get('item', payload) if kind == 'response_item' else payload
                    if kind == 'response_item' and body.get('type') == 'message' and body.get('role') == 'user':
                        imgs = image_parts(body.get('content'))
                        pending = (record.get('ordinal'), imgs) if imgs else None
                    if kind == 'event_msg' and payload.get('type') == 'item_completed':
                        item = payload.get('item', {})
                        item_kind = str(item.get('type', '')).replace('_', '').lower()
                        if item_kind == 'usermessage':
                            originals = [part['path'] for part in item.get('content', []) if str(part.get('type', '')).replace('_', '').lower() == 'localimage' and part.get('path')]
                            references.update({normalized_path(path): path for path in originals})
                            if pending and (pending[0] is None or pending[0] + 1 == record.get('ordinal')) and len(originals) == len(pending[1]):
                                for original, data in zip(originals, pending[1]):
                                    add(original, data)
                            pending = None
                        elif item_kind == 'imageview':
                            views.append(item['path'])
                            references[normalized_path(item['path'])] = item['path']
                    if kind == 'response_item' and body.get('type') in ('custom_tool_call_output', 'function_call_output'):
                        imgs = image_parts(body.get('output'))
                        if imgs and len(imgs) == len(views):
                            for original, data in zip(views, imgs):
                                add(original, data)
                        views = []
        scopes = {rollout_id(path) for path in paths} | selected_ids
        if self.history_file.exists():
            with connect_readonly(self.history_file) as connection:
                placeholders = ','.join('?' for _ in scopes)
                for row in connection.execute('SELECT item_type,item_json FROM thread_items WHERE thread_id IN (' + placeholders + ')', tuple(scopes)):
                    item = json.loads(row['item_json'])
                    if row['item_type'] == 'imageGeneration':
                        original = item.get('savedPath')
                        if original:
                            references[normalized_path(original)] = original
                        if original and local_path(original).is_file():
                            add(original, local_path(original).read_bytes())
                        elif original and item.get('result'):
                            value = item['result']
                            add(original, base64.b64decode(value.split(',', 1)[1] if value.startswith('data:') else value, validate=True))
                    def find_paths(value, key=''):
                        if isinstance(value, dict):
                            for k, child in value.items():
                                find_paths(child, k)
                        elif isinstance(value, list):
                            for child in value:
                                find_paths(child, key)
                        elif isinstance(value, str) and key.replace('_', '').lower() in PATH_KEYS:
                            candidate = local_path(value)
                            if candidate.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.svg') and candidate.is_file():
                                add(value, candidate.read_bytes())
                    find_paths(item)
        self._missing_media = [value for key, value in references.items() if key not in media]
        return list(media.values()), blobs


def clone_history(source, destination, scopes):
    reader = connect_readonly(source)
    writer = sqlite3.connect(destination)
    try:
        for table in HISTORY_TABLES:
            sql = schema(reader, table)
            if not sql:
                raise VaultError('Formato de histórico não suportado: falta ' + table)
            writer.execute(sql)
        migration = schema(reader, '_sqlx_migrations')
        if migration:
            writer.execute(migration)
            rows = reader.execute('SELECT * FROM _sqlx_migrations').fetchall()
            if rows:
                writer.executemany('INSERT INTO _sqlx_migrations VALUES (' + ','.join('?' for _ in rows[0]) + ')', [tuple(r) for r in rows])
        marks = ','.join('?' for _ in scopes)
        for table in HISTORY_TABLES:
            rows = reader.execute('SELECT * FROM ' + table + ' WHERE thread_id IN (' + marks + ')', tuple(scopes)).fetchall()
            if rows:
                writer.executemany('INSERT INTO ' + table + ' VALUES (' + ','.join('?' for _ in rows[0]) + ')', [tuple(r) for r in rows])
        writer.commit()
        if writer.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise VaultError('O histórico filtrado não passou na verificação.')
    finally:
        writer.close(); reader.close()


def rewrite_media(value, mapping, key=''):
    if isinstance(value, dict):
        return {name: rewrite_media(child, mapping, name) for name, child in value.items()}
    if isinstance(value, list):
        return [rewrite_media(child, mapping, key) for child in value]
    if not isinstance(value, str):
        return value
    if key.replace('_', '').lower() in PATH_KEYS and normalized_path(value) in mapping:
        path = mapping[normalized_path(value)]
        return path.as_uri() if value.lower().startswith('file:') else str(path)
    if key == 'text':
        def replace(match):
            path = mapping.get(normalized_path(match.group(2).strip('<>')))
            return match.group(1) + '<' + path.as_posix() + '>' + match.group(3) if path else match.group(0)
        return LINK_RE.sub(replace, value)
    return value


class VaultEngine:
    def __init__(self, guard: Callable = require_closed):
        self.guard = guard

    def create_backup(self, catalog, ids, output, progress=None, project_folders=None):
        progress = progress or (lambda text: None)
        self.guard()
        # The dashboard may have been opened before Codex wrote its final continuation.
        # Re-read the closed profile so the archive uses the latest canonical rollout.
        fresh = Catalog(catalog.root)
        fresh.state_file = catalog.state_file; fresh.history_file = catalog.history_file
        fresh.scan(progress)
        catalog = fresh
        ids = set(ids)
        if ids - {chat.id for chat in catalog.chats}:
            raise VaultError('Uma conversa selecionada mudou de lugar. Atualize a lista e tente novamente.')
        selected = [chat for chat in catalog.chats if chat.id in ids]
        if not selected:
            raise VaultError('Selecione pelo menos uma conversa.')
        if any(chat.warning for chat in selected):
            raise VaultError('Uma das conversas tem arquivos incompletos. Confira a prévia antes de salvar.')
        if not catalog.history_file.exists() or not catalog.thread_schema:
            raise VaultError('Este formato não tem os índices necessários para uma restauração completa.')
        output = Path(output)
        output.parent.mkdir(parents=True, exist_ok=True)
        from vault_projects import collect_projects
        projects, project_files = collect_projects(project_folders, output, catalog.root, progress)
        partial = output.with_name(output.name + '.' + uuid.uuid4().hex + '.partial')
        with tempfile.TemporaryDirectory(prefix='codex-vault-backup-') as temporary:
            work = Path(temporary)
            snapshot_db(catalog.state_file, work / 'state.sqlite')
            snapshot_db(catalog.history_file, work / 'history-full.sqlite')
            media, blobs = catalog.collect_media(selected, progress)
            scopes = set()
            files = dict(project_files)
            chats = []
            with connect_readonly(work / 'state.sqlite') as state:
                thread_rows = {row['id']: dict(row) for row in state.execute('SELECT * FROM threads')}
            with connect_readonly(work / 'history-full.sqlite') as history:
                for chat in selected:
                    dependencies = [p for p, _ in catalog.lineage(chat.canonical)]
                    raw_paths = []
                    for path in dependencies:
                        relative = path.relative_to(catalog.root).as_posix()
                        member = 'codex/' + relative
                        files[member] = path
                        raw_paths.append(member)
                        rid = rollout_id(path)
                        scopes.add(rid)
                        # Validate each immutable rollout scope, not just the logical chat ID.
                        byte_count = 0; last_ordinal = None
                        with open_rollout(path) as stream:
                            for line in stream:
                                byte_count += len(line)
                                last_ordinal = json.loads(line).get('ordinal')
                        projection = history.execute('SELECT next_rollout_byte_offset,next_rollout_ordinal '
                                                     'FROM thread_history_projection_state WHERE thread_id=?', (rid,)).fetchone()
                        if not projection or tuple(projection) != (byte_count, last_ordinal + 1 if last_ordinal is not None else None):
                            raise VaultError('O índice de uma continuação está desatualizado: ' + chat.title
                                             + '. O Codex Backup consegue ler os arquivos, mas não vai marcar esse pacote como restaurável.')
                    scopes.add(chat.id)
                    if chat.id not in thread_rows:
                        raise VaultError('Falta o cadastro nativo de ' + chat.title)
                    chats.append({'id': chat.id, 'title': chat.title, 'messages': chat.messages,
                                  'updated': chat.updated, 'archived': chat.archived, 'category': chat.category,
                                  'canonical': 'codex/' + chat.canonical.relative_to(catalog.root).as_posix(),
                                  'files': raw_paths, 'scopes': sorted({rollout_id(p) for p in dependencies} | {chat.id}),
                                  'thread': thread_rows[chat.id]})
            clone_history(work / 'history-full.sqlite', work / 'history.sqlite', scopes)
            files['history.sqlite'] = work / 'history.sqlite'
            entries = []
            try:
                with zipfile.ZipFile(partial, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=5, allowZip64=True) as archive:
                    for index, (member, path) in enumerate(files.items()):
                        progress('Salvando arquivo %d de %d' % (index + 1, len(files)))
                        digest = sha(path)
                        archive.write(path, member)
                        if sha(path) != digest:
                            raise VaultError('Um arquivo mudou durante o backup. A cópia incompleta foi descartada.')
                        entries.append({'path': member, 'sha256': digest, 'bytes': path.stat().st_size})
                    for name, data in blobs.items():
                        archive.writestr('media/' + name, data)
                        entries.append({'path': 'media/' + name, 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)})
                    manifest = {'format': FORMAT, 'app_version': APP_VERSION, 'created': now(),
                                'source_profile': str(catalog.root), 'chats': chats, 'media': media,
                                'thread_schema': catalog.thread_schema, 'files': entries,
                                'scope_model': 'immutable-rollout-id', 'credentials_included': False,
                                'missing_media': getattr(catalog, '_missing_media', []), 'projects': projects}
                    archive.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2))
                self.verify_backup(partial, progress)
                if output.exists():
                    raise VaultError('Já existe um arquivo com esse nome. Escolha outro para preservar o backup anterior.')
                os.replace(partial, output)
            finally:
                if partial.exists():
                    partial.unlink()
        return manifest

    def verify_backup(self, path, progress=None):
        progress = progress or (lambda text: None)
        try:
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                if len(names) != len(set(names)):
                    raise VaultError('O pacote contém nomes duplicados.')
                manifest = json.loads(archive.read('manifest.json'))
                if manifest.get('format') != FORMAT or manifest.get('scope_model') != 'immutable-rollout-id':
                    raise VaultError('Esse arquivo não é um backup compatível do Codex Backup.')
                entries = manifest['files']
                expected = {entry['path'] for entry in entries} | {'manifest.json'}
                if set(names) != expected:
                    raise VaultError('A lista de arquivos do pacote não corresponde ao manifesto.')
                from vault_projects import validate_projects
                validate_projects(manifest)
                seen_chat_ids = set()
                for chat in manifest['chats']:
                    if not UUID_RE.fullmatch(chat['id']) or chat['id'] in seen_chat_ids or chat['thread'].get('id') != chat['id']:
                        raise VaultError('O pacote contém um cadastro de conversa inválido.')
                    seen_chat_ids.add(chat['id'])
                    if chat['canonical'] not in chat['files'] or not chat['files']:
                        raise VaultError('O arquivo principal não pertence à conversa declarada.')
                    for member in chat['files']:
                        if member not in expected or not member.startswith(('codex/sessions/', 'codex/archived_sessions/')):
                            raise VaultError('Uma conversa referencia um arquivo fora das pastas de sessões.')
                    if any(not UUID_RE.fullmatch(scope) for scope in chat['scopes']):
                        raise VaultError('Uma continuação possui um identificador inválido.')
                for item in manifest['media']:
                    if item['asset'] not in expected or not item['asset'].startswith('media/'):
                        raise VaultError('O pacote referencia uma imagem ausente ou fora da pasta de mídia.')
                for index, entry in enumerate(entries):
                    member = entry['path']
                    candidate = Path(member)
                    if candidate.is_absolute() or '..' in candidate.parts or '\\' in member or ':' in member:
                        raise VaultError('O pacote contém um caminho inseguro.')
                    progress('Verificando arquivo %d de %d' % (index + 1, len(entries)))
                    digest = hashlib.sha256()
                    size = 0
                    with archive.open(member) as stream:
                        while chunk := stream.read(1024 * 1024):
                            digest.update(chunk); size += len(chunk)
                    if digest.hexdigest() != entry['sha256'] or size != entry['bytes']:
                        raise VaultError('Um arquivo do backup está incompleto ou foi alterado: ' + member)
                return manifest
        except (zipfile.BadZipFile, KeyError, ValueError) as exc:
            raise VaultError('Não foi possível validar esse backup: ' + str(exc)) from exc

    def extract_preview(self, backup, progress=None):
        manifest = self.verify_backup(backup, progress)
        cache = app_data() / 'preview' / sha(Path(backup))[:20]
        if not (cache / 'ready.json').exists():
            cache.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(backup) as archive:
                for entry in manifest['files']:
                    if entry['path'].startswith('projects/'):
                        continue
                    path = cache / entry['path']
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry['path']) as source, path.open('wb') as destination:
                        shutil.copyfileobj(source, destination)
            (cache / 'ready.json').write_text(json.dumps(manifest), encoding='utf-8')
        catalog = Catalog(cache / 'codex')
        catalog.history_file = cache / 'history.sqlite'
        catalog.scan(progress)
        by_id = {chat['id']: chat for chat in manifest['chats']}
        for chat in catalog.chats:
            metadata = by_id.get(chat.id, {})
            chat.title = metadata.get('title', chat.title)
            chat.updated = metadata.get('updated', chat.updated)
            chat.category = metadata.get('category', chat.category)
        catalog._preview_media = {normalized_path(item['original']): cache / item['asset'] for item in manifest['media']}
        return catalog, manifest

    def restore_plan(self, backup, target, progress=None):
        manifest = self.verify_backup(backup, progress)
        target = Path(target).resolve()
        state_path = target / 'state_5.sqlite'
        history_path = target / 'thread_history_1.sqlite'
        if not state_path.exists() or not history_path.exists():
            raise VaultError('Abra o Codex neste usuário e crie um chat local antes de restaurar.')
        with connect_readonly(state_path) as connection:
            if schema(connection, 'threads') != manifest['thread_schema']:
                raise VaultError('As versões do banco de origem e destino são diferentes. Restauração bloqueada; o backup continua legível no Codex Backup.')
            existing = {row[0] for row in connection.execute('SELECT id FROM threads')}
        catalog, _ = self.extract_preview(backup, progress)
        archive_history = catalog.root.parent / 'history.sqlite'
        with connect_readonly(history_path) as destination, connect_readonly(archive_history) as source:
            if history_schema(destination) != history_schema(source):
                raise VaultError('O formato do histórico de destino é diferente. Nenhuma conversa foi alterada.')
        incoming = [chat for chat in manifest['chats'] if chat['id'] not in existing]
        skipped = [chat for chat in manifest['chats'] if chat['id'] in existing]
        # Reject an immutable scope that is already in use by another destination thread.
        with connect_readonly(history_path) as connection:
            for chat in incoming:
                for scope in chat['scopes']:
                    if connection.execute('SELECT 1 FROM thread_history_projection_state WHERE thread_id=?', (scope,)).fetchone():
                        raise VaultError('Uma continuação já existe no destino com outro cadastro. A restauração foi bloqueada para não sobrescrevê-la.')
        return {'manifest': manifest, 'incoming': incoming, 'skipped': skipped, 'target': target, 'cache': catalog.root.parent}

    def restore(self, backup, target, progress=None, workspace_mapping=None, project_base=None, include_projects=False):
        progress = progress or (lambda text: None)
        self.guard()
        plan = self.restore_plan(backup, target, progress)
        target = plan['target']; manifest = plan['manifest']; cache = plan['cache']
        projects_result = None
        if include_projects and manifest.get('projects'):
            if project_base is None or not str(project_base).strip():
                raise VaultError('Selecione a pasta que vai receber os projetos.')
            from vault_projects import restore_projects, safe_relative
            base = Path(project_base).resolve()
            for project in manifest['projects']:
                root = (base / safe_relative(project['name'])).resolve()
                if root.is_relative_to(target) or target.is_relative_to(root):
                    raise VaultError('Escolha uma pasta de projetos separada do perfil .codex.')
            projects_result = restore_projects(self, backup, project_base, progress)
            self.guard()
            plan = self.restore_plan(backup, target, progress)
        if not plan['incoming']:
            return {'restored': 0, 'skipped': len(plan['skipped']), 'projects': projects_result,
                    'message': 'Essas conversas já existem. Nenhuma foi substituída.'}
        from vault_links import RestoredLinks, project_destinations, rebase_history, stage_rollouts
        if project_base is not None:
            workspace_mapping = project_destinations(manifest, project_base)
        restore_root = app_data() / 'restores'
        if restore_root.exists():
            for receipt_file in restore_root.glob('*/receipt.json'):
                try:
                    previous = json.loads(receipt_file.read_text(encoding='utf-8'))
                except (OSError, ValueError):
                    continue
                if previous.get('status') == 'installing' and normalized_path(previous.get('target', '')) == normalized_path(target):
                    raise VaultError('Há uma restauração interrompida neste destino. Preserve os relatórios em '
                                     + str(receipt_file.parent) + ' antes de tentar outra.')
        job = app_data() / 'restores' / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8])
        job.mkdir(parents=True)
        progress('Guardando uma cópia dos bancos do destino')
        state_path = target / 'state_5.sqlite'; history_path = target / 'thread_history_1.sqlite'
        snapshot_db(state_path, job / 'state-before.sqlite')
        snapshot_db(history_path, job / 'history-before.sqlite')
        staged_state = job / 'state-new.sqlite'; staged_history = job / 'history-new.sqlite'
        shutil.copy2(job / 'state-before.sqlite', staged_state)
        shutil.copy2(job / 'history-before.sqlite', staged_history)
        mapping = {normalized_path(item['original']): target / 'attachments' / 'codex-vault' / Path(item['asset']).name for item in manifest['media']}
        links = RestoredLinks(workspace_mapping, mapping, manifest.get('source_profile'), target)
        members = {member for chat in plan['incoming'] for member in chat['files']}
        rollout_stage = job / 'rollouts'; rollout_stage.mkdir()
        staged_rollouts, offsets = stage_rollouts([cache / member for member in sorted(members)], rollout_stage, links, progress)
        state = sqlite3.connect(staged_state)
        history = sqlite3.connect(staged_history)
        source = sqlite3.connect(cache / 'history.sqlite')
        installed_files = []
        receipt = {'status': 'prepared', 'target': str(target), 'backup': str(backup), 'restored_ids': [chat['id'] for chat in plan['incoming']]}
        try:
            state.execute('PRAGMA foreign_keys=ON'); history.execute('PRAGMA foreign_keys=ON')
            valid_columns = {row[1] for row in state.execute('PRAGMA table_info(threads)')}
            for chat in plan['incoming']:
                row = dict(chat['thread'])
                if set(row) != valid_columns or any(not re.fullmatch(r'[a-zA-Z_][a-zA-Z0-9_]*', column) for column in row):
                    raise VaultError('Os campos do cadastro de conversa são incompatíveis.')
                canonical = chat['canonical'].removeprefix('codex/')
                row['rollout_path'] = str(target / canonical)
                if 'cwd' in row:
                    row['cwd'] = links.cwd(row['cwd'])
                # UI grouping is kept in the Codex Backup; do not invent destination project identities.
                for key in ('project_id', 'thread_section_id', 'attached_thread_parent_id'):
                    if key in row:
                        row[key] = None
                if 'is_pinned' in row:
                    row['is_pinned'] = 0
                columns = list(row)
                names = ','.join('"' + name + '"' for name in columns)
                state.execute('INSERT INTO threads (' + names + ') VALUES (' + ','.join('?' for _ in columns) + ')', [row[k] for k in columns])
                marks = ','.join('?' for _ in chat['scopes'])
                for table in HISTORY_TABLES:
                    rows = source.execute('SELECT * FROM ' + table + ' WHERE thread_id IN (' + marks + ')', tuple(chat['scopes'])).fetchall()
                    columns = [r[1] for r in source.execute('PRAGMA table_info(' + table + ')')]
                    json_index = columns.index('item_json') if 'item_json' in columns else None
                    for values in rows:
                        values = list(values)
                        if json_index is not None:
                            item = json.loads(values[json_index])
                            links.item(item)
                            values[json_index] = json.dumps(rewrite_media(item, mapping), ensure_ascii=False, separators=(',', ':'))
                        history.execute('INSERT OR IGNORE INTO ' + table + ' VALUES (' + ','.join('?' for _ in values) + ')', values)
            rebase_history(history, offsets)
            state.commit(); history.commit()
            if state.execute('PRAGMA foreign_key_check').fetchall() or history.execute('PRAGMA foreign_key_check').fetchall():
                raise VaultError('As referências do banco de destino são incompatíveis.')
            if state.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or history.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise VaultError('O teste da restauração não passou na integridade.')
        finally:
            source.close(); state.close(); history.close()
        files = [(staged_rollouts[rollout_id(member)], target / member.removeprefix('codex/')) for member in members]
        files.extend((cache / item['asset'], mapping[normalized_path(item['original'])]) for item in manifest['media'])
        for source_file, destination in files:
            if not destination.resolve().is_relative_to(target):
                raise VaultError('Um arquivo tentaria sair da pasta de destino.')
            if destination.exists() and sha(destination) != sha(source_file):
                raise VaultError('Já existe um arquivo diferente nesse caminho: ' + destination.name)
        self.guard()
        # Ensure another instance did not change either DB since the original snapshot.
        snapshot_db(state_path, job / 'state-recheck.sqlite')
        snapshot_db(history_path, job / 'history-recheck.sqlite')
        if sha(job / 'state-recheck.sqlite') != sha(job / 'state-before.sqlite') or sha(job / 'history-recheck.sqlite') != sha(job / 'history-before.sqlite'):
            raise VaultError('O destino mudou durante a preparação. Faça uma nova prévia.')
        (job / 'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
        try:
            for source_file, destination in files:
                if destination.exists():
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                temporary = destination.with_name(destination.name + '.vault-' + uuid.uuid4().hex + '.tmp')
                shutil.copy2(source_file, temporary)
                if sha(temporary) != sha(source_file):
                    raise VaultError('A cópia de um arquivo não passou na verificação.')
                os.replace(temporary, destination)
                installed_files.append(destination)
            self.guard()
            receipt['status'] = 'installing'
            (job / 'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
            snapshot_db(staged_history, history_path)
            snapshot_db(staged_state, state_path)
            receipt['status'] = 'complete'
            receipt['opening_in_codex_verified'] = False
            (job / 'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
        except BaseException:
            snapshot_db(job / 'history-before.sqlite', history_path)
            snapshot_db(job / 'state-before.sqlite', state_path)
            # Preserve new files outside active session folders so a native rescan cannot
            # accidentally import an operation that was rolled back.
            for path in installed_files:
                recovered = job / 'preserved-files' / path.relative_to(target)
                if not path.resolve().is_relative_to(target) or not recovered.resolve().is_relative_to(job.resolve()):
                    raise VaultError('Caminho de recuperação fora do destino esperado.')
                recovered.parent.mkdir(parents=True, exist_ok=True)
                if path.exists():
                    shutil.move(str(path), str(recovered))
            receipt['status'] = 'rolled_back'
            (job / 'receipt.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
            raise
        return {'restored': len(plan['incoming']), 'skipped': len(plan['skipped']), 'recovery': str(job), 'projects': projects_result,
                'message': ('Conversas, continuações e imagens restauradas. '
                            f'{len(links.changed)} endereços de arquivos atualizados e '
                            f'{len(links.unavailable)} endereços indisponíveis identificados.')}


def human_size(value):
    value = float(value)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if value < 1024 or unit == 'GB':
            return (('%d' if unit == 'B' else '%.1f') % value).replace('.', ',') + ' ' + unit
        value /= 1024
