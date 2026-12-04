"""Repair only native thread cwd fields, preserving every conversation event."""
import json
from pathlib import Path, PureWindowsPath
import sqlite3
import uuid

from vault_projects import no_links, safe_relative
from vault_core import VaultError, app_data, normalized_path, snapshot_db, now, connect_readonly


def workspace_plan(manifest, target, project_base):
    target = Path(target).resolve()
    if normalized_path(target) == normalized_path(manifest.get('source_profile', '')):
        raise VaultError('Este é o perfil de origem. Execute o ajuste no usuário de destino; o perfil Servico deve ser preservado.')
    no_links(target)
    base = Path(project_base).resolve(); no_links(base)
    if not manifest.get('projects'):
        raise VaultError('Este backup não declara as pastas dos projetos.')
    state = target / 'state_5.sqlite'
    if not state.is_file():
        raise VaultError('O banco do usuário de destino não foi encontrado.')
    roots = []
    for project in manifest['projects']:
        relative = safe_relative(project['name'])
        if len(relative.parts) != 1:
            raise VaultError('Nome de projeto inválido.')
        root = base / relative
        no_links(root)
        roots.append((PureWindowsPath(normalized_path(project['source'])), root.resolve()))
    rows = []
    with connect_readonly(state) as db:
        for chat in manifest['chats']:
            row = db.execute('SELECT cwd FROM threads WHERE id=?', (chat['id'],)).fetchone()
            if row is None:
                continue
            before = row['cwd'] or ''
            item = {'id': chat['id'], 'title': chat['title'], 'before': before, 'after': None, 'root': None,
                    'status': 'Fora das pastas declaradas'}
            for original, root in sorted(roots, key=lambda pair: -len(str(pair[0]))):
                try:
                    suffix = PureWindowsPath(normalized_path(before)).relative_to(original)
                except ValueError:
                    if PureWindowsPath(normalized_path(before)).is_relative_to(PureWindowsPath(normalized_path(root))):
                        item.update(root=str(root), status='Já aponta para o destino')
                        break
                    continue
                candidate = root.joinpath(*suffix.parts).resolve()
                item['root'] = str(root)
                if not candidate.is_relative_to(root):
                    item['status'] = 'Caminho fora do projeto; escolha outra pasta'
                elif not root.is_dir() or not candidate.is_dir():
                    item['status'] = 'Pasta não encontrada; escolha uma pasta existente'
                else:
                    no_links(candidate)
                    item.update(after=str(candidate), status='Pronto para ajustar')
                break
            rows.append(item)
    return {'target': str(target), 'project_base': str(base), 'rows': rows}


def validate_choice(row, path):
    if not row.get('root'):
        raise VaultError('Essa conversa não pertence a uma das pastas declaradas no backup.')
    candidate = Path(path).absolute(); no_links(candidate); candidate = candidate.resolve()
    root = Path(row['root']).resolve()
    if not candidate.is_dir() or not candidate.is_relative_to(root):
        raise VaultError('Escolha uma pasta existente dentro de ' + str(root))
    return str(candidate)


def repair_workspaces(engine, manifest, target, project_base, selections):
    engine.guard()
    plan = workspace_plan(manifest, target, project_base)
    indexed = {row['id']: row for row in plan['rows']}
    changes = []
    for choice in selections:
        row = indexed.get(choice['id'])
        if row is None or row['before'] != choice['before']:
            raise VaultError('A pasta de uma conversa mudou. Abra uma nova prévia.')
        after = validate_choice(row, choice['after'])
        if normalized_path(after) != normalized_path(row['before']):
            changes.append(dict(row, after=after))
    if len({c['id'] for c in changes}) != len(changes):
        raise VaultError('Conversa repetida no ajuste.')
    if not changes:
        return {'changed': 0, 'message': 'Nenhuma pasta de trabalho precisou ser alterada.'}
    job = app_data() / 'cwd-repairs' / uuid.uuid4().hex; job.mkdir(parents=True)
    state = Path(plan['target']) / 'state_5.sqlite'
    snapshot_db(state, job / 'state-before.sqlite')
    receipt = {'status': 'prepared', 'created': now(), 'target': plan['target'], 'changes': changes}
    def save():
        (job / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    save(); engine.guard()
    db = sqlite3.connect(state, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute('BEGIN IMMEDIATE')
        before = {r['id']: dict(r) for r in db.execute('SELECT * FROM threads')}
        for change in changes:
            current = before.get(change['id'])
            if not current or (current['cwd'] or '') != change['before']:
                raise VaultError('O cadastro mudou durante a preparação. Nenhuma mudança foi aplicada.')
            validate_choice(change, change['after'])
            db.execute('UPDATE threads SET cwd=? WHERE id=? AND cwd IS ?',
                       (change['after'], change['id'], current['cwd']))
        after = {r['id']: dict(r) for r in db.execute('SELECT * FROM threads')}
        expected = {key: dict(value) for key, value in before.items()}
        for change in changes:
            expected[change['id']]['cwd'] = change['after']
        if expected != after:
            raise VaultError('O teste encontrou uma alteração fora das pastas de trabalho. Operação cancelada.')
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise VaultError('O banco não passou na verificação de integridade.')
        receipt['status'] = 'applying'; save()
        db.commit()
    except BaseException:
        db.rollback(); receipt['status'] = 'rolled_back'; save(); raise
    finally:
        db.close()
    receipt['status'] = 'complete'; save()
    return {'changed': len(changes), 'recovery': str(job),
            'message': '%s pastas de trabalho ajustadas. Mensagens, continuações e imagens foram preservadas. Reabra o Codex.' % len(changes)}
