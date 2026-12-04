"""Optional workspace files in a Codex Backup archive; original chat rollouts stay intact."""
import json
import os
from pathlib import Path, PureWindowsPath
import shutil
import stat
import uuid


def fail(message):
    from vault_core import VaultError
    raise VaultError(message)


def safe_relative(value):
    if not isinstance(value, str) or not value or '\\' in value or ':' in value:
        fail('Caminho de projeto inválido no backup.')
    parts = value.split('/')
    if any(not p or p in ('.', '..') or p.endswith((' ', '.')) or
           any(ord(c) < 32 or c in '<>"|?*' for c in p) or os.path.isreserved(p)
           for p in parts):
        fail('Nome de arquivo incompatível com o Windows no backup: ' + value)
    return Path(*parts)


def no_links(path):
    path = Path(path).absolute()
    for part in (path, *path.parents):
        if part.exists() or part.is_symlink():
            info = part.lstat()
            # The Cloud Files tags mark sync metadata, not a redirect to another path.
            tag = getattr(info, 'st_reparse_tag', 0)
            cloud_file = tag & 0xFFFF0FFF == 0x9000001A
            if stat.S_ISLNK(info.st_mode) or (getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT and not cloud_file):
                fail('Escolha um caminho sem atalhos, links ou junções: ' + str(part))


def collect_projects(folders, output, codex_home, progress):
    projects, files, roots = [], {}, []
    output = Path(output).resolve()
    for value in folders or []:
        root = Path(value).absolute()
        no_links(root)
        root = root.resolve()
        if not root.is_dir() or not root.name:
            fail('Pasta de projeto não encontrada: ' + str(root))
        safe_relative(root.name)
        if output.is_relative_to(root):
            fail('Salve o backup fora das pastas incluídas, para ele não incluir a si próprio.')
        if Path(codex_home).resolve().is_relative_to(root) or root.is_relative_to(Path(codex_home).resolve()):
            fail('A pasta .codex é tratada pelo backup de conversas. Selecione apenas pastas de trabalho.')
        if any(root.is_relative_to(previous) or previous.is_relative_to(root) for previous in roots):
            fail('As pastas escolhidas se sobrepõem. Inclua apenas a pasta principal.')
        if any(root.name.casefold() == previous.name.casefold() for previous in roots):
            fail('Escolha pastas com nomes distintos para restaurá-las no mesmo destino.')
        roots.append(root)
        project = {'id': str(uuid.uuid4()), 'source': str(root), 'name': root.name, 'directories': [], 'files': []}
        prefix = 'projects/' + project['id'] + '/'
        def walk_error(error):
            raise error
        for directory, subdirs, filenames in os.walk(root, followlinks=False, onerror=walk_error):
            current = Path(directory)
            no_links(current)
            for subdir in subdirs:
                child = current / subdir
                no_links(child)
                relative = child.relative_to(root).as_posix()
                safe_relative(relative)
                project['directories'].append(relative)
            for filename in filenames:
                path = current / filename
                no_links(path)
                if not path.is_file():
                    fail('Arquivo de projeto indisponível: ' + str(path))
                relative = path.relative_to(root).as_posix()
                safe_relative(relative)
                member = prefix + relative
                project['files'].append(member)
                files[member] = path
        progress('Incluindo %s · %s arquivos' % (root.name, len(project['files'])))
        projects.append(project)
    return projects, files


def validate_projects(manifest):
    from vault_core import UUID_RE
    entries = {entry['path'] for entry in manifest['files']}
    claimed, ids, names = set(), set(), set()
    for project in manifest.get('projects', []):
        if not UUID_RE.fullmatch(project['id']) or project['id'] in ids:
            fail('Identificador de pasta inválido no backup.')
        ids.add(project['id'])
        name = project['name']
        safe_relative(name)
        if '/' in name or name.casefold() in names or not isinstance(project['source'], str):
            fail('Nome de pasta duplicado ou inválido no backup.')
        names.add(name.casefold())
        prefix = 'projects/' + project['id'] + '/'
        paths = set()
        for directory in project['directories']:
            safe_relative(directory)
            if directory.casefold() in paths:
                fail('Caminhos duplicados no projeto.')
            paths.add(directory.casefold())
        for member in project['files']:
            if not member.startswith(prefix) or member not in entries or member in claimed:
                fail('Arquivo de projeto fora da pasta declarada no backup.')
            relative = member[len(prefix):]
            safe_relative(relative)
            if relative.casefold() in paths:
                fail('Nomes de arquivos de projeto em conflito no Windows.')
            paths.add(relative.casefold())
            claimed.add(member)
        file_paths = {member[len(prefix):].casefold() for member in project['files']}
        for value in paths:
            parents = value.split('/')[:-1]
            for n in range(1, len(parents) + 1):
                if '/'.join(parents[:n]) in file_paths:
                    fail('Um arquivo está sendo usado como pasta no backup.')
    if claimed != {path for path in entries if path.startswith('projects/')}:
        fail('Arquivos de projeto não correspondem às pastas declaradas.')


def project_plan(engine, backup, destination, progress=None):
    return inspect_project_destination(engine.verify_backup(backup, progress), destination)


