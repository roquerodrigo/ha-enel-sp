# Guia de estilo de código

Convenções de estilo do projeto `ha-enel-sp`. Antes de commitar, execute
`uv run ruff format --check .`, `uv run ruff check .` e
`uv run mypy` — todos devem terminar sem erros.
Em seguida vem `uv run pytest` (com o gate de 90 % de cobertura).

**Sempre leia este arquivo antes de adicionar ou reestruturar código.**

## Idioma

`hacs.json` declara `"country": ["BR"]`: a integração só faz sentido no Brasil,
portanto o português do Brasil é o idioma do repositório.

- **Tudo que é prosa lida por pessoas fica em pt-BR:**
  - Documentação: `README.md`, `CONTRIBUTING.md`, este guia, `CLAUDE.md`, os
    demais arquivos Markdown, docstrings e comentários de código.
  - Histórico do Git: assunto e corpo dos commits, títulos e descrições de PR.
  - Releases: notas de release e `CHANGELOG.md`, inclusive os títulos de seção.
  - Comunicação pública: issues, comentários em issues e PRs, reviews, e os
    templates de issue e de PR em `.github/`.
  - Metadados: a descrição do repositório no GitHub e `description` em
    `pyproject.toml`.
- **O código permanece em inglês:** nomes de arquivo, de classe, de função e de
  variável, chaves de dicionário, strings identificadoras, nomes de branch e
  mensagens de log. Tudo que uma ferramenta interpreta também é código: o tipo
  e o escopo do Conventional Commit
  (`feat(sensor): adiciona a bandeira tarifária`), o rodapé `BREAKING CHANGE:`,
  ids de workflow e de job, labels.
- **Termos nativos do domínio nunca são traduzidos**, nem no código nem na
  prosa. Eles são a linguagem ubíqua compartilhada com os usuários e com o
  portal: escreva `bandeira_tarifaria`, `unidade_consumidora`, `segunda_via`,
  e não `tariff_flag`, `consumer_unit`, `duplicate_bill`. O que envolve o termo
  continua em inglês (`fetch_bandeira_tarifaria`). Identificadores perdem os
  acentos (`instalacao`); a prosa e as strings traduzidas os mantêm
  (`instalação`).
- O idioma da conversa com o usuário nunca decide o que vai para o disco.
- As strings exibidas ao usuário ficam somente em
  `custom_components/enel_sp/translations/{en,pt-BR}.json` — nunca fixas no
  Python. `en.json` continua obrigatório ao lado do locale do país.

## Organização dos arquivos

- **A raiz da integração só tem os módulos que o Home Assistant procura pelo
  nome** (`__init__.py`, `config_flow.py`, `diagnostics.py`), além do `const.py`.
  Todo o resto fica em um pacote com o nome do seu conceito:

  | Pacote | Contém |
  |---|---|
  | `api/` | o cliente do app da Enel: `client.py`, `pkce.py`, `http_response.py`, `parsers/` (resposta para modelo) e `exceptions/` |
  | `aneel/` | o cliente dos dados abertos da ANEEL e os parsers dele |
  | `coordinators/` | um coordinator por arquivo |
  | `entities/` | a entidade base |
  | `flows/` | o options flow e o formulário das credenciais |
  | `models/` | os tipos de dados, agrupados por assunto (`account/`, `bill/`, `tariff/`, `price/`, `session/`, `config/`, `diagnostics/`) |
  | `pricing/` | o cálculo do preço da energia |
  | `sensor/` | uma entidade por arquivo, e o `__init__.py` com `PARALLEL_UPDATES` e `async_setup_entry` |
  | `statistics/` | a importação dos meses faturados para as estatísticas |
  | `storage/` | um `Store` por arquivo, e em `snapshot/` o formato do que é salvo |

- **Uma classe de nível superior por arquivo, sem exceções**: entidades, modelos,
  TypedDicts, enums e exceções. Uma plataforma é um pacote mesmo com uma única
  entidade.
- Agrupe por conceito e depois por tipo. Divida um pacote que comece a misturar
  dois assuntos, e não repita o nome dele nos arquivos de dentro
  (`models/bill/status.py`, não `bill_status.py`).
