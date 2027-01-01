# Changelog

## [2.1.0](https://github.com/roquerodrigo/ha-enel-sp/compare/v2.0.0...v2.1.0) (2027-01-01)

Contas novas passam a aparecer sem que seja preciso abrir o site ou o aplicativo da Enel, e um novo sensor mostra quando o histórico foi atualizado.

### Novidades

- Cada instalação ganha o sensor de diagnóstico Processamento das contas, com o dia em que a Enel atualizou o histórico, o que ajuda a identificar dados antigos. ([#54](https://github.com/roquerodrigo/ha-enel-sp/pull/54))

### Correções

- Contas novas não apareciam nos sensores nem no painel de Energia até que o site ou o aplicativo da Enel fosse aberto. ([#54](https://github.com/roquerodrigo/ha-enel-sp/pull/54))

## [2.0.0](https://github.com/roquerodrigo/ha-enel-sp/compare/v1.2.0...v2.0.0) (2026-12-26)

Esta versão exige o Home Assistant 2026.12.3, mantém a sessão em falhas passageiras e corrige problemas nas estatísticas de energia.

### Mudanças incompatíveis

- A integração passa a exigir o Home Assistant 2026.12.3 ou mais recente; atualize o Home Assistant antes de instalar esta versão. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))

### Melhorias

- Falhas ao consultar o portal da Enel ou a ANEEL passam a ser exibidas no idioma do Home Assistant. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Falhas temporárias que a integração consegue tolerar deixam de gerar avisos no log a cada consulta. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Os campos dos formulários de configuração e de opções passam a ter descrições. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Os sensores de situação da conta e de bandeira tarifária deixam de listar unknown no atributo options. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Os sensores passam a expor o atributo icon. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- A integração passa a informar ao Home Assistant suas categorias de energia e sua conectividade em nuvem. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))

### Correções

