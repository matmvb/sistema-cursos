# Homologação no computador de destino (B)

Este roteiro deve ser executado **no computador Windows de destino**, que não
deve ter o projeto-fonte, Python, Git, OpenCode, Node.js ou o ambiente de build.
O computador de build (A) **não substitui** esta homologação.

Use somente dados fictícios. Não use dados reais de alunos, responsáveis ou
pagamentos.

## 1. Artefatos

Leve para o computador B a pasta de entrega
`SistemaCursos-Entrega-0.1.0`, contendo:

- `SistemaCursos-Setup-0.1.0.exe`
- `SHA256SUMS.txt`
- `LEIA-ME.txt`
- `MANIFESTO.txt`
- `Documentacao/Manual-de-Operacao.pdf`
- `Documentacao/Instalacao.pdf`
- `Documentacao/Backup-e-Restauracao.pdf`
- `Documentacao/Recuperacao.pdf`

Registre os hashes antes e depois da cópia:

```powershell
Get-FileHash .\SistemaCursos-Setup-0.1.0.exe -Algorithm SHA256
Get-FileHash .\Documentacao\*.pdf -Algorithm SHA256
```

| Artefato | SHA-256 esperado |
|---|---|
| `SistemaCursos-Setup-0.1.0.exe` | `05eacf0a4af062fd06b4319cbd3a4cd3714c8c003880e202a1710d7bac7029ee` (32.214.915 bytes; conferir também `SHA256SUMS.txt`) |
| Demais arquivos | conferir com `SHA256SUMS.txt` e `MANIFESTO.txt` entregues no pacote |

O instalador atual utiliza NSIS 3.13 com compactação Zlib. Instaladores antigos
ou artefatos de build anteriores não fazem parte do repositório e não devem ser
usados para uma instalação nova.

## 2. Pré-condições

- [ ] Windows x64 compatível. Referência validada: **Windows 11 x64**. Windows 10
      ainda não foi validado.
- [ ] Nenhum Python, projeto-fonte ou ambiente virtual em uso.
- [ ] Porta 8000 livre.
- [ ] Nenhuma regra de firewall criada para o SistemaCursos.
- [ ] Navegador Edge, Chrome ou Firefox disponível.
- [ ] Acesso administrativo apenas para instalar/desinstalar.

## 3. Instalação limpa

1. Execute o instalador.
2. Mantenha o diretório padrão `C:\Program Files\SistemaCursos`.
3. Conclua a instalação.
4. Confirme:

```powershell
Test-Path 'C:\Program Files\SistemaCursos\SistemaCursos.exe'
Test-Path "$env:PROGRAMDATA\SistemaCursos"
Get-ChildItem "$env:PROGRAMDATA\SistemaCursos"
```

- [ ] Programa instalado em `C:\Program Files\SistemaCursos`.
- [ ] Dados criados em `%PROGRAMDATA%\SistemaCursos`.
- [ ] Banco em `%PROGRAMDATA%\SistemaCursos\sistema.db`.
- [ ] Atalhos no menu Iniciar.
- [ ] Nenhuma regra de firewall criada pelo instalador.

### Conferir firewall

```powershell
Get-NetFirewallRule -DisplayName '*Sistema*Cursos*' -ErrorAction SilentlyContinue
```

O resultado deve ser vazio.

## 4. Primeira execução

1. Abra o atalho **Abrir SistemaCursos**.
2. Confirme que o navegador abre automaticamente.
3. Confirme o endereço `http://127.0.0.1:8000`.
4. Confirme que o painel abre **sem login**.

- [ ] Navegador abriu automaticamente.
- [ ] Endereço local correto.
- [ ] Dashboard sem tela de login.
- [ ] `/login` retorna 404.
- [ ] `/setup` retorna 404.
- [ ] Nenhum `setup_token.txt` é criado.

## 5. Isolamento local