- Um pacote reexporta no `__init__.py` o que é usado fora dele, e quem está fora
  importa do pacote, não do arquivo.
- Uma função auxiliar fica no arquivo da classe que a utiliza, ou em um arquivo
  com o nome do que ela faz. Aliases `type` ficam junto do modelo que descrevem;
  os de JSON, em `models/json_types.py`.
- **O `__init__.py` do pacote da integração** conecta `async_setup_entry`,
  `async_unload_entry`, `async_remove_entry` e
  `async_remove_config_entry_device`, e nada mais.

## Modelos

- Um modelo é um **valor limpo**: `@dataclass(frozen=True, slots=True)` com
  campos e, no máximo, properties que só os leem.
- Nenhuma conversão dentro dele (`from_api`, `to_dict`), nenhum I/O e nada do Home
  Assistant. Um parser em `api/parsers/` ou `aneel/parsers/` transforma a resposta
  no modelo e confere os tipos; o que cruza modelos diferentes, como deduzir as
  alíquotas ou achar a tarifa de uma conta, fica em `pricing/`.
- **Um número que a origem não informa é `None`, nunca 0.** Um 0 na leitura do
  medidor somaria o contador inteiro às estatísticas quando a leitura voltasse. Um
  total que depende de um valor ausente também é `None`. Há duas exceções: os textos
  do cadastro, que ficam vazios, e os tributos e as parcelas da composição, em que
  um campo em branco significa que nada foi cobrado (`read_charge`).
- **Uma linha ilegível não derruba as outras**, e uma lista em que nada se aproveita
  levanta um erro, em vez de passar por vazia. É o que `api/parsers/rows.py` faz.
- `TypedDict` só para o que é JSON de verdade: os dados e as opções da entry, os
  diagnósticos e os arquivos de `storage/`.

## Entidades: uma classe por entidade

- **Uma classe por entidade.** Toda entidade tem a sua própria classe dedicada —
  nunca compartilhe uma classe genérica parametrizada por uma subclasse de
  `EntityDescription` com campos chamáveis como `value_fn` ou `action_fn`.
  Codifique o comportamento da entidade diretamente na classe, via `@property` e
  constantes `_attr_*` de nível de classe.
- O motivo: cada entidade é um contrato distinto; misturá-las em uma classe
  genérica esconde o contrato atrás de indireção e desestimula o refinamento por
  entidade (ícones, atributos de estado, lógica própria).
- **Tudo o que descreve a entidade fica na classe dela**, inclusive o ícone
  (`_attr_icon`, ou uma propriedade `icon` quando ele acompanha o estado). Só o
  nome e os textos de estado ficam em `translations/`, um por idioma.

## Nomenclatura

- Classes públicas têm o prefixo `EnelSp`.
- Entidades concretas de plataforma terminam com o tipo da entidade:
  `EnelSpBillAmountSensor`, `EnelSpMeterReadingSensor`.
- Classes de exceção terminam com `Error`: `EnelSpApiClientError`,
  `…CommunicationError`, `…AuthenticationError`, `…TokenRejectedError`.
- Atributos e funções privados têm o prefixo `_`.

## Tipagem

**Tipagem estrita. Sem genéricos, sem `Any`.** O mypy (`uv run mypy`) impõe isso.

Proibidos: `typing.Any`, `object` como tipo de valor, `dict` / `list` / `tuple` /
`set` sem parâmetros, `dict[str, Any]`, `Mapping[str, Any]`.

Obrigatórios:

- Dataclasses imutáveis para os modelos e `TypedDict` para o que é JSON de
  verdade (veja "Modelos").
- Aliases `type` nomeados para estruturas recursivas / compartilhadas —
  `JsonPrimitive`, `JsonValue`, `JsonObject` em `models/json_types.py`.
- `frozenset[str]` / `tuple[str, ...]` para coleções fixas de strings.
- `cast("TypedDictName", value)` nas fronteiras com o framework do HA que nos
  entregam um tipo permissivo (por exemplo, `entry.data` é
  `MappingProxyType[str, Any]`).