- Quedas de rede e limites de acesso deixam de descartar a sessão salva ou de pedir a senha sem necessidade. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Leituras, consumos e valores não informados aparecem como desconhecidos em vez de 0, evitando distorções nas estatísticas. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Contas corrigidas ou publicadas com atraso passam a atualizar as estatísticas, preservando ajustes manuais nos meses sem alteração. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Uma conta ilegível ou uma instalação com falha deixa de impedir a atualização das demais. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- O preço da energia passa a acompanhar a virada do mês mesmo com o portal da Enel fora do ar. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Alterar as credenciais ou as opções passa a recarregar a integração uma única vez. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- O número da instalação deixa de aparecer no log. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- O arquivo salvo com o nome e o endereço do cliente passa a ter acesso restrito. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Os diagnósticos podem ser baixados mesmo quando a integração não consegue iniciar. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Dispositivos de instalações que deixaram de existir podem ser excluídos mesmo com a integração parada. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))
- Uma instalação excluída que volta a aparecer no portal recupera os sensores sem recarregar a integração. ([#52](https://github.com/roquerodrigo/ha-enel-sp/pull/52))

## [1.2.0](https://github.com/roquerodrigo/ha-enel-sp/compare/v1.1.4...v1.2.0) (2026-12-19)

O login com a Enel voltou a funcionar pelo fluxo do app oficial, com sessão mantida entre reinícios e novo sensor de última consulta ao portal.

### Novidades

- Novo sensor de diagnóstico "Última consulta ao portal" em cada instalação, que mostra quando a Enel entregou os dados exibidos e permite perceber dados desatualizados durante uma indisponibilidade. ([#47](https://github.com/roquerodrigo/ha-enel-sp/pull/47))
- A sessão com a Enel passa a ser guardada entre reinícios, evitando novo login com a senha enquanto a sessão puder ser renovada. ([#50](https://github.com/roquerodrigo/ha-enel-sp/pull/50))

### Correções

- O login voltou a funcionar: a integração passou a autenticar pelo fluxo do app oficial da Enel, que não exige captcha, e as entradas existentes voltam a atualizar sem reconfiguração. ([#45](https://github.com/roquerodrigo/ha-enel-sp/pull/45))
- O formulário de configuração e o README deixam de citar o CPF como login, pois a Enel aceita apenas e-mail ou celular e recusava o CPF. ([#48](https://github.com/roquerodrigo/ha-enel-sp/pull/48))

## [1.1.4](https://github.com/roquerodrigo/ha-enel-sp/compare/v1.1.3...v1.1.4) (2026-12-06)

### Correções

- As contas novas passam a aparecer sem que o cliente precise abrir o portal; antes, os sensores ficavam presos na última conta vista no portal. ([#40](https://github.com/roquerodrigo/ha-enel-sp/pull/40))
- A conta com situação "Em Compensação" passa a aparecer como "Paga" em vez de "Desconhecida" e deixa de entrar no valor e na quantidade de contas em aberto. ([#40](https://github.com/roquerodrigo/ha-enel-sp/pull/40))

## [1.1.3](https://github.com/roquerodrigo/ha-enel-sp/compare/v1.1.2...v1.1.3) (2026-11-26)

### Correções

- A integração deixa de ser recusada na validação do catálogo padrão do HACS, pois o diretório de marca agora contém apenas imagens; os ícones e logos continuam os mesmos. ([#37](https://github.com/roquerodrigo/ha-enel-sp/pull/37))

## [1.1.2](https://github.com/roquerodrigo/ha-enel-sp/compare/v1.1.1...v1.1.2) (2026-11-24)

### Melhorias

- No diagnóstico, as instalações passam a ser listadas em vez de indexadas pelo número da instalação. ([#32](https://github.com/roquerodrigo/ha-enel-sp/pull/32))

### Correções

- O diagnóstico deixou de expor em claro o login da conta, o número da instalação e as datas de entrada e saída do imóvel; esses dados agora são redigidos. ([#32](https://github.com/roquerodrigo/ha-enel-sp/pull/32))

## [1.1.1](https://github.com/roquerodrigo/ha-enel-sp/compare/v1.1.0...v1.1.1) (2026-11-08)

A inicialização da integração ficou bem mais rápida, com os últimos dados salvos e a consulta ao portal em segundo plano.

### Melhorias

- A inicialização usa os últimos dados salvos e consulta o portal em segundo plano, caindo de cerca de 15 para 1,2 segundo. ([#25](https://github.com/roquerodrigo/ha-enel-sp/pull/25))

### Correções

- A integração carrega com os dados salvos quando o portal está fora do ar na inicialização, em vez de repetir o setup. ([#25](https://github.com/roquerodrigo/ha-enel-sp/pull/25))
- Logins simultâneos no portal deixam de interferir uns nos outros. ([#25](https://github.com/roquerodrigo/ha-enel-sp/pull/25))

## [1.1.0](https://github.com/roquerodrigo/ha-enel-sp/compare/v1.0.0...v1.1.0) (2026-09-24)


### Funcionalidades

* **sensor:** adiciona o preço da energia com tarifa, bandeira e tributos ([0ce624d](https://github.com/roquerodrigo/ha-enel-sp/commit/0ce624d5c89ad5c3b45ef3023723cf933fd1ae91))


### Dependências de desenvolvimento

* **deps-dev:** bump ruff in the python-deps group ([77f0365](https://github.com/roquerodrigo/ha-enel-sp/commit/77f03652748c583c7d6b301f65d3953e7f350fb1))


### Integração contínua

* adiciona a análise do CodeQL ([784f81e](https://github.com/roquerodrigo/ha-enel-sp/commit/784f81e14f4d16144e8ee4fb82824d70c509eeb3))

## 1.0.0 (2026-09-20)


### Funcionalidades

* integração da Enel São Paulo para o Home Assistant: um dispositivo por instalação ativa, com sensores da conta mais recente, das contas em aberto, da leitura do medidor e da bandeira tarifária
* estatísticas de longo prazo de energia e custo a partir dos meses faturados
* login SAML pela conta Enel, com reautenticação e reconfiguração pela interface
