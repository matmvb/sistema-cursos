# Checklist de implantação no computador de destino (B)

Este checklist deve ser usado **no computador de destino**, que não precisa ter
Python, pip, Git, Node.js, PyInstaller, NSIS, WSL, ambiente virtual ou o
código-fonte.

O ambiente usado para o build não substitui a validação no computador de
destino. Use somente dados fictícios durante a validação.

## A. Requisitos do computador de destino

- [ ] Windows x64 compatível com a versão homologada.
      A referência validada até o momento é **Windows 11 x64**.
      **Windows 10 ainda não foi validado** e não deve ser declarado compatível
      sem teste específico.
- [ ] Espaço livre suficiente para o programa e os dados. Recomendação:
      pelo menos **1 GB livre** em `C:\Program Files` e `C:\ProgramData`.
- [ ] Permissão de administrador apenas para instalar ou desinstalar.
- [ ] Navegador atualizado: Edge, Chrome ou Firefox.
- [ ] Internet **não é necessária** para instalar nem para usar o sistema.
- [ ] Nenhuma ferramenta de desenvolvimento é necessária no destino.

## B. O que deve ser transferido

Leve para o computador B a pasta de entrega completa
`SistemaCursos-Entrega-0.1.0`, contendo:

- [ ] `SistemaCursos-Setup-0.1.0.exe`.
- [ ] `SHA256SUMS.txt`.
- [ ] `LEIA-ME.txt`.
- [ ] `MANIFESTO.txt`.
- [ ] `Documentacao/Manual-de-Operacao.pdf`.
- [ ] `Documentacao/Instalacao.pdf`.
- [ ] `Documentacao/Backup-e-Restauracao.pdf`.
- [ ] `Documentacao/Recuperacao.pdf`.
- [ ] Checklist de homologação preenchido.

Não é necessário transferir:

- Python, pip ou ambiente virtual.
- Git, Node.js, PyInstaller ou NSIS.
- Código-fonte, WSL ou pasta de desenvolvimento.
- Banco de dados, backups ou logs do ambiente de build.
- Arquivos `.env`, `secret.key` ou tokens.
- Instaladores antigos ou artefatos de build anteriores.

## C. Instalação

- [ ] Confirmar o hash SHA-256 do instalador antes de executar.
- [ ] Executar o instalador como administrador.
- [ ] Aceitar a elevação do UAC, quando solicitada.
- [ ] Manter o diretório padrão `C:\Program Files\SistemaCursos`, salvo
      orientação técnica diferente.
- [ ] Concluir a instalação.
- [ ] Confirmar que `%PROGRAMDATA%\SistemaCursos` foi criado.
- [ ] Confirmar os atalhos no menu Iniciar.
- [ ] Confirmar que o instalador **não criou regra de firewall**.
- [ ] Executar o atalho **Abrir SistemaCursos**.

## D. Primeira execução

- [ ] O navegador padrão abriu automaticamente.
- [ ] Se não abriu, acessar manualmente `http://127.0.0.1:8000`.
- [ ] O painel abriu diretamente, sem login.
- [ ] O endereço utilizado é somente `127.0.0.1:8000`.
- [ ] O banco foi criado em `%PROGRAMDATA%\SistemaCursos\sistema.db`.
- [ ] As migrações do banco foram aplicadas automaticamente na primeira
      inicialização.
- [ ] O atalho **Verificar servidor** informa que o servidor está ativo, quando
      utilizado.
- [ ] `/login` e `/setup` não existem; nenhum token de configuração é criado.

## E. Operação cotidiana

- [ ] Usar o atalho **Abrir SistemaCursos**.
- [ ] Manter a janela de controle aberta enquanto o sistema estiver em uso; ela
      pode ser minimizada.
- [ ] Acessar o sistema pelo navegador em `http://127.0.0.1:8000`.
- [ ] Encerrar com **Ctrl+C** na janela de controle e aguardar a mensagem de
      encerramento.
- [ ] Não fechar a janela à força durante backup ou restauração.
- [ ] Se o sistema já estiver em execução, o atalho não deve iniciar uma segunda
      instância; ele deve abrir o navegador.