Ao estreitar a assinatura de um callback fornecido pelo HA (por exemplo,
`async_step_user`), o mypy reporta `[override]` (violação de Liskov). Adicione
`# type: ignore[override]` com um comentário de uma linha explicando o
estreitamento deliberado — veja o `config_flow.py` para o exemplo canônico.

## Propriedades e `__init__`

- **Um valor fixo é uma constante `_attr_*` da classe; um valor que pode mudar é
  uma `@property`.** `translation_key`, `icon`, `device_class`, `state_class` e
  `entity_category` são constantes; `unique_id`, `device_info`, `available`, o
  estado e os atributos são properties.
- **Nunca atribua `_attr_*` no `__init__` nem em um método.** O estado que a
  própria entidade guarda é um campo privado lido por uma property.
- Quando o corpo do `__init__` só chamaria `super().__init__(...)`, omita o
  `__init__` por completo e deixe o Python herdar o da classe pai.

## Imports

- Sem `from __future__ import annotations`. O Python 3.14 só avalia as anotações
  quando elas são lidas, então um nome importado sob `TYPE_CHECKING` dispensa
  aspas. As aspas permanecem em `cast("Name", value)` e nos colchetes de uma
  classe base.
- Imports relativos (`from .module import …`, `from ..models import …`) são o
  padrão, e o `TID252` é ignorado no projeto inteiro.
- Mova os imports usados apenas para tipagem para um bloco `TYPE_CHECKING`
  (Ruff `TC001`/`TC003`).
- Comentários `noqa` são reservados a restrições inevitáveis do framework (por
  exemplo, `# noqa: ARG001` para parâmetros de callback do HA que precisam
  existir mas ficam sem uso). Documente o motivo na própria linha quando não for
  óbvio. Nunca silencie uma regra para "agradar o ruff" — corrija o código.

## Docstrings

- Toda classe, função e método públicos (incluindo `@property`) e todo
  `__init__` têm docstring. O Ruff garante isso com `D102`/`D107`.
- Uma única frase costuma bastar. Descreva o *contrato* ou o *porquê*, não a
  implementação óbvia.
- Docstring de módulo no topo de todo arquivo `.py`.
- Evite repetir o tipo — a assinatura já faz isso.
- As docstrings são escritas em pt-BR (veja "Idioma").

## Comentários

- O padrão é **nenhum comentário**. Adicione um somente quando o *porquê* não
  for óbvio pelo código: uma restrição oculta, um contorno, uma invariante
  sutil ou uma sobreposição deliberada do sistema de tipos.
- Nunca descreva *o que* o código faz — identificadores bem nomeados cuidam
  disso.
- **Nada de divisores de seção** como `# --- API payloads ---` para agrupar
  declarações relacionadas. Se um arquivo tem tantas seções que você sente
  falta de separadores visuais, divida-o em vários arquivos.

## Logging

- Cada módulo usa o `LOGGER` do pacote, definido em `const.py`
  (`LOGGER: Logger = getLogger(__package__)`); nunca chame
  `logging.getLogger(...)` de forma avulsa.
- As mensagens de log são escritas em inglês (veja "Idioma").
- Use **formatação `%` preguiçosa**, nunca f-strings — elas forçam a
  interpolação mesmo quando o nível está filtrado:

  ```python
  LOGGER.warning("Refresh failed: %s", exception)   # ✓
  LOGGER.warning(f"Refresh failed: {exception}")    # ✗
  ```

- Níveis:
  - `debug` — o que se repete a cada consulta: resumos, linhas ignoradas e falhas
    dentro do período de tolerância. Depois dele, o próprio coordinator registra a
    falha uma vez, e a volta também.
  - `info` — eventos únicos do ciclo de vida.
  - `warning` — uma condição recuperável que o usuário precisa conhecer e que não se
    repete a cada consulta.
  - `error` / `exception` — irrecuperável no ciclo atual; use `exception` com
    exceções capturadas dentro de blocos `except` para ter o traceback
    completo.
