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
uv run mypy custom_components/enel_sp
uv run pytest
```

- O lint executa `ruff format`, `ruff check` e `mypy` — todos configurados em `pyproject.toml`. Corrija qualquer falha e execute de novo antes de seguir.
- O `pytest` impõe um **gate de 90 % de cobertura** (`--cov-fail-under` em `pyproject.toml`).

Os dois gates espelham o CI (`.github/workflows/ci.yml`). Só pule esta etapa quando a mudança literalmente não puder afetar lint nem testes (ex.: edições apenas no README).

## Atualização da versão do Home Assistant

A versão do Home Assistant é fixada em três lugares, que **precisam ser atualizados juntos**; caso contrário, CI, HACS e o harness de testes se afastam:

1. `pyproject.toml`, `[dependency-groups] dev` — `homeassistant==<X.Y.Z>` (runtime/lint do CI + mypy) **e** `pytest-homeassistant-custom-component==<release correspondente>` (o harness de testes traz o próprio `homeassistant` fixado; os dois pins precisam vir da mesma release do HA, senão lint e testes resolvem cores diferentes).
2. `hacs.json` — `"homeassistant": "<X.Y.Z>"` (versão mínima do core do HA imposta pelo HACS).
3. `compose.yaml` — a imagem `ghcr.io/home-assistant/home-assistant:<X.Y.Z>` do container de testes manuais.

Confira o pareamento no PyPI antes de commitar: o `requires_dist` do `pytest-homeassistant-custom-component` precisa listar o mesmo `homeassistant==<X.Y.Z>` fixado em `pyproject.toml`.

O `pytest`, o `pytest-asyncio` e o `pytest-cov` não são fixados diretamente: o harness já os fixa, então eles sobem junto com ele. O Dependabot ignora tanto o `homeassistant` quanto o harness.

## Convenções que não são óbvias pelo código

A integração segue o padrão `DataUpdateCoordinator` do HA; a organização dos arquivos está na seção "Organização dos arquivos" do `CODE_STYLE.md`. Algumas escolhas não ficam evidentes pela leitura de um único arquivo:

- O estado vive em `entry.runtime_data` (descartado automaticamente no unload), **nunca** em `hass.data`.
- `data/__init__.py` guarda os aliases `type` (`EnelSpConfigEntry`, `Json*`) **e** reexporta todos os símbolos dos módulos irmãos, de modo que o código consumidor importa tudo de `.data`.
- A Enel não tem API pública. `api.py` é dono de todo o protocolo, que é o do app oficial (`ENEL_SP_APP_BRA`), obtido por engenharia reversa: o login é o OIDC com PKCE do app em `accounts.enel.com` (`/oauth2/authorize` → `login.do?sessionDataKey=…` → `commonauth` com `username`, `password`, `sessionDataKey`, `tocommonauth=true` → redirecionamentos até o deep link `enelfd://socialwebview?code=…`, que nenhum cliente HTTP abre, por isso o cliente não segue redirecionamentos sozinho; um `authFailure` na query de volta ao `login.do` são credenciais rejeitadas). O código vira `id_token` e `refresh_token` em `tokenUid/Get` no gateway `exp-generate-token-pro`; o `id_token` vai como `jwks-base64` a `exp-autenticar-aux-pro/api/token` em `integration-latam-prod.enel.com`, com o `client_id`/`client_secret` públicos do app, e volta como o `enel-jwt-token` (quatro horas, com `exp` no próprio JWT; o `id_token` vale uma hora, mas só é usado na hora dessa troca). O `sub` do `id_token` é o `enelId`, e o `getloginv2` com `I_ENELID` e `I_BANDEIRA: "X"` devolve o cadastro, as instalações (`ET_INST`) e a bandeira tarifária vigente (`E_BANDEIRA`, que só vem quando `I_BANDEIRA` é pedido). Os demais serviços apoiados no SAP ficam no mesmo host: `showBills` e `usagehistory` em `exp-portalsp-pro/api` e `validatecomposicaofatura` (`Funcionalidad: getIndicadores`) em `exp-portalweb-pro/api`. O `usagehistory` lê uma tabela que o SAP só reconstrói quando o `showBills` é chamado (as linhas trazem a data dessa reconstrução em `DATA_PROC`), por isso o cliente chama o `showBills` antes de cada leitura do histórico; sem isso as contas novas só apareceriam depois de o cliente abrir o site ou o app. Os serviços recebem `{Header: {Funcionalidad, CodSistema: "WEB", SistemaOrigen: "WEB", FechaHora, IdPeticion}, Body: {I_CANAL: "ZINT", …}}` e respondem com `Body.E_RESULT` não vazio em caso de falha; eles autenticam com o cabeçalho `enel-jwt-token`, e toda requisição leva os cabeçalhos do app (`User-Agent: Dart/3.6 (dart:io)`, `source_channel`, `touchpoint`, e `tid`/`sid` nos serviços). O login web por SAML deixou de servir porque o Imperva e um hCaptcha barram o cliente HTTP; o fluxo do app não tem captcha. Nada acima de `api.py` conhece OIDC, tokens ou nomes de campos do SAP.
- O cliente guarda o `enel-jwt-token` até um minuto antes do `exp` e, vencido ele, renova a sessão pelo `refreshTokenUid/Get` com o `refresh_token`, que gira a cada uso (o anterior deixa de valer, então o novo é guardado logo); qualquer falha na renovação, inclusive o 400 de um `refresh_token` vencido, cai no login com a senha. Um 401 ou 498 dos serviços renova a sessão e repete a chamada uma vez; uma segunda recusa com o token recém-emitido é um erro comum da API, e só o `authFailure` do provedor vira `EnelSpApiClientAuthenticationError` (e reauth). O cliente entrega cada troca de tokens a `on_tokens_changed`, e `token_store.py` grava o `refresh_token`, o `enel-jwt-token`, a validade dele e o `enelId` em `.storage/enel_sp.<entry_id>.tokens` (arquivo privado, apagado junto com a entry); o setup os devolve ao cliente, então um reinício retoma a sessão sem a senha. O `refresh_token` girado é gravado antes da troca pelo `enel-jwt-token`, porque o anterior já deixou de valer. Os tokens não ficam nos dados da config entry porque qualquer mudança neles dispara o update listener e recarrega a entry. A senha continua na entry como reserva: primeira configuração e cadeia de `refresh_token` rompida.
- Cada config entry recebe a própria sessão `aiohttp` de `async_create_clientsession`, para que os cookies do provedor de identidade nunca caiam na sessão compartilhada; o Home Assistant a desvincula quando a entry é descarregada, então a integração não deve fechá-la.
- O payload do coordinator é `EnelSpPayload`: a conta mais um `Mapping[número da instalação, EnelSpInstallationData]` com as instalações que o cliente ainda mantém (`AUSZDAT` em aberto). Há um dispositivo por instalação, nomeado com o apelido do portal; as entidades são descobertas dinamicamente em `sensor/__init__.py`, e `async_remove_config_entry_device` permite ao usuário excluir as que deixaram de existir.
- Os treze meses faturados vão para as estatísticas de longo prazo, não para entidades: `statistics.py` grava `enel_sp:<installation>_energy` (kWh, `unit_class` energy, leitura do medidor como estado) e `_cost` (BRL) com `async_add_external_statistics`, acrescentando apenas os meses mais novos que a última linha armazenada e reenviando os metadados a cada atualização para que os nomes acompanhem o idioma. Por isso `manifest.json` declara `recorder` em `dependencies`, e todo teste que configura uma entry precisa da fixture `recorder_mock` (`tests/conftest.py` também sobrescreve `mock_recorder_before_hass`).
- O portal leva mais de dez segundos para responder, então o setup não espera por ele quando há dados salvos: `snapshot_store.py` grava em `.storage/enel_sp.<entry_id>` o payload de cada atualização bem-sucedida, e `async_restore_or_first_refresh` o restaura e consulta o portal em segundo plano. Só o primeiro setup da entry, ainda sem payload salvo, usa `async_config_entry_first_refresh` e pode cair em `ConfigEntryNotReady`. Um arquivo ilegível (formato antigo) é ignorado e cai nesse mesmo caminho, e `async_remove_entry` o apaga junto com a entry. O payload restaurado conta como último dado conhecido para o período de tolerância.
- O status da fatura e a bandeira tarifária são texto livre no portal (`Paga`, `AMARELA`); `EnelSpBill.status` e `EnelSpTariffFlag.from_portal` os mapeiam para enums com fallback `unknown`, de modo que os sensores de enum nunca levantem exceção diante de uma redação nova.
- O preço da energia (`pricing.py`, `sensor/energy_price.py`) não fixa nenhum valor da instalação: a classe de consumo vem da conta mais recente cujo `VALOR_DIAS_FAT` (energia sem tributos) fecha com uma tarifa de aplicação da ANEEL, o ICMS vem de `VALOR_ICMS` (alíquota, em %) e o PIS/COFINS é deduzido da composição da conta (`TRIBUTOS` menos o ICMS, sobre o fornecimento menos o ICMS), porque a base do PIS/COFINS exclui o ICMS. O catálogo da ANEEL tem o próprio coordinator (`tariff_coordinator.py`), cuja primeira atualização não é obrigatória: uma ANEEL fora do ar não pode impedir o setup das contas. Pela mesma razão, uma falha na composição da conta nunca derruba a atualização das contas nem abre reauth.
- O reauth dispara quando o coordinator levanta `ConfigEntryAuthFailed`. A integração não registra issues de Repairs: uma issue só entra junto com o problema real que ela descreve, com o `repairs.py` e as strings em `issues.<issue_id>` nos arquivos de tradução.