- [ ] Confirmar que a porta 8000 fica livre após o encerramento.
- [ ] Confirmar que nenhum processo `SistemaCursos.exe` permanece órfão.

## F. Backup e restauração

- [ ] Gerar um backup manual pela tela **Backup**.
- [ ] Conferir o arquivo em `%PROGRAMDATA%\SistemaCursos\backups\manuais`.
- [ ] Verificar a integridade e o SHA-256 pela interface.
- [ ] Copiar um backup para mídia externa.
- [ ] Testar uma restauração controlada com dados fictícios.
- [ ] Confirmar que a restauração cria backup de segurança e valida o banco.
- [ ] Consultar `docs/BACKUP.md` para a política completa.
- [ ] Consultar `docs/RECUPERACAO.md` em caso de falha.

## G. Atualização

- [ ] Gerar um backup manual antes de atualizar.
- [ ] Fechar o sistema com Ctrl+C.
- [ ] Confirmar que não há processo `SistemaCursos.exe` em execução.
- [ ] Executar o novo instalador sobre a instalação existente.
- [ ] Confirmar que `%PROGRAMDATA%` foi preservado.
- [ ] Abrir o sistema e confirmar a aplicação das migrações.
- [ ] Conferir cadastros, matrículas, financeiro, frequência, históricos,
      configurações e backups.
- [ ] Confirmar que a versão exibida é a versão instalada.

A atualização não é automática; ela depende da execução do instalador e não
remove os dados existentes.

## H. Desinstalação

### Desinstalação normal

- [ ] Fechar o sistema com Ctrl+C.
- [ ] Desinstalar pelo painel do Windows ou pelo atalho **Desinstalar**.
- [ ] Confirmar que `C:\Program Files\SistemaCursos` foi removido.
- [ ] Confirmar que `%PROGRAMDATA%\SistemaCursos` **permaneceu**.
- [ ] Reinstalar, se necessário, e confirmar que os dados anteriores aparecem.

### Remoção permanente dos dados

A remoção de dados é uma ação separada da desinstalação normal.

- [ ] Fazer uma cópia dos backups antes.
- [ ] Usar o atalho **Remover dados permanentemente**.
- [ ] Digitar exatamente `APAGAR` para confirmar.
- [ ] Entender que a remoção é **irreversível** e elimina banco, backups,
      históricos, logs e configurações locais.
- [ ] Não usar essa opção se houver qualquer dúvida sobre a necessidade dos
      dados.

## I. Checklist final de aceite

- [ ] Instalação concluída sem erro.
- [ ] Dashboard abre sem login.
- [ ] Banco criado em `%PROGRAMDATA%\SistemaCursos`.
- [ ] Dados persistem após fechar e reabrir.
- [ ] Cadastros, matrículas, financeiro, frequência e relatórios funcionam.
- [ ] PDF e Excel são gerados.
- [ ] Backup e restauração funcionam com dados fictícios.
- [ ] Atualização preserva os dados.
- [ ] Desinstalação normal preserva os dados.
- [ ] Reinstalação reconhece os dados existentes.
- [ ] Remoção permanente exige confirmação e é irreversível.
- [ ] Porta 8000 responde somente em `127.0.0.1`.
- [ ] Porta 8000 não responde no IP da rede local.
- [ ] Nenhuma regra de firewall foi criada pelo instalador.
- [ ] Nenhuma dependência de internet foi necessária.
- [ ] Nenhuma ferramenta de desenvolvimento foi instalada no destino.
- [ ] Versão e hash do instalador registrados.
- [ ] Evidências anexadas.

## J. Registro da homologação

**Computador B:** ______________________________  
**Windows:** __________________________________  
**Arquitetura:** ______________________________  
**Data:** ____/____/______  
**Operador:** _________________________________  
**Versão instalada:** _________________________  
**SHA-256 do instalador:** _____________________  

**Resultado:**

- [ ] Aprovado.
- [ ] Aprovado com ressalvas.
- [ ] Reprovado.

**Ressalvas e observações:**

_____________________________________________________________
_____________________________________________________________