- Nunca registre segredos, nem URLs, formulários ou respostas inteiras. Quando a
  exceção original pode citá-los, levante a nossa com `from None`: com
  `from exception` o traceback ainda os imprime.
- O que os diagnósticos escondem também não vai para o log, a começar pelo número
  da instalação: os usuários anexam os dois a issues públicas.

## Mensagens de erro

- Formato: `"Failed to <verb> <object>: <cause>"`, em que `<cause>` é a exceção
  ou um motivo curto. Mantenha-as curtas e fáceis de achar com grep.
- As exceções próprias seguem a mesma hierarquia:
  `EnelSpApiClientError` (base) → `…CommunicationError` (timeout, conexão, DNS,
  status HTTP de erro), `…AuthenticationError` (só o formulário de login recusando
  as credenciais) e `…TokenRejectedError` (o servidor respondeu que não aceita um
  token). Encapsule os erros brutos do upstream na fronteira do cliente da API;
  tudo acima só captura a hierarquia própria.
- As mensagens citam o caminho da requisição, nunca a URL completa, e dizem o
  motivo mesmo quando a exceção original não tem texto, como num timeout.

## Coordinator e dados de runtime

- Todo o estado da API passa por `entry.runtime_data: EnelSpData`
  (`models/runtime_data.py`), que guarda só o que as entidades e os diagnósticos
  leem. Nunca guarde estado da integração em `hass.data`.
- Cada coordinator é tipado com o seu payload
  (`DataUpdateCoordinator["EnelSpPayload"]`) e recebe a entry e o cliente no
  construtor.
- O `EnelSpPortalCoordinator` usa `always_update=True`: a última consulta muda a
  cada resposta, e o preço da energia muda com o dia, mesmo com o portal fora do ar.
  O `EnelSpTariffCoordinator` usa `always_update=False`, porque o catálogo se compara
  por valor.
- Mapeamento de erros dentro de `_async_update_data`:
  - Erros do cliente devolvem os últimos dados conhecidos durante
    `FAILURE_GRACE_PERIOD` (24 h) e só viram `UpdateFailed` depois disso.
  - Erros de autenticação → `ConfigEntryAuthFailed` — o HA cancela as próximas
    atualizações e inicia o fluxo `SOURCE_REAUTH`.
  - Os dois levam uma `translation_key`, porque aparecem na página da integração.

## Config / options / diagnostics

- O `config_flow.py` contém os passos `user`, `reauth`, `reauth_confirm` e
  `reconfigure`, todos compartilhando um único `_async_validate` e o formulário de
  `flows/credentials_schema.py`.
- O `flows/options_flow.py` contém o `EnelSpOptionsFlow`, um
  `OptionsFlowWithReload`. Não registre um update listener: junto com o
  `async_update_reload_and_abort` ele recarrega a entry duas vezes. Novas chaves de
  opção entram no TypedDict `EnelSpOptionsData`, em
  `models/config/options_data.py`; o formulário grava números com casas decimais.
- Não há plataforma de Repairs. Ela só entra junto com um problema real que a
  integração detecte: `repairs.py` com o `async_create_fix_flow` e as strings da
  issue em `issues.<issue_id>` nos arquivos de tradução.
- O `diagnostics.py` retorna `EnelSpDiagnosticsPayload`, sem o título da entry, que é
  o login, e funciona também numa entry que falhou ao carregar. As chaves sensíveis
  entram na constante `TO_REDACT: frozenset[str]`.

## Traduções

- Dois locales: `en.json` e `pt-BR.json`. O `tests/test_translations.py`
  parametriza todos os locales e falha se os conjuntos de chaves aninhadas
  divergirem.
- As strings de opções ficam em `options.step.init`; as de fluxo, em
  `config.step.<step_id>`; os nomes das entidades, em
  `entity.<platform>.<key>.name`; os erros exibidos ao usuário, em
  `exceptions.<key>.message`. Todo campo de formulário tem uma `data_description`.
- `unknown` e `unavailable` são estados reservados do Home Assistant: nunca entram
  nas opções de um sensor de enum nem em `entity.<platform>.<key>.state`.

## Requisitos de publicação no HACS

