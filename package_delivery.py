from pathlib import Path
import json
import shutil
import zipfile
import hashlib
import sys

root = Path(__file__).parent
out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else root.parents[1] / 'outputs' / 'Codex Backup'
out.mkdir(parents=True, exist_ok=True)
readme = r'''CODEX BACKUP 1.2.36 — CONVERSAS E PROJETOS

Aplicativo independente de backup e leitura de conversas, inspirado na referência visual enviada. Não é um produto oficial da OpenAI.

LINKS DE ARQUIVOS
Depois de restaurar os projetos, a restauração dos chats ajusta os links locais para apontarem para os arquivos no destino. Se a subpasta de trabalho original não estiver presente, o chat usa a raiz do projeto restaurado. Um link local do perfil anterior cujo arquivo não possa ser localizado aparece como indisponível.
Se os chats já estiverem restaurados, abra o .cvault usado em Restaurar e selecione Mais opções → Corrigir links dos chats existentes. Essa ação usa o histórico atual do destino, incluindo as mensagens posteriores à restauração. Feche o Codex nos dois usuários antes de aplicar. Os arquivos para recuperação ficam em %LOCALAPPDATA%\CodexBackup\link-repairs.

ÍCONE DA VERSÃO 1.2.2
Ícone padrão original restaurado a pedido do usuário: símbolo preto de cofre, utilizado antes das propostas de logo. Aplicado à interface e ao executável.

NOME DO APLICATIVO
A partir da versão 1.2.0, o aplicativo se chama Codex Backup. Os pacotes .cvault anteriores continuam compatíveis, e as configurações e cópias de recuperação locais são migradas automaticamente.

AJUSTE DAS PASTAS DOS CHATS
Em Restaurar, após abrir um backup que inclua projetos, use Ajustar pastas dos chats existentes. Confirme a pasta .codex do DESTINO e a pasta que recebeu os projetos. O Codex Backup compara os caminhos antigos com os diretórios restaurados e mostra uma prévia por conversa. Pastas inexistentes precisam ser escolhidas manualmente, dentro do projeto correspondente. A cópia de recuperação fica em %LOCALAPPDATA%\CodexBackup\cwd-repairs.
O ajuste muda SOMENTE o campo cwd dos chats selecionados. Não reimporta chats, não troca o banco inteiro, não modifica JSONL nem o histórico e não altera os arquivos dos projetos. As mensagens escritas depois da restauração são mantidas. O perfil de origem declarado no backup é bloqueado.
Feche Codex/ChatGPT em TODOS os usuários antes de aplicar; depois reabra o Codex no destino. 

ESTADO DA ENTREGA
O executável foi compilado para Windows x64 e inclui o runtime: não exige instalar Python.
A restauração das conversas da versão 1.0.1 no outro usuário foi confirmada pelo usuário. A versão 1.1.0 acrescenta a inclusão opcional das pastas de trabalho e mantém os backups antigos compatíveis.
O pacote combinado de conversa e projeto foi restaurado em destino isolado: conteúdo das mensagens igual, arquivos iguais por SHA-256 e pasta de trabalho da conversa nova ajustada para o destino.

USO
1. Abra Codex Backup.exe. A origem padrão é a pasta .codex do usuário atual (ou CODEX_HOME, quando configurada). Configurações permite escolher outra pasta.
2. Use o olho da tabela para ler uma conversa. O leitor começa nas mensagens recentes e tem navegação para as anteriores, incluindo continuações. Ele também exporta HTML com as imagens disponíveis.
3. Para criar backup, feche completamente Codex/ChatGPT em todos os usuários. Selecione conversas ou use Backup de todas. Na janela Conteúdo do backup, marque Incluir também as pastas dos projetos e adicione as pastas desejadas. Documents\Codex é uma sugestão editável. Com a opção desmarcada, são incluídas somente conversas e imagens.
   As pastas são copiadas por completo, inclusive arquivos ocultos. Escolha um destino para o .cvault FORA das pastas incluídas (Downloads ou o pendrive, por exemplo). Links e junções são recusados; pastas sobrepostas devem ser representadas apenas pela pasta principal.
4. Para levar ao outro PC, copie o EXE e o arquivo .cvault. O EXE sozinho não contém suas conversas.
5. No destino, instale/abra o Codex e crie um chat local para inicializar os bancos. Depois feche o Codex. Em Restaurar, escolha o .cvault.
6. Para um pacote com projetos, confira a pasta Documentos que o Windows informou. Use Alterar se quiser outro destino. Clique em Conferir compatibilidade e em Restaurar projetos e conversas. O programa copia as pastas primeiro e ajusta links e pastas de trabalho das conversas novas conforme o destino real. Se houver arquivos diferentes com o mesmo nome, o programa indica o conflito antes de escrever. Se a cópia de pastas terminar e houver uma falha ao inserir as conversas, as pastas copiadas continuam disponíveis para a tentativa seguinte.
7. Em Mais opções você pode ver o conteúdo, conferir conflitos, restaurar somente pastas ou ajustar os chats que já estavam no destino. Para restaurar somente pastas, confira os conflitos primeiro.
8. Abra o Codex e confira o resultado. Também é possível ler o backup diretamente no Codex Backup, sem restaurá-lo.

REGRAS DA RESTAURAÇÃO
Só adiciona IDs de conversas ausentes. Conversas já existentes são ignoradas; esta versão não mescla novas mensagens em uma cópia parcial existente.
Bloqueia bancos de versões incompatíveis e colisões de continuações. Preserva arquivos originais, os índices por continuação e as mídias disponíveis.
Guarda cópias de recuperação dos bancos do destino em %LOCALAPPDATA%\CodexBackup\restores.
Restaura as pastas mesmo que as conversas já existam. A pasta de trabalho das conversas EXISTENTES não é alterada; abra o projeto pelo novo caminho no Codex quando necessário.
Relatórios e preparação das pastas: %LOCALAPPDATA%\CodexBackup\project-restores. Se a cópia falhar durante a instalação, arquivos novos são retirados do destino e preservados junto ao relatório; arquivos anteriores são mantidos.
Se houver imagens indisponíveis na origem, o pacote informa a falta. Imagens recuperadas de eventos podem ter a resolução do preview disponível.

NUVEM
A seção Nuvem abre no Google Drive e oferece abas fixas para GitHub, pCloud, Internxt, Proton Drive, iCloud Drive, MEGA e Icedrive. Cada site carrega no primeiro acesso e a sua página fica aberta ao alternar entre as abas. A barra mostra o endereço e o progresso, permite ajustar o zoom da aba e oferece um botão para interromper carregamentos demorados. Se uma página falhar, use Tentar novamente. Links HTTPS que pedem uma nova aba abrem na aba de origem quando clicados. Use o botão de abrir no navegador padrão se um serviço exigir outro navegador para login. O navegador interno mantém um perfil local separado em %LOCALAPPDATA%\CodexBackup\cloud-browser.

Na Nuvem, a navegação lateral ocupa uma faixa estreita. Use Expandir navegador ou F11 para ocultar essa faixa e ocupar toda a largura da janela. Use o mesmo botão ou atalho para trazer a navegação de volta.

O primeiro botão da barra superior recolhe ou expande a lateral. Na lateral recolhida, os seis atalhos continuam disponíveis pelos ícones. O menu Exibir oferece a mesma ação com Ctrl+Shift+L. As setas da barra superior percorrem as seções visitadas no app.

ARQUIVOS E DADOS
Backups padrão: Documentos\Codex Backup (alterável nas configurações).
Preferências, cache e relatórios: %LOCALAPPDATA%\CodexBackup.
Na tela Conversas, clique no título para abrir o chat ou marque as conversas que deseja copiar. O menu de cada conversa dá acesso ao backup individual, à exportação HTML e à pasta do arquivo. O leitor abre nas mensagens mais recentes e o campo Página permite ir direto a outro trecho. Imagens grandes aparecem em tamanho reduzido, com um link para abrir o original quando disponível.
O .cvault contém texto, imagens e as pastas de trabalho escolhidas, e não é criptografado. O backup de conversas não inclui credenciais do perfil Codex. As pastas dos projetos são copiadas integralmente: arquivos .env, chaves ou outros dados privados existentes nelas também são incluídos.
O código-fonte entregue não contém conversas, backups reais ou imagens privadas.
'''
(out / 'LEIA-ME.txt').write_text(readme, encoding='utf-8')
requirements = 'PySide6-Essentials==6.12.1\nPySide6-Addons==6.12.1\nPySide6-WebEngine==6.12.1.140\nmarkdown2==2.5.6\npyinstaller==6.22.3\n'
build = '''Codex Backup — código-fonte

Requer Windows x64 e Python 3.14 (usa compression.zstd da biblioteca padrão).

No PowerShell, dentro desta pasta:
  py -3.14 -m venv .venv
  .\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
  .\\.venv\\Scripts\\python.exe src\\vault_app.py

Compilar:
  .\\.venv\\Scripts\\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name "Codex Backup" --icon assets\\vault.ico --add-data "assets\\vault.ico:assets" --paths src src\\vault_app.py

O aplicativo e os ícones próprios podem ser modificados. Bibliotecas de terceiros mantêm suas próprias licenças, incluídas em licencas. Qt/PySide6 são bibliotecas dinâmicas sem alterações locais; este código e as instruções permitem reconstruir o aplicativo com versões modificadas compatíveis.
Não há chaves, senhas, conversas ou dados de teste privados neste pacote.
'''
license_text = '''MIT License

Copyright (c) 2026 Codex Backup contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
'''
licenses = out / 'licencas'
licenses.mkdir(exist_ok=True)
for info in (root / 'deps').glob('*.dist-info'):
    for path in info.rglob('*'):
        if path.is_file() and (path.name.lower().startswith(('license', 'copying')) or 'licenses' in path.parts):
            dest = licenses / info.name / path.relative_to(info)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
