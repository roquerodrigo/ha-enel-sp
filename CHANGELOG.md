# Changelog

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