Com o sistema em execução:

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen
Get-NetIPAddress -AddressFamily IPv4 |
  Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
  ForEach-Object {
    Test-NetConnection -ComputerName $_.IPAddress -Port 8000 -InformationLevel Quiet
  }
```

- [ ] Listen em `127.0.0.1:8000`.
- [ ] Nenhum listen em `0.0.0.0`.
- [ ] IP da rede local **não** responde na porta 8000.
- [ ] Nenhuma regra de firewall foi adicionada.

## 6. Testes funcionais com dados fictícios

Cadastre e confira:

- [ ] Responsável.
- [ ] Aluno vinculado ao responsável.
- [ ] Professor.
- [ ] Curso.
- [ ] Turma.
- [ ] Matrícula.
- [ ] Mensalidade gerada.
- [ ] Pagamento total.
- [ ] Pagamento parcial e saldo.
- [ ] Recibo em PDF.
- [ ] Aula e frequência (presença, falta e justificada).
- [ ] Relatório em PDF.
- [ ] Relatório em Excel.
- [ ] Backup manual.
- [ ] Verificação de integridade do backup.
- [ ] Restauração controlada de um backup de teste.
- [ ] Dados e históricos após a restauração.
- [ ] Procedimento de recuperação conferido em `docs/RECUPERACAO.md`.

## 7. Persistência

1. Feche o sistema com **Ctrl+C** na janela de controle.
2. Confirme que a porta 8000 foi liberada.
3. Abra novamente pelo atalho.
4. Confirme que os dados fictícios permanecem.

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
```

- [ ] Porta liberada após encerrar.
- [ ] Nenhum processo `SistemaCursos.exe` órfão.
- [ ] Dados persistem após reabrir.
- [ ] O navegador abre novamente.

## 8. Porta ocupada e segunda instância

1. Com o sistema ativo, tente abrir o atalho novamente.
2. Confirme que **não** surge um segundo servidor; o navegador deve abrir.
3. Feche o sistema.
4. Ocupe a porta 8000 com outro programa e tente iniciar o SistemaCursos.

- [ ] Segunda instância não inicia outro servidor.
- [ ] Porta ocupada exibe mensagem clara.
- [ ] O sistema não troca automaticamente para outra interface ou porta.
- [ ] Nenhuma tentativa de bind em `0.0.0.0`.

## 9. Atualização (quando houver versão anterior de teste)

1. Cadastre dados fictícios.
2. Gere um backup manual.
3. Feche o sistema.
4. Execute o novo instalador sobre a instalação.
5. Abra o sistema.
6. Confira banco, matrículas, pagamentos, frequência, históricos,
   configurações e backups.

- [ ] Arquivos de programa atualizados.
- [ ] `%PROGRAMDATA%` preservado.
- [ ] Banco e backups preservados.
- [ ] Migrações Alembic aplicadas.
- [ ] `/healthz` responde 200.

## 10. Desinstalação

1. Feche o sistema.
2. Desinstale pelo painel do Windows.
3. Confirme que `Program Files` foi removido.
4. Confirme que `%PROGRAMDATA%\SistemaCursos` permaneceu.
5. Reinstale e confirme que os dados anteriores reaparecem.

- [ ] Programa removido.
- [ ] Dados preservados.
- [ ] Reinstalação encontra os dados.
- [ ] Remoção de dados só ocorre pelo atalho explícito de remoção.

## 11. Evidências

Anexar:

- hash SHA-256 do instalador;
- prints do dashboard, do diretório ProgramData e do firewall;
- saída dos comandos de porta e `Test-NetConnection`;
- prints de PDF, Excel, backup e restauração;
- versão do Windows, data, operador e observações.

## 12. Resultado

**Computador B:** ______________________________  
**Windows:** __________________________________  
**Data:** ____/____/______  
**Operador:** _________________________________  

- [ ] Homologação aprovada.
- [ ] Homologação aprovada com ressalvas.
- [ ] Homologação reprovada.

**Ressalvas e observações:**

_____________________________________________________________
_____________________________________________________________
