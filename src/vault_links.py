"""Relocate local links in restored Codex messages and keep rollout offsets valid."""
from pathlib import Path, PureWindowsPath
from copy import deepcopy
import json
import re
import urllib.parse

from vault_core import VaultError, local_path, normalized_path, open_rollout, rollout_id


MARKDOWN_LINK = re.compile(r'(!?\[[^\]\r\n]*\]\()(<[^>\r\n]+>|(?:\\[()]|\([^()\r\n]*\)|[^()\r\n])*)(\))')
LINE_SUFFIX = re.compile(r'(:\d+(?::\d+)?|#(?:L\d[^\s]*|[^\\/#\s]*))$')


def project_destinations(manifest, base):
    from vault_projects import safe_relative

    base = Path(base).resolve()
    mapping = {}
    for project in manifest.get('projects', []):
        root = (base / safe_relative(project['name'])).resolve()
        if not root.is_relative_to(base) or not root.is_dir():
            raise VaultError('Restaure as pastas dos projetos primeiro ou indique onde já foram restauradas: ' + str(root))
        mapping[project['source']] = root
    return mapping


class RestoredLinks:
    def __init__(self, projects=None, media=None, source_profile=None, target_profile=None):
        self.projects = sorted(((self.windows_path(source), Path(target).resolve())
                                for source, target in (projects or {}).items()),
                               key=lambda pair: -len(pair[0].parts))
        self.media = media or {}
        self.destination_media = {normalized_path(target) for target in self.media.values()}
        origin = self.windows_path(source_profile) if source_profile else None
        # The parent of a standard .codex directory identifies private links from the old account.
        self.old_profile = (origin.parent if origin and origin.name.casefold() == '.codex'
                            and target_profile and origin != self.windows_path(target_profile) else None)
        self.changed = set()
        self.unavailable = set()

    @staticmethod
    def windows_path(value):
        return PureWindowsPath(str(local_path(value)))

    def resolve(self, value):
        original = self.windows_path(value)
        if not original.drive or not original.root:
            return None, False
        key = normalized_path(value)
        media = self.media.get(key)
        if media is not None:
            return Path(media), True  # The archive installs these alongside the sessions.
        for source, target in self.projects:
            if original.is_relative_to(source):
                relative = original.relative_to(source)
                try:
                    path = target.joinpath(*relative.parts).resolve()
                    if '..' not in relative.parts and path.is_relative_to(target) and path.exists():
                        return path, True
                except (OSError, ValueError):
                    pass
                return None, True
        if key in self.destination_media or any(original.is_relative_to(PureWindowsPath(target)) for _, target in self.projects):
            return None, False
        return None, bool(self.old_profile and original.is_relative_to(self.old_profile))

    def cwd(self, value):
        if not isinstance(value, str) or not value:
            return value
        original = self.windows_path(value)
        for source, target in self.projects:
            if original.is_relative_to(source):
                path, _ = self.resolve(value)
                if path and path.is_dir():
                    return str(path)
                if target.is_dir():
                    return str(target)
        return value

    def text(self, value):
        if not isinstance(value, str) or '](' not in value:
            return value

        def replace(match):
            raw = match[2].strip().removeprefix('<').removesuffix('>')
            raw = raw.replace(r'\(', '(').replace(r'\)', ')')
            if raw.lower().startswith('file:') and urllib.parse.urlsplit(raw).netloc.lower() not in ('', 'localhost'):
                return match[0]
            if not re.match(r'(?i)(?:file:|/?[a-z]:[/\\]|\\\\)', raw):
                return match[0]
            suffix = LINE_SUFFIX.search(raw)
            original = raw[:suffix.start()] if suffix else raw
            if re.match(r'^/[A-Za-z]:', original):
                original = original[1:]
            path, handled = self.resolve(original)
            if not handled:
                return match[0]
            if path is None:
                self.unavailable.add(normalized_path(original))
                return match[1].removeprefix('!')[:-1] + ' (arquivo indisponível no destino)'
            self.changed.add(normalized_path(original))
            if raw.lower().startswith('file:'):
                destination = path.as_uri()
            else:
                destination = urllib.parse.quote(path.as_posix(), safe='/:-_.~')
            return match[1] + '<' + destination + (suffix[0] if suffix else '') + '>' + match[3]

        # File paths in code examples are historical text, not links to open.
        chunks = re.split(r'(```[\s\S]*?```|~~~[\s\S]*?~~~|`[^`\r\n]*`)', value)
        for index in range(0, len(chunks), 2):
            chunks[index] = MARKDOWN_LINK.sub(replace, chunks[index])
        return ''.join(chunks)

    def message(self, value):
        if not isinstance(value, dict):
            return
        if isinstance(value.get('text'), str):
            value['text'] = self.text(value['text'])
        content = value.get('content')
        if isinstance(content, str):
            value['content'] = self.text(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and str(part.get('type', '')).replace('_', '').casefold() in ('text', 'inputtext', 'outputtext'):
                    self.message(part)

    def item(self, item):
        kind = str(item.get('type', '')).replace('_', '').casefold()
        if kind in ('agentmessage', 'usermessage') or (kind == 'message' and item.get('role') in ('user', 'assistant')):
            self.message(item)
        elif kind == 'filechange' and isinstance(item.get('changes'), dict):
            changes = {}
            for name, change in item['changes'].items():
                path, _ = self.resolve(name)
                changes[str(path) if path else name] = change
            if len(changes) == len(item['changes']):
                item['changes'] = changes

    def event(self, record):
        value = record.get('payload')
        if not isinstance(value, dict):
            return
        if record.get('type') in ('session_meta', 'turn_context') and 'cwd' in value:
            value['cwd'] = self.cwd(value['cwd'])
        if record.get('type') == 'response_item':
            self.item(value.get('item', value))
        if record.get('type') == 'event_msg':
            if isinstance(value.get('item'), dict):
                self.item(value['item'])
            if value.get('type') in ('user_message', 'agent_message') and 'message' in value:
                value['message'] = self.text(value['message'])
            if 'last_agent_message' in value:
                value['last_agent_message'] = self.text(value['last_agent_message'])


def stage_rollouts(paths, folder, links, progress):
    """Stage restored copies, using uncompressed offsets even for .jsonl.zst."""
    from compression import zstd

    sources = {rollout_id(path): path for path in paths}
    staged, offsets, visiting = {}, {}, set()

    def stage(scope):
        if scope in staged:
            return
        if not scope or scope not in sources or scope in visiting:
            raise VaultError('A continuação referencia um arquivo inicial ausente ou inválido.')
        visiting.add(scope)
        path = sources[scope]
        destination = folder / path.name
        progress('Ajustando caminhos em ' + path.name)
        with open_rollout(path) as reader:
            first = reader.readline()
            base = json.loads(first).get('payload', {}).get('history_base')
        if base:
            ancestor = base['thread_id'].lower()
            stage(ancestor)
            if base['end_byte_offset'] not in offsets[ancestor]:
                raise VaultError('O índice da continuação aponta para fora dos registros do arquivo inicial.')
        old_offset = new_offset = 0
        index = {}
        rewritten = False
        writer = zstd.open(destination, 'wb') if path.name.endswith('.zst') else destination.open('wb')
        with open_rollout(path) as reader, writer:
            for raw in reader:
                index[old_offset] = new_offset
                record = json.loads(raw)
                # Keep byte-for-byte data when nothing in a record is relocated.
                relevant = record.get('type') in ('session_meta', 'turn_context', 'response_item', 'event_msg')
                output = raw
                if relevant:
                    payload = record.get('payload', {})
                    may_change = (b'](' in raw or b'"cwd"' in raw or b'"changes"' in raw
                                  or (old_offset == 0 and base))
                    if may_change:
                        before = deepcopy(payload)
                        links.event(record)
                        if old_offset == 0 and base:
                            payload['history_base']['end_byte_offset'] = offsets[ancestor][base['end_byte_offset']]
                        if payload != before:
                            output = json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode('utf-8') + b'\n'
                            rewritten = True
                writer.write(output)
                old_offset += len(raw)
                new_offset += len(output)
        index[old_offset] = new_offset
        offsets[scope] = index
        if not rewritten:
            destination.unlink()
        staged[scope] = destination if rewritten else path
        visiting.remove(scope)

    for scope in sources:
        stage(scope)
    return staged, offsets


def rebase_history(conn, offsets):
    for scope, index in offsets.items():
        for table, columns in (('thread_turns', ('rollout_byte_offset', 'rollout_end_byte_offset')),
                               ('thread_history_projection_state', ('next_rollout_byte_offset',))):
            for column in columns:
                values = conn.execute(f'SELECT DISTINCT {column} FROM {table} WHERE thread_id=? AND {column} IS NOT NULL', (scope,))
                if any(row[0] not in index for row in values):
                    raise VaultError('O histórico possui um offset fora dos registros da conversa.')
                conn.create_function('vault_rebase_offset', 1, index.get)
                conn.execute(f'UPDATE {table} SET {column}=vault_rebase_offset({column}) WHERE thread_id=? AND {column} IS NOT NULL', (scope,))
    conn.create_function('vault_rebase_offset', 1, None)