def inspect_project_destination(manifest, destination, *, protected_profile=None):
    from vault_core import sha
    if not manifest.get('projects'):
        fail('Este backup contém apenas conversas e imagens. Crie um novo incluindo as pastas dos projetos.')
    base = Path(destination).absolute()
    no_links(base)
    base = base.resolve()
    if base.exists() and not base.is_dir():
        fail('O destino deve ser uma pasta.')
    files, directories, conflicts, identical, mapping, summaries = [], set(), [], 0, {}, []
    entries = {entry['path']: entry for entry in manifest['files']}
    for project in manifest['projects']:
        root = base / project['name']
        resolved = root.resolve()
        if not resolved.is_relative_to(base):
            fail('Uma pasta tentaria sair do destino.')
        if protected_profile is not None and (resolved.is_relative_to(protected_profile) or protected_profile.is_relative_to(resolved)):
            fail('Escolha uma pasta de projetos separada do perfil .codex.')
        mapping[project['source']] = str(root)
        project_dirs = [root] + [root / safe_relative(d) for d in project['directories']]
        for path in project_dirs:
            no_links(path)
            directories.add(path)
            if path.exists() and not path.is_dir():
                conflicts.append(str(path))
        prefix = 'projects/' + project['id'] + '/'
        new_count = same_count = 0
        for member in project['files']:
            target = root / safe_relative(member[len(prefix):])
            no_links(target)
            entry = entries[member]
            if target.exists():
                if not target.is_file() or sha(target) != entry['sha256']:
                    conflicts.append(str(target))
                else:
                    identical += 1; same_count += 1
            else:
                files.append({'member': member, 'target': target, 'sha256': entry['sha256'], 'bytes': entry['bytes']})
                new_count += 1
        summaries.append({'name': project['name'], 'source': project['source'], 'target': str(root),
                          'files': len(project['files']), 'new': new_count, 'identical': same_count})
    return {'manifest': manifest, 'destination': base, 'files': files,
            'directories': sorted(directories, key=lambda p: (len(p.parts), str(p))),
            'has_changes': bool(files or any(not directory.is_dir() for directory in directories)),
            'conflicts': conflicts, 'identical': identical, 'mapping': mapping, 'projects': summaries,
            'bytes': sum(item['bytes'] for item in files)}


def restore_projects(engine, backup, destination, progress=None):
    from vault_core import app_data, now, sha
    engine.guard()
    progress = progress or (lambda text: None)
    plan = project_plan(engine, backup, destination, progress)
    if plan['conflicts']:
        fail('Existem arquivos diferentes no destino. Escolha outra pasta. Primeiro conflito: ' + plan['conflicts'][0])
    base = plan['destination']
    journal = app_data() / 'project-restores'
    if journal.exists():
        for file in journal.glob('*/receipt.json'):
            previous = json.loads(file.read_text(encoding='utf-8'))
            if previous.get('status') == 'installing' and previous.get('destination') == str(base):
                fail('Há uma restauração de pastas interrompida. Confira o relatório: ' + str(file))
    job = journal / uuid.uuid4().hex
    job.mkdir(parents=True)
    receipt = {'status': 'prepared', 'created': now(), 'backup': str(backup), 'destination': str(base),
               'mapping': plan['mapping'], 'files': [], 'directories': []}
    def save():
        (job / 'receipt.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf-8')
    # Stage and verify before touching a destination file.
    import zipfile
    with zipfile.ZipFile(backup) as archive:
        for index, item in enumerate(plan['files']):
            progress('Preparando arquivo de projeto %s de %s' % (index + 1, len(plan['files'])))
            stage = job / 'staged' / str(index)
            stage.parent.mkdir(exist_ok=True)
            with archive.open(item['member']) as source, stage.open('wb') as target:
                shutil.copyfileobj(source, target)
            if sha(stage) != item['sha256']:
                fail('Um arquivo de projeto não passou na verificação.')
            item['stage'] = stage
    save()
    engine.guard()
    receipt['status'] = 'installing'; save()
    installed, created_dirs = [], []
    def make_directory(path):
        no_links(path)
        if path.is_dir():
            return
        if path.exists():
            fail('Um arquivo impede criar a pasta: ' + str(path))
        if path.parent != path:
            make_directory(path.parent)
        path.mkdir()
        created_dirs.append(path); receipt['directories'].append(str(path)); save()
    try:
        for directory in plan['directories']:
            make_directory(directory)
        for index, item in enumerate(plan['files']):
            target = item['target']
            no_links(target)
            make_directory(target.parent)
            if not target.resolve().is_relative_to(base):
                fail('Um arquivo tentaria sair da pasta escolhida.')
            progress('Restaurando arquivo de projeto %s de %s' % (index + 1, len(plan['files'])))
            # Exclusive creation guarantees that a file appearing after the preview is never overwritten.
            with target.open('xb') as writer:
                installed.append(target); receipt['files'].append(str(target)); save()
                with item['stage'].open('rb') as reader:
                    shutil.copyfileobj(reader, writer)
            if sha(target) != item['sha256']:
                fail('A cópia restaurada não passou na verificação.')
        receipt['status'] = 'complete'; save()
    except BaseException:
        for index, path in enumerate(reversed(installed)):
            if path.exists():
                recovered = job / 'preserved-files' / str(index)
                recovered.parent.mkdir(exist_ok=True)
                shutil.move(str(path), str(recovered))
        for directory in reversed(created_dirs):
            try:
                directory.rmdir()
            except OSError:
                pass
        receipt['status'] = 'rolled_back'; save()
        raise
    return {'restored_files': len(installed), 'identical': plan['identical'], 'mapping': plan['mapping'],
            'recovery': str(job), 'message': '%s arquivos restaurados; %s já eram idênticos. Nenhum arquivo existente foi substituído.' % (len(installed), plan['identical'])}


def remap_working_directory(value, mapping):
    from vault_core import normalized_path
    if not isinstance(value, str):
        return value
    original = PureWindowsPath(normalized_path(value))
    for source, target in sorted(mapping.items(), key=lambda pair: -len(pair[0])):
        try:
            relative = original.relative_to(PureWindowsPath(normalized_path(source)))
        except ValueError:
            continue
        candidate = Path(target).joinpath(*relative.parts)
        if candidate.is_dir():
            return str(candidate)
    return value
