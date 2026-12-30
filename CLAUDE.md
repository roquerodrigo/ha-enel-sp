# CLAUDE.md

Orientações para agentes do Claude Code (claude.ai/code) que trabalham neste repositório.

## Sempre leia o `CODE_STYLE.md` primeiro

Antes de criar, renomear ou reestruturar qualquer arquivo/classe/função, **leia o [`CODE_STYLE.md`](./CODE_STYLE.md)**. Ele é a única fonte da verdade para as convenções: idioma, organização dos arquivos, nomenclatura, tipagem, propriedades vs `__init__`, imports, docstrings, comentários, padrão do coordinator, layout de diagnostics, traduções, fluxo de lint.

Para os tópicos voltados ao usuário (entidades, configuração, painel de Energia, preço da energia), veja o [`README.md`](./README.md); para o ambiente de desenvolvimento, os comandos e o fluxo de pull request, o [`CONTRIBUTING.md`](./CONTRIBUTING.md).

Este arquivo evita deliberadamente repetir essas regras — ele só acrescenta:

1. O fluxo de verificação que os agentes devem executar após cada mudança.
2. O raciocínio arquitetural que não é óbvio apenas pelo `CODE_STYLE.md`.

## Idioma

`hacs.json` declara `"country": ["BR"]`, portanto o repositório fala pt-BR: documentação, docstrings, comentários, mensagens de commit, títulos e descrições de PR, changelog e toda comunicação pública. O código permanece em inglês — identificadores, nomes de arquivo e de branch, mensagens de log, e o tipo e o escopo do Conventional Commit (`fix(api): trata o 498 do portal`). Os termos nativos do domínio nunca são traduzidos. A regra completa está na seção "Idioma" do `CODE_STYLE.md`.

## Origem