O [Home Assistant Autopilot](https://github.com/marketplace/actions/home-assistant-autopilot) valida o
formato do repositório a cada push: o `hassfest`, as checagens de catálogo do
[Home Assistant Marketplace](https://contributors.home-assistant.io/marketplace/), o `hacs.json` e
as versões que ele declara. O [HACS action](https://hacs.xyz/docs/publish/action)
oficial e o [hassfest](https://developers.home-assistant.io/blog/2020/04/16/hassfest/)
também rodam como jobs próprios no `ci.yml`, sem chaves `ignore`, porque o
catálogo padrão do HACS pede os runs deles na submissão. Todas as checagens
precisam ficar verdes:

- **Uma integração por repositório**, localizada em
  `custom_components/<domain>/`.
- `manifest.json` deve declarar `domain`, `name`, `version`, `documentation`,
  `issue_tracker`, `codeowners`. A chave `version` é **obrigatória para
  integrações custom** (omita-a apenas em integrações do core) e precisa ser
  interpretável como `AwesomeVersion` — CalVer ou SemVer.
- `manifest.json` também declara `integration_type`. JSON não aceita
  comentários, então a escolha fica registrada aqui: esta integração usa `hub`
  porque uma config entry representa uma conta de cliente que expõe um
  dispositivo por instalação.
- `hacs.json`, na raiz do repositório, fixa a versão mínima do core do HA pela
  chave `homeassistant`, igual à do `pyproject.toml` (veja `CLAUDE.md`).
- `hacs.json` declara `"country": ["BR"]` (ISO 3166-1 alpha-2). Um usuário do
  HACS que configura outro país deixa de ver este repositório na loja; a
  Enel São Paulo só atende o Brasil, e é essa chave que define o idioma do
  repositório (veja "Idioma").
- Os assets de marca ficam em `custom_components/<domain>/brand/` — `icon.png`,
  `logo.png` (+ variantes `@2x`). O Home Assistant serve esse diretório
  diretamente da integração, antes do CDN do
  [home-assistant/brands](https://github.com/home-assistant/brands), portanto
  nenhuma submissão ao brands é necessária. O diretório só aceita as imagens
  que o Home Assistant usa: o hassfest rejeita qualquer outro arquivo nele. A
  origem é o logotipo vetorial que a área do cliente exibe
  (`https://www.enel.com.br/content/dam/enel-br/pt-saopaulo/private-area/icons/enel-logo.svg`),
  rasterizado sobre fundo transparente, recortado até o conteúdo e
  redimensionado com filtro Lanczos; o ícone mantém o logotipo em 90 % do
  quadrado.
- Um `README.md` na raiz do repositório é obrigatório; o HACS o exibe como a
  descrição da integração. O cabeçalho dele segue o layout abaixo.

O [release-autopilot](https://github.com/roquerodrigo/release-autopilot) cria a tag de
release a cada merge do pull request de release na `main`; o HACS mostra
aos usuários as cinco releases mais recentes do GitHub, então mantenha o
changelog fácil de pesquisar.

## Cabeçalho do README

O `README.md` abre com o título (o `name` do `hacs.json`) e, logo abaixo, o
bloco de badges e o botão do Marketplace entre os marcadores
`ha-marketplace:exclude`, que escondem o bloco na página do repositório dentro
do Home Assistant:

```markdown
# Enel São Paulo

<!-- ha-marketplace:exclude-start -->
[![CI](https://github.com/roquerodrigo/<repo>/actions/workflows/ci.yml/badge.svg)](https://github.com/roquerodrigo/<repo>/actions/workflows/ci.yml)
[![GitHub release](https://img.shields.io/github/v/release/roquerodrigo/<repo>)](https://github.com/roquerodrigo/<repo>/releases/latest)
[![Sponsor](https://img.shields.io/badge/Sponsor-%E2%9D%A4-db61a2?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/roquerodrigo)

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=roquerodrigo&repository=<repo>&category=integration)
<!-- ha-marketplace:exclude-end -->
```

- `owner=` é sempre `roquerodrigo`; `repository=` é o nome do repositório.
- O redirecionamento `hacs_repository` abre o Marketplace.
- Não há separador `---` depois do cabeçalho: no Marketplace os badges somem,
  e a linha abriria a página.
- Instalação, Contribuindo e Licença também ficam entre os marcadores. Os
  títulos não ganham âncoras no Marketplace, então o texto visível nunca
  depende de um link `#âncora`.

## Quality scale

- `quality_scale.yaml` é **opcional**, e este repositório não tem um. Ele só é
  exigido quando `manifest.json` declara um nível de `quality_scale` — e, nesse
  caso, toda afirmação nele precisa ser honesta (`done` somente quando a regra
  está de fato implementada; use `todo`/`exempt` nos demais casos).
- O objetivo é aplicar as [regras Bronze/Silver/Gold](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
  que forem pertinentes à integração; Platinum é uma aspiração, não um gate de
  revisão.

## Hooks de pre-commit

O `pre-commit` é uma dependência de desenvolvimento (`pyproject.toml`), e o
`.pre-commit-config.yaml` executa ruff format, ruff check e mypy como **hooks
locais por meio de `uv run`**, de modo que todo commit usa exatamente as versões
das ferramentas fixadas em `pyproject.toml`/`uv.lock` — as mesmas que o CI
resolve. Nunca troque esses hooks por versões espelhadas (`ruff-pre-commit`,
`mirrors-mypy`): um hook espelhado carrega o próprio pin de versão, que se
afasta silenciosamente do pin do projeto. Instale uma vez por clone:

```bash
pre-commit install
```

O hook executa, a cada commit, os mesmos gates de lint do CI. Só o ignore em um
`git commit --no-verify` de emergência, e reexecute imediatamente
`scripts/lint` (ou os comandos diretos equivalentes).

## Conventional commits

Todos os commits seguem o [Conventional Commits](https://www.conventionalcommits.org/),
que o `release-autopilot` interpreta para incrementar a versão e escrever as notas
da release e o `CHANGELOG.md`:

| Tipo | Significado | Incremento |
|---|---|---|
| `feat` | Nova funcionalidade | minor |
| `fix` | Correção de bug | patch |
| `perf` | Melhoria de desempenho | patch |
| `deps` | Atualização de dependência | patch |
| `docs` | Somente documentação | nenhum |
| `refactor` | Refatoração sem mudança de comportamento | nenhum |
| `test` | Mudança apenas em testes | nenhum |
| `ci` | Mudança de CI / ferramentas | nenhum |
| `chore` | Qualquer outra coisa (raro) | nenhum |

- Assunto: modo imperativo, em minúsculas, sem ponto final, **em pt-BR**. O
  tipo e o escopo permanecem em inglês, porque é deles que o `release-autopilot`
  deriva a versão.
- Use escopos quando forem úteis:
  `fix(sensor): mapeia valores de interface fora do enum para None`.
- Um rodapé `BREAKING CHANGE:` (ou `!` após o tipo) incrementa a versão major.

## Lint e verificação

- A configuração do Ruff fica em `pyproject.toml` (`[tool.ruff]`), com `select = ["ALL"]`.
- A configuração do mypy fica em `pyproject.toml` (`[tool.mypy]`). Execute os
  dois com `uv run ruff check .` e `uv run mypy`.
- Após cada mudança, execute `uv run ruff format --check .`,
  `uv run ruff check .`, `uv run mypy` e
  `uv run pytest`. Os dois gates espelham o CI. `scripts/lint` é um wrapper
  fino que apenas encadeia esses quatro comandos — executá-lo ou executar os
  comandos diretamente é equivalente; o wrapper existe para que CI,
  documentação e hábitos locais compartilhem uma única fonte da verdade.
- Os testes ficam em `tests/`, espelhando o layout de produção, e o
  `tests/test_compatibility.py` fixa o contrato com as instalações existentes. O gate
  de 90 % de cobertura (`pyproject.toml`, `[tool.pytest.ini_options]`) impede que código
  sem teste entre. Quando um teste exercita um estado impossível sob os novos
  tipos, atualize-o ou remova-o — nunca enfraqueça o tipo para satisfazer o
  teste.
