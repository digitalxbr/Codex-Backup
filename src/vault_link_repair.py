"""Apply relocation to chats already restored, using their current session files."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import uuid

from vault_core import Catalog, ReadConnection, VaultError, app_data, normalized_path, rollout_id, sha, snapshot_db
from vault_links import RestoredLinks, project_destinations, rebase_history, stage_rollouts
from vault_projects import no_links


def repair_links(engine, manifest, target, project_base, progress):
    engine.guard()
    target = Path(target).resolve()
    origin = manifest.get('source_profile')
    if not origin or normalized_path(target) == normalized_path(origin):
        raise VaultError('Abra a cópia restaurada no usuário de destino para ajustar os links.')
    no_links(target)
    state_path = target / 'state_5.sqlite'
    history_path = target / 'thread_history_1.sqlite'
    for path in (state_path, history_path):
        no_links(path)
        if not path.is_file():
            raise VaultError('O perfil de destino não tem os bancos locais do Codex.')
    projects = project_destinations(manifest, project_base)
    # Only map attachments already present in this profile.
    media = {}
    for item in manifest['media']:
        path = target / 'attachments' / 'codex-vault' / Path(item['asset']).name
        if path.is_file() and path.resolve().is_relative_to(target) and sha(path) == item['sha256']:
            media[normalized_path(item['original'])] = path
    links = RestoredLinks(projects, media, origin, target)
    jobs = app_data() / 'link-repairs'
    for path in jobs.glob('*/receipt.json'):
        receipt = json.loads(path.read_text(encoding='utf-8'))
        if receipt.get('status') == 'installing' and normalized_path(receipt['target']) == normalized_path(target):
            raise VaultError('Há um ajuste interrompido. As cópias de recuperação estão em ' + str(path.parent))

    catalog = Catalog(target)
    catalog.scan(progress)
    ids = {chat['id'] for chat in manifest['chats']}
    chats = [chat for chat in catalog.chats if chat.id in ids]
    if not chats:
        raise VaultError('Nenhuma conversa deste backup foi localizada no perfil de destino.')
    if any(chat.warning for chat in chats):
        raise VaultError('Há uma conversa com histórico incompleto. Confira a leitura antes de ajustar os links.')
    paths = {path for chat in chats for path, _ in catalog.lineage(chat.canonical)}
    for path in paths:
        no_links(path)
        if not path.resolve().is_relative_to(target):
            raise VaultError('Uma sessão aponta para fora do perfil de destino.')
    originals = {path: sha(path) for path in paths}
    by_scope = {rollout_id(path): path for path in paths}
    job = jobs / uuid.uuid4().hex
    stage = job / 'staged'; stage.mkdir(parents=True)
    previous = job / 'before'; previous.mkdir()
    snapshot_db(state_path, previous / state_path.name)
    snapshot_db(history_path, previous / history_path.name)
    for path in (state_path, history_path):
        shutil.copyfile(previous / path.name, stage / path.name)
    staged, offsets = stage_rollouts(sorted(paths), stage, links, progress)
    replacements = [(by_scope[scope], path) for scope, path in staged.items() if path != by_scope[scope]]
    for path, _ in replacements:
        shutil.copyfile(path, previous / path.name)
        if sha(previous / path.name) != originals[path]:
            raise VaultError('O arquivo da conversa mudou durante a preparação.')

    cwd_count = 0
    with sqlite3.connect(stage / state_path.name, factory=ReadConnection) as db:
        for chat in chats:
            old = db.execute('SELECT cwd FROM threads WHERE id=?', (chat.id,)).fetchone()
            if old and links.cwd(old[0]) != old[0]:
                db.execute('UPDATE threads SET cwd=? WHERE id=?', (links.cwd(old[0]), chat.id))
                cwd_count += 1
    index_changes = 0
    with sqlite3.connect(stage / history_path.name, factory=ReadConnection) as db:
        db.row_factory = sqlite3.Row
        for table in ('thread_items', 'thread_realtime_items'):
            for scope in staged:
                rows = db.execute(f'SELECT rowid, item_json FROM {table} WHERE thread_id=?', (scope,)).fetchall()
                for row in rows:
                    item = json.loads(row['item_json'])
                    changed = json.loads(row['item_json'])
                    links.item(changed)
                    if changed != item:
                        db.execute(f'UPDATE {table} SET item_json=? WHERE rowid=?',
                                   (json.dumps(changed, ensure_ascii=False, separators=(',', ':')), row['rowid']))
                        index_changes += 1
        if replacements:
            rebase_history(db, offsets)
    if not replacements and not cwd_count and not index_changes:
        return {'message': 'Os chats deste backup já estão atualizados neste perfil.'}

    engine.guard()
    for path in (state_path, history_path):
        recheck = job / ('recheck-' + path.name)
        snapshot_db(path, recheck)
        if sha(recheck) != sha(previous / path.name):
            raise VaultError('Os bancos do Codex mudaram durante a preparação. Feche o Codex e tente novamente.')
    if any(sha(path) != digest for path, digest in originals.items()):
        raise VaultError('As sessões do Codex mudaram durante a preparação. Feche o Codex e tente novamente.')
    receipt = {'status': 'installing', 'target': str(target), 'sessions': [str(path) for path, _ in replacements]}

    def save(status):
        receipt['status'] = status
        (job / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')

    def install(source, destination):
        temporary = destination.with_name(destination.name + '.' + uuid.uuid4().hex + '.tmp')
        try:
            shutil.copyfile(source, temporary)
            os.replace(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)

    save('installing')
    applied = []
    try:
        for path, staged_file in replacements:
            install(staged_file, path)
            applied.append(path)
        snapshot_db(stage / history_path.name, history_path)
        snapshot_db(stage / state_path.name, state_path)
        save('complete')
    except BaseException:
        for path in applied:
            install(previous / path.name, path)
        snapshot_db(previous / history_path.name, history_path)
        snapshot_db(previous / state_path.name, state_path)
        save('rolled_back')
        raise
    return {'message': f'{len(links.changed)} endereços atualizados, {len(links.unavailable)} indisponíveis e '
                       f'{cwd_count} pastas de trabalho ajustadas. Abra o Codex novamente.', 'recovery': str(job)}