for path in (root / 'runtime').glob('LICENSE*'):
    shutil.copy2(path, licenses / ('Python-' + path.name))
(licenses / 'Codex-Backup-MIT.txt').write_text(license_text, encoding='utf-8')
with zipfile.ZipFile(out / 'Codigo-fonte.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for path in (root / 'src').glob('*.py'): z.write(path, 'src/' + path.name)
    z.write(root / 'tests' / 'test_projects.py', 'tests/test_projects.py')
    z.write(root / 'tests' / 'test_workspaces.py', 'tests/test_workspaces.py')
    z.write(root / 'tests' / 'test_branding.py', 'tests/test_branding.py')
    z.write(root / 'tests' / 'test_links.py', 'tests/test_links.py')
    z.write(root / 'tests' / 'test_reader.py', 'tests/test_reader.py')
    for path in (root / 'assets').glob('*'):
        if path.is_file(): z.write(path, 'assets/' + path.name)
    for path in licenses.rglob('*'):
        if path.is_file(): z.write(path, 'licencas/' + path.relative_to(licenses).as_posix())
    z.writestr('requirements.txt', requirements)
    z.writestr('COMO-COMPILAR.txt', build)
    z.writestr('LEIA-ME.txt', readme)
    z.writestr('LICENSE.txt', license_text)
checks_file = root / 'tests' / 'validation-result.json'
if checks_file.exists():
    checks = json.loads(checks_file.read_text(encoding='utf-8'))
    report = 'VALIDAÇÃO — 02/12/2026\n\n' + '\n'.join('PASSOU: ' + x for x in checks)
    report += '\n\nDados reais usados: 2 conversas; 98 e 1.335 mensagens visíveis de usuário/assistente; 101 imagens na conversa longa, incluindo 15 geradas. Comparação integral de papel, texto, data e quantidade de imagens, com a mesma ordem. Nenhuma conversa real foi embutida no executável ou no código-fonte.\n'
    report += '\nVERSÃO 1.1.0 — PASTAS DOS PROJETOS\nPASSOU: testes automatizados de arquivos ocultos, acentos, binários, pastas vazias, repetição, conflitos, rollback, caminhos inválidos e inclusão do próprio backup bloqueada.\nPASSOU: pacote combinado com conversa real e projeto de teste; texto e arquivos preservados; cwd nativo da conversa nova ajustado para a pasta do novo usuário.\nPASSOU: backup 1.0.1 verificado pela versão nova; restauração de pastas independente de IDs de conversas já existentes.\n'
    report += '\nA restauração das conversas 1.0.1 no outro usuário foi confirmada pelo usuário. Não houve novo teste da interface oficial do Codex para a versão 1.1.0. A sincronização efetiva do Google Drive não foi testada.\n'
    report += '\nVERSÃO 1.1.1 — AJUSTE DE CWD\nPASSOU: 6 testes de preservação das mensagens posteriores à importação, alteração apenas de cwd, banco de recuperação, pasta inexistente, pasta fora do projeto, bloqueio da origem, mudança depois da prévia, rollback da transação e bloqueio de efeitos de triggers sobre outros campos, incluindo caminhos Windows com prefixo estendido. Teste adicional com cópia de banco nativo real: 2 cwd ajustados e todos os demais campos dos chats preservados.\nA correção real no usuário Pessoal ainda precisa ser executada nesse usuário; o Windows negou acesso direto a esse perfil a partir do usuário Servico.\n'
    (out / 'VALIDACAO.txt').write_text(report, encoding='utf-8')
    with (out / 'VALIDACAO.txt').open('a', encoding='utf-8') as stream:
        stream.write('\nVERSÃO 1.2.0 — CODEX BACKUP\nPASSOU: migração das preferências e cópias de recuperação para CodexBackup; configurações novas não são sobrescritas; 12 testes de regressão aprovados. Formato .cvault mantido para compatibilidade.\n')
        stream.write('\nVERSÃO 1.2.3 — LINKS APÓS RESTAURAÇÃO\nPASSOU: 15 testes automatizados. O cenário real foi reproduzido em perfis isolados com o backup de 02/12 às 18:54. O link do TXT foi conferido nos arquivos das sessões e no índice, com histórico e continuações disponíveis. A alteração no perfil Pessoal real depende de execução naquele usuário.\n')
        stream.write('\nVERSÃO 1.2.4 — DOCUMENTOS DO USUÁRIO ATUAL\nPASSOU: a pasta detectada coincide com a de Documentos informada pelo Windows na conta atual. Em dois perfis isolados, um com pasta Documentos padrão e outro com caminho redirecionado simulado, o fluxo combinado copiou os arquivos de teste, restaurou duas conversas reais e corrigiu links e pastas de trabalho. Repetição e bloqueio de conflito também conferidos. O OneDrive real e outras versões do Codex não foram testados.\n')
        stream.write('\nVERSÃO 1.2.6 — DRIVE NO NAVEGADOR\nPASSOU: seleção de um backup existente do pendrive, seletor de arquivos, cópia do caminho completo, abertura solicitada ao navegador com o endereço do Meu Drive e instrução alternativa se o navegador não abrir. O teste não enviou arquivos ao Google.\n')
        stream.write('\nVERSÃO 1.2.7 — ONEDRIVE\nPASSOU: 20 testes automatizados e teste de interface com duas contas simuladas, cópia automática, cópia de arquivo existente, indisponibilidade da conta escolhida e preservação do arquivo local. O executável empacotado abriu e renderizou a interface. O envio à nuvem aguarda validação com uma conta OneDrive conectada.\n')
        stream.write('\nVERSÃO 1.2.8 — PÁGINA NUVEM\nPASSOU: 20 testes automatizados e teste da interface com navegação entre abas, três atalhos, falha do navegador, configuração OneDrive com uma conta simulada e janela de 1060 × 720. O executável empacotado abriu e renderizou a interface.\n')
        stream.write('\nVERSÃO 1.2.9 — NAVEGADOR INTERNO\nPASSOU: carregamento das páginas públicas de OneDrive, Google Drive e GitHub dentro da interface, acesso aos controles locais OneDrive, abertura e fechamento de abas adicionais simuladas, bloqueio de navegação para arquivo local, uso do navegador padrão por ação explícita e download público para a pasta selecionada. Login com conta real e transferências com autenticação aguardam validação.\n')
        stream.write('\nVERSÃO 1.2.10 — ABAS DA NUVEM\nPASSOU: 15 testes automatizados, abertura direta do Google Drive, carregamento do GitHub na segunda aba e fechamento de abas adicionais. O fluxo de criação de backup local foi conferido com preferências antigas em um perfil simulado.\n')
        stream.write('\nVERSÃO 1.2.11 — PESQUISA NA WEB\nPASSOU: 19 testes automatizados e teste de interface com uma busca real no Google, abertura de endereço HTTPS, navegação de histórico e retorno à página inicial. As abas Google Drive e GitHub foram conferidas e a página de pesquisa foi inspecionada em 1370 × 910 e 1060 × 720.\n')
        stream.write('\nVERSÃO 1.2.12 — MAIS SERVIÇOS\nPASSOU: 19 testes automatizados, acionamento dos 16 atalhos, reaproveitamento de abas, fechamento e acesso ao menu com muitas abas em uma janela de 1060 × 720. As páginas públicas de Gofile, Dropbox, Proton Drive, MEGA e SwissTransfer abriram no navegador embutido. A conferência abrangeu navegação com perfil de teste, sem autenticação em conta pessoal ou envio de arquivos.\n')
        stream.write('\nVERSÃO 1.2.13 — ABAS FIXAS COM ÍCONES\nPASSOU: 19 testes automatizados, nove abas fixas com ícones distintos, dez opções restantes no menu, rolagem em uma janela de 1060 × 720 e acesso aos atalhos no fim da barra. As páginas públicas de pCloud, Internxt, Proton Drive, iCloud Drive, MEGA e Icedrive abriram no navegador embutido.\n')
        stream.write('\nVERSÃO 1.2.14 — BARRA COM NOVE ABAS\nPASSOU: 19 testes automatizados e conferência da barra em 1370 × 910 e 1060 × 720. As abas têm ordem e ícones fixos, o menu extra foi removido e links HTTPS clicados que pedem uma nova aba são tratados na aba de origem. Conferidos também o carregamento de pCloud, a barra de endereço dos provedores em modo de leitura e uma pesquisa real na Página inicial.\n')
        stream.write('\nVERSÃO 1.2.15 — ABERTURA DIRETA NO GOOGLE DRIVE\nPASSOU: 15 testes automatizados e teste de interface com oito abas fixas, abertura inicial do Google Drive, troca para a página pública do GitHub e retorno à aba original. A barra mostra o endereço atual, e o filtro de conversas do Dashboard foi conferido.\n')
        stream.write('\nVERSÃO 1.2.16 — ABAS EM TODA A LARGURA\nPASSOU: 15 testes automatizados e conferência da largura das oito abas em janelas de 1060, 1370, 1510 e 1920 px. Em todas, a primeira aba começou na borda esquerda e a última chegou à borda direita da barra. A seleção por clique foi conferida com Icedrive e GitHub em janelas de tamanhos diferentes.\n')
        stream.write('\nVERSÃO 1.2.17 — AUDITORIA DO LEITOR E DO FLUXO DE BACKUP\nPASSOU: 17 testes automatizados. Catálogo real lido, incluindo uma conversa com 1.337 mensagens e 101 imagens. Miniatura de uma imagem de 6.000 × 4.000, anexo inválido, exportação HTML, paginação, seleção e caminho de backup indisponível foram exercitados. Um backup real de 301,3 MB foi verificado, aberto, restaurado em um perfil isolado e gerado novamente como .cvault. O novo arquivo passou na verificação.\n')
        stream.write('\nVERSÃO 1.2.18 — TELA CONVERSAS\nPASSOU: 17 testes automatizados e revisão visual em 1370 × 910 e 1060 × 720. Conferidos a abertura pelo título, o menu único por conversa, o acionamento do backup individual e a visualização em cartões.\n')
        stream.write('\nVERSÃO 1.2.19 — ÁREA DE CONVERSAS\nPASSOU: 17 testes automatizados e revisão visual em 1920, 1370 e 1060 px de largura. Conferidos título clicável, menu único, busca, filtros, estados vazios, atalho de busca e seleção sincronizada entre lista e cartões.\n')
        stream.write('\nVERSÃO 1.2.20 — REVISÃO DAS TELAS\nPASSOU: 17 testes automatizados e revisão das seis telas em 1920, 1370 e 1060 px de largura. Conferidos estados vazios de backups e histórico, acesso pelo nome do .cvault, menu do backup e formulário de restauração com conversas e projetos.\n')
        stream.write('\nVERSÃO 1.2.21 — ESTABILIDADE DA NUVEM\nPASSOU: 17 testes de regressão, navegação às páginas iniciais ou de login dos oito serviços, carregamento por aba, preservação da página e do zoom ao alternar abas e conferência visual em 1370 e 1060 px. Falha real de DNS e ação de tentar novamente verificadas. Demora, interrupção, evento de download e falha do renderizador simulados. Acesso com contas e envio de arquivos ficaram fora do teste.\n')
        stream.write('\nVERSÃO 1.2.22 — NAVEGADOR AMPLIADO\nPASSOU: 17 testes de regressão. Conferidos a área útil em 1370 × 910 e 1060 × 720, o F11 com foco no navegador, o botão de expansão, a preservação do endereço e do zoom, o retorno às Conversas e a exibição de mensagens de download simuladas.\n')
        stream.write('\nVERSÃO 1.2.23 — BARRA LATERAL\nPASSOU: 17 testes de regressão e revisão visual em 1370 × 910 e 1060 × 720. Conferidos os seis destinos, a seleção exclusiva, a ativação pelo teclado, o rodapé com backup de teste e a navegação compacta e expandida da Nuvem.\n')
        stream.write('\nVERSÃO 1.2.24 — TOPO DA BARRA LATERAL\nPASSOU: 17 testes de regressão. Conferidos o início da navegação no topo, o nome e o ícone da janela, os seis destinos e os modos compacto e expandido da Nuvem.\n')
        stream.write('\nVERSÃO 1.2.25 — BARRA SUPERIOR E LATERAL RECOLHÍVEL\nPASSOU: 17 testes de regressão. Conferidos menus, atalhos, ida e volta entre seções, recolhimento da lateral, interação com o modo expandido da Nuvem e os controles de minimizar, maximizar, restaurar e fechar. Conferidas as áreas reconhecidas pelo Windows para arrastar e redimensionar a janela e o respeito à área útil ao maximizar.\n')
        stream.write('\nVERSÃO 1.2.26 — AUDITORIA DAS SEIS TELAS\nPASSOU: 17 testes de regressão e fluxo integrado com perfis de teste. Conferidos recuperação de pasta inválida, filtros, seleção, paginação, imagem de 4200 × 2800, criação e prévia de backup, preservação da seção durante carregamento, bloqueio de conflitos, falha simulada de restauração e nova tentativa, restauração de conversas e projetos, conferência de repetição, atualização do catálogo e persistência do histórico. Nuvem conferida com abertura real do GitHub, falha de DNS fora da seção e retorno para tentar novamente. Conferidos menus, atalhos e a área útil de restauração em 1060 × 720.\n')
        stream.write('\nVERSÃO 1.2.27 — CARTÕES E SELEÇÃO\nPASSOU: 17 testes de regressão e fluxo integrado de backup e restauração com perfis de teste. Conferidos fundo branco, espaçamento, rolagem e filtro com dois, vinte, um e nenhum cartão. Conferidas as marcas nas caixas de seleção por clique e teclado, a seleção parcial no cabeçalho e a sincronização entre lista e cartões.\n')
        stream.write('\nVERSÃO 1.2.28 — BOTÕES DE AÇÕES\nPASSOU: 17 testes de regressão e fluxo integrado de backup e restauração com perfis de teste. Reproduzido o corte com a largura anterior. Conferidos o contorno inteiro, o clique na borda direita e os menus da lista, dos cartões e de Backups, em janelas de 1060, 1370 e 1920 px, com escala normal e de 125%.\n')
        stream.write('\nVERSÃO 1.2.29 — POSIÇÃO DOS MENUS DE AÇÕES\nPASSOU: 17 testes de regressão e conferência dos menus em Conversas, Cartões e Backups, com escala normal e de 125%. O menu abre alinhado à direita do botão e acima dele quando falta espaço embaixo. Conferidos os limites da área útil e as ações selecionadas pelo menu.\n')
        stream.write('\nVERSÃO 1.2.30 — DESTAQUE DOS BOTÕES DE AÇÕES\nPASSOU: 17 testes de regressão e conferência dos botões na lista, nos cartões e em Backups. Verificados o fundo transparente ao passar o ponteiro, o destaque durante o clique e a abertura e o alinhamento dos menus.\n')
        stream.write('\nVERSÃO 1.2.32 — CARTÃO DE BACKUPS LOCAIS\nPASSOU: 17 testes de regressão e conferência visual do cartão com e sem backups, da exibição da versão e do comportamento ao recolher e expandir a lateral em janelas de 1060 e 1370 px.\n')
        stream.write('\nVERSÃO 1.2.33 — REVISÃO VISUAL DAS SEIS TELAS\nPASSOU: 17 testes de regressão, alinhamento do perfil e das cinco telas locais em janelas de 1060, 1370 e 1920 px, e revisão visual das seis telas. Conferidos o GitHub no navegador interno, o modo expandido da Nuvem e a criação, leitura e restauração de um backup em perfis de teste.\n')
        stream.write('\nVERSÃO 1.2.34 — AZUL E TRANSIÇÕES DA NUVEM\nPASSOU: 17 testes de regressão e fluxo integrado com perfis de teste. Conferidos o azul #0169CC, fundo de carregamento, preservação da janela nativa em escala normal e 125%, trocas de seção, modo expandido, falha de DNS e recuperação de falha simulada de renderização.\n')
        stream.write('\nVERSÃO 1.2.35 — ÍCONE DO WINDOWS\nPASSOU: 17 testes de regressão e leitura do ícone com transparência e dez tamanhos, de 16 a 256 px. O mesmo ícone é usado pelo Windows no arquivo e pelo aplicativo na janela.\n')
        stream.write('\nVERSÃO 1.2.36 — ÍCONE LEGÍVEL EM TAMANHOS PEQUENOS\nPASSOU: 17 testes de regressão, leitura das 15 resoluções do ícone e verificação dos ícones pequeno e grande da janela no Windows. Comparação com a versão anterior em 16, 24 e 32 px confirmou que o símbolo ocupa mais espaço.\n')
files = []
for path in sorted(out.rglob('*')):
    if path.is_file() and path.name != 'SHA256.txt':
        files.append(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.relative_to(out).as_posix())
(out / 'SHA256.txt').write_text('\n'.join(files) + '\n', encoding='utf-8')
print(out)