Este repositório foi gerado a partir do [`ha-integration-blueprint`](https://github.com/roquerodrigo/ha-integration-blueprint). A cópia foi única e unidirecional: convenções, CI e ferramentas evoluem aqui de forma independente, e as mudanças do blueprint só chegam se alguém as portar manualmente.

## Fluxo de verificação

**Após cada mudança de código, sempre execute o lint e depois os testes, nessa ordem, antes de declarar a tarefa concluída. Execute `scripts/lint` (um wrapper fino que apenas encadeia os quatro comandos) ou execute-os diretamente:**

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest
```

- O lint executa `ruff format`, `ruff check` e `mypy` — todos configurados em `pyproject.toml`. Corrija qualquer falha e execute de novo antes de seguir.
- O `pytest` impõe um **gate de 90 % de cobertura** (`--cov-fail-under` em `pyproject.toml`).

Os dois gates espelham o CI (`.github/workflows/ci.yml`). Só pule esta etapa quando a mudança literalmente não puder afetar lint nem testes (ex.: edições apenas no README).

## Versão do Home Assistant

O repositório usa sempre a versão **estável mais recente** do Home Assistant. Confira o PyPI e suba a versão antes de qualquer outra mudança. Ela aparece em quatro lugares que precisam ser iguais, e o `tests/test_versions.py` falha quando não são:

1. `homeassistant==<X.Y.Z>` no grupo `dev` do `pyproject.toml`.
2. `pytest-homeassistant[bluetooth]==<X.Y.Z>` no mesmo grupo. O Home Assistant publica o harness com o próprio número de versão. O extra `bluetooth` fixa o `habluetooth`, que o harness altera: sem ele, um lock novo resolve uma versão incompatível e todos os testes falham.
3. `"homeassistant": "<X.Y.Z>"` no `hacs.json`, o mínimo que o usuário precisa ter.
4. `ghcr.io/home-assistant/home-assistant:<X.Y.Z>` no `compose.yaml`, o container de testes manuais.

O `pytest` e o `pytest-asyncio` não são fixados diretamente, porque o harness já os fixa; o `pytest-cov` é, porque o harness não o traz. O Dependabot propõe o core e o harness num único PR, que fica vermelho até os outros dois acompanharem.

## Contrato com as instalações existentes

O `tests/test_compatibility.py` fixa o que não pode mudar sem uma migração: os dados, as opções e o unique_id da entry, os unique ids e as translation keys das entidades, o identificador do dispositivo, os estados e atributos, os ids, a unidade, o nome e a origem das estatísticas externas, e a chave, a versão e o formato dos dois arquivos de `.storage`. Se um desses testes falhar, o errado é a mudança, não o teste.

## Convenções que não são óbvias pelo código

A integração segue o padrão `DataUpdateCoordinator` do HA; a organização dos arquivos está no `CODE_STYLE.md`. Algumas escolhas não ficam evidentes pela leitura de um único arquivo:

### Portal da Enel

- **A Enel não tem API pública.** O `api/client.py` é dono de todo o protocolo, que é o do app oficial (`ENEL_SP_APP_BRA`), obtido por engenharia reversa. O login web por SAML não serve porque o Imperva e um hCaptcha barram o cliente HTTP; o fluxo do app não tem captcha. Nada acima de `api/` conhece OIDC, tokens ou nomes de campos do SAP.
- **Login:** é o OIDC com PKCE do app em `accounts.enel.com` (`/oauth2/authorize` → `login.do?sessionDataKey=…` → `commonauth` com `username`, `password`, `sessionDataKey`, `tocommonauth=true` → redirecionamentos até o deep link `enelfd://socialwebview?code=…`, que nenhum cliente HTTP abre, por isso o cliente não segue redirecionamentos sozinho). Um `authFailure` na query de volta ao `login.do` são credenciais rejeitadas, e é a única resposta que vira `EnelSpApiClientAuthenticationError` e reauth.
- **Tokens:** o código vira `id_token` e `refresh_token` em `tokenUid/Get` no gateway `exp-generate-token-pro`; o `id_token` vai como `jwks-base64` a `exp-autenticar-aux-pro/api/token` em `integration-latam-prod.enel.com`, com o `client_id`/`client_secret` públicos do app, e volta como o `enel-jwt-token` (quatro horas, com `exp` no próprio JWT; o `id_token` vale uma hora, mas só é usado na hora dessa troca). O `sub` do `id_token` é o `enelId`.
- **Renovação:** o cliente guarda o `enel-jwt-token` até um minuto antes do `exp` e o renova pelo `refreshTokenUid/Get` com o `refresh_token`, que gira a cada uso (o anterior deixa de valer, então o novo é guardado antes de qualquer outro passo). O provedor recusa um `refresh_token` vencido com um 400 que não se distingue de outras recusas, então um 4xx desse endereço, ou um JSON sem o `id_token`, o descarta e volta ao login com a senha. Timeout, conexão perdida, 408, 429, 5xx e resposta que não é JSON não dizem nada sobre o token: ele é mantido para a próxima consulta.
- **401 ou 498 dos serviços** renova a sessão e repete a chamada uma vez; uma segunda recusa com o token recém-emitido é um erro comum da API. A renovação acontece sob um lock e confere, já dentro dele, se outra chamada não trocou o token recusado.
- **Serviços:** o `getloginv2` com `I_ENELID` e `I_BANDEIRA: "X"` devolve o cadastro, as instalações (`ET_INST`) e a bandeira tarifária vigente (`E_BANDEIRA`, que só vem quando `I_BANDEIRA` é pedido). O `portalinfo` e o `usagehistory` ficam em `exp-portalsp-pro/api`, e o `validatecomposicaofatura` (`Funcionalidad: getIndicadores`), em `exp-portalweb-pro/api`. O `usagehistory` lê uma tabela que o SAP só reconstrói quando o `portalinfo` é chamado, por isso o cliente o chama antes de cada leitura do histórico; sem isso as contas novas só apareceriam depois de o cliente abrir o site ou o app. As linhas trazem a data dessa reconstrução em `DATA_PROC`: é ela que confirma que a tabela foi refeita. Nem o `showBills` nem um login novo a reconstroem.
- **Envelope:** os serviços recebem `{Header: {Funcionalidad, CodSistema: "WEB", SistemaOrigen: "WEB", FechaHora, IdPeticion}, Body: {I_CANAL: "ZINT", …}}` e respondem com `Body.E_RESULT` não vazio em caso de falha; eles autenticam com o cabeçalho `enel-jwt-token`, e toda requisição leva os cabeçalhos do app (`User-Agent: Dart/3.6 (dart:io)`, `source_channel`, `touchpoint`, e `tid`/`sid` nos serviços).
- Cada config entry recebe a própria sessão `aiohttp` de `async_create_clientsession`, para que os cookies do provedor de identidade nunca caiam na sessão compartilhada; o Home Assistant a desvincula quando a entry é descarregada. A sessão que o config flow cria para testar as credenciais usa `auto_cleanup=False` e é liberada com `detach()`.

### Dados e arquivos salvos

- O payload do coordinator é `EnelSpPayload`: a conta mais um `Mapping[número da instalação, EnelSpInstallationData]` com as instalações que o cliente ainda mantém (`AUSZDAT` em aberto). Há um dispositivo por instalação, nomeado com o apelido do portal; as entidades são descobertas em `sensor/__init__.py`, e o `async_remove_config_entry_device` permite ao usuário excluir as que deixaram de existir. Uma instalação excluída que volta a ser listada recebe os sensores de volta, e por isso a plataforma esquece as que não têm mais dispositivo.
- A falha de uma instalação só atinge ela: as contas anteriores dela valem por 24 horas, com o próprio `fetched_at`, e depois os sensores dela ficam indisponíveis. Só quando todas falham a falha é do portal. As chamadas de uma consulta esperam umas pelas outras (`return_exceptions=True`) em vez de serem canceladas, porque uma delas pode estar gastando um `refresh_token`.
- O portal leva mais de dez segundos para responder, então o setup não espera por ele quando há dados salvos: o `storage/snapshot_store.py` grava em `.storage/enel_sp.<entry_id>` o payload de cada atualização bem-sucedida, e o `async_restore_or_first_refresh` o restaura e consulta o portal em segundo plano. Só o primeiro setup da entry, ainda sem payload salvo, usa `async_config_entry_first_refresh` e pode cair em `ConfigEntryNotReady`. Um arquivo ilegível é ignorado e cai nesse mesmo caminho. O payload restaurado conta como último dado conhecido para o período de tolerância.
- O `storage/token_store.py` grava em `.storage/enel_sp.<entry_id>.tokens` o `refresh_token`, o `enel-jwt-token`, a validade dele e o `enelId`; o setup os devolve ao cliente, então um reinício retoma a sessão sem a senha. A senha continua na entry como reserva: primeira configuração e cadeia de `refresh_token` rompida.
- Os dois arquivos são privados e apagados com a entry. O formato do snapshot fica em `storage/snapshot/`, separado dos modelos: uma bandeira que a integração não reconhece é `None` no modelo e `"unknown"` no arquivo.
- O status da conta e a bandeira tarifária são texto livre no portal (`Paga`, `AMARELA`), e uma redação nova vira `None`, que o Home Assistant exibe como desconhecido. `unknown` é um estado reservado e não entra nos enums.

### Estatísticas

- Os treze meses faturados vão para as estatísticas de longo prazo, não para entidades: o `statistics/importer.py` grava `enel_sp:<installation>_energy` (kWh, `unit_class` energy, leitura do medidor como estado) e `_cost` (BRL) com `async_add_external_statistics`, e reenvia os metadados a cada atualização para que os nomes acompanhem o idioma.
- **Cada importação confere todos os meses que o portal mantém**, e o `statistics/revision.py` devolve só as linhas que mudam. Um mês só é recalculado quando a conta dele mudou, pelo estado guardado ou em relação à consulta anterior (o estado da série de energia é a leitura, que não denuncia um consumo corrigido); nos demais vale o que está na soma, para não desfazer um ajuste feito à mão pelo usuário. A soma é acumulada, então um mês corrigido ou publicado com atraso regrava também os seguintes. Um mês que o portal não informa mais mantém o que já acrescentava à soma, e um mês sem valor nunca vira 0.
- As linhas são casadas pelo mês, e não pelo instante: o início guardado é a meia-noite local do fuso em que a linha foi gravada.
- Por causa delas o `manifest.json` declara `recorder` em `dependencies`, e todo teste que configura uma entry precisa da fixture `recorder_mock` (`tests/conftest.py` também sobrescreve `mock_recorder_before_hass`).

### Preço da energia

- O `pricing/` não fixa nenhum valor da instalação: a classe de consumo vem da conta mais recente cujo `VALOR_DIAS_FAT` (energia sem tributos) fecha com uma tarifa de aplicação da ANEEL, o ICMS vem de `VALOR_ICMS` (alíquota, em %) e o PIS/COFINS é deduzido da composição da conta (`TRIBUTOS` menos o ICMS, sobre o fornecimento menos o ICMS), porque a base do PIS/COFINS exclui o ICMS. Um tributo ou uma parcela em branco vale 0, porque é assim que uma conta isenta chega; um valor ilegível é `None`, e a conta é pulada.
- O catálogo da ANEEL tem o próprio coordinator (`coordinators/tariff_coordinator.py`), cuja primeira atualização não é obrigatória: uma ANEEL fora do ar não pode impedir o setup das contas. Pela mesma razão, uma falha na composição da conta nunca derruba a atualização das contas nem abre reauth.
- O preço muda com o dia, e não só com os dados: a bandeira troca na virada do mês. Por isso o `EnelSpPortalCoordinator` avisa os sensores a cada consulta (`always_update=True`), mesmo quando ela falha dentro da tolerância e o payload é o mesmo.

### Erros

- O reauth dispara quando o coordinator levanta `ConfigEntryAuthFailed`. A integração não registra issues de Repairs: uma issue só entra junto com o problema real que ela descreve, com o `repairs.py` e as strings em `issues.<issue_id>` nos arquivos de tradução.
