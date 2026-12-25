"""Constantes do enel_sp."""

from datetime import timedelta
from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

DOMAIN = "enel_sp"
ATTRIBUTION = "Data provided by Enel Distribuição São Paulo"

ACCOUNTS_BASE_URL = "https://accounts.enel.com"
IDENTITY_GATEWAY_URL = "https://exp-generate-token-pro.de-c1.eu1.cloudhub.io/api"
SERVICES_BASE_URL = "https://integration-latam-prod.enel.com"
APP_OIDC_CLIENT_ID = "dtp9FgNPJbCFF4jQVP0QwbyFk54a"
APP_REDIRECT_URI = "enelfd://socialwebview"
APP_SOURCE_CHANNEL = "ENEL_SP_APP_BRA"
# Credenciais públicas embutidas no app oficial; não identificam o cliente.
APP_SERVICES_CLIENT_ID = "df3574623a724c829ec2343572291180"
APP_SERVICES_CLIENT_SECRET = "a34cc0826c7047c5851DaA837A0979Ca"  # noqa: S105

CURRENCY_BRAZILIAN_REAL = "BRL"
ENERGY_PRICE_UNIT = f"{CURRENCY_BRAZILIAN_REAL}/kWh"

ANEEL_DATASTORE_URL = "https://dadosabertos.aneel.gov.br/api/3/action/datastore_search"
ANEEL_TARIFFS_RESOURCE_ID = "fcf2906c-7c32-4b9b-a637-054e7a5234f4"
ANEEL_BANDEIRA_TARIFARIA_RESOURCE_ID = "0591b8f6-fe54-437b-b72b-1aa2efd46e42"
ENEL_SP_CNPJ = "61695227000193"
TARIFF_UPDATE_INTERVAL_SECONDS = 6 * 3600

DEFAULT_SCAN_INTERVAL_SECONDS = 3600
MIN_SCAN_INTERVAL_SECONDS = 300
FAILURE_GRACE_PERIOD = timedelta(hours=24)
