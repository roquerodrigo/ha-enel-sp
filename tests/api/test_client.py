import asyncio
import base64
import hashlib
import json
import socket
import time
import traceback
from contextlib import asynccontextmanager
from datetime import date
from typing import NamedTuple
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import aiohttp
import pytest
from yarl import URL

from custom_components.enel_sp.api import (
    EnelSpApiClient,
    EnelSpApiClientAuthenticationError,
    EnelSpApiClientCommunicationError,
    EnelSpApiClientError,
)
from custom_components.enel_sp.api.client import REQUEST_TIMEOUT_SECONDS
from custom_components.enel_sp.const import (
    ACCOUNTS_BASE_URL,
    APP_REDIRECT_URI,
    IDENTITY_GATEWAY_URL,
    SERVICES_BASE_URL,
)
from custom_components.enel_sp.models import (
    EnelSpBillStatus,
    EnelSpTariffFlag,
    EnelSpTokens,
)

from ..conftest import ACTIVE_INSTALLATION

AUTHORIZE_URL = f"{ACCOUNTS_BASE_URL}/oauth2/authorize"
LOGIN_PAGE_URL = f"{ACCOUNTS_BASE_URL}/authenticationendpoint/login.do"
COMMONAUTH_URL = f"{ACCOUNTS_BASE_URL}/commonauth"
TENANT_AUTHORIZE_URL = f"{ACCOUNTS_BASE_URL}/t/carbon.super/oauth2/authorize"
TOKEN_URL = f"{IDENTITY_GATEWAY_URL}/tokenUid/Get"
REFRESH_URL = f"{IDENTITY_GATEWAY_URL}/refreshTokenUid/Get"
SERVICES_TOKEN_URL = f"{SERVICES_BASE_URL}/exp-autenticar-aux-pro/api/token"
SERVICES_URL = f"{SERVICES_BASE_URL}/exp-portalsp-pro/api"
LOGIN_URL = f"{SERVICES_URL}/getloginv2"
PORTAL_INFO_URL = f"{SERVICES_URL}/portalinfo"
USAGE_HISTORY_URL = f"{SERVICES_URL}/usagehistory"
COMPOSITION_URL = f"{SERVICES_BASE_URL}/exp-portalweb-pro/api/validatecomposicaofatura"

ENEL_ID = "6f1a2b3c-0000-4000-8000-000000000000"
PASSWORD_LOGIN = [
    AUTHORIZE_URL,
    COMMONAUTH_URL,
    TENANT_AUTHORIZE_URL,
    TOKEN_URL,
    SERVICES_TOKEN_URL,
]


SAVED_EXPIRED_TOKENS = EnelSpTokens(
    enel_id=ENEL_ID,
    refresh_token="refresh-9",
    services_token="old.services.token",
    services_token_expires_at=1.0,
)


def _jwt(claims: dict) -> str:
    def encode(value: dict) -> str:
        return (
            base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()
        )

    return f"{encode({'alg': 'none'})}.{encode(claims)}.signature"


ID_TOKEN = _jwt({"sub": ENEL_ID, "exp": 4_000_000_000})


def _services_token(expires_at: float) -> str:
    return _jwt({"jti": str(uuid4()), "exp": int(expires_at)})


ACCOUNT = {
    "Header": {"IdPeticion": "x"},
    "Body": {
        "E_RESULT": "",
        "E_MSG": "",
        "E_NOME": "Maria",
        "E_SOBRENOME": "Silva",
        "E_BANDEIRA": "AMARELA",
        "ET_INST": [
            {
                "ANLAGE": "0123456789",
                "APELIDO": "Casa ",
                "ENDERECO": "R Exemplo, 100",
                "PARTNER": "0012345678",
                "VERTRAG": "0098765432",
                "VKONT": "123456789012",
                "NIVEL_TENSAO": "BT",
                "SERIE": "000000000012345678",
                "EINZDAT": "20250801",
                "AUSZDAT": "99991231",
            },
            {
                "ANLAGE": "0100000001",
                "APELIDO": "",
                "ENDERECO": "Av Antiga, 1",
                "PARTNER": "0012345678",
                "VERTRAG": "0011111111",
                "VKONT": "123456789099",
                "NIVEL_TENSAO": "BT",
                "SERIE": "",
                "EINZDAT": "20190101",
                "AUSZDAT": "20211231",
            },
            {"APELIDO": "no installation number"},
        ],
    },
}


def _history_row(period: str, amount: float, consumption: float, reading: float):
    return {
        "BILLING_PERIOD": period,
        "VALOR_TOTAL": amount,
        "VALOR_CONSUMO": consumption,
        "VALOR_DIAS": 30,
        "VALOR_CONSUMO_DIA": consumption / 30,
        "VENCIMENTO": "20260915",
        "STATUS": "Paga",
        "VALOR_LEIT_PER1": reading,
        "VALOR_ICMS": "18",
        "VALOR_ICMS_FAT": 50.25,
        "VALOR_DIAS_FAT": 236.81,
        "VALOR_IMPO": 20.15,
        "VALOR_JUROS": "0.68",
    }


PORTAL_INFO = {
    "Header": {"IdPeticion": "x"},
    "Body": {"E_RESULT": "", "E_MSG": "", "ET_CONTAS": []},
}


USAGE_HISTORY = {
    "Header": {"IdPeticion": "x"},
    "Body": {
        "E_RESULT": "",
        "E_MSG": "",
        "ET_HISTORICO": [
            _history_row("2026/08", 290.70, 300, 4600),
            _history_row("2026/06", 350.10, 350, 3900),
            _history_row("2026/07", 420.80, 400, 4300),
            {"BILLING_PERIOD": "", "VALOR_TOTAL": 1},
        ],
    },
}


BILL_COMPOSITION = {
    "Header": {"IdPeticion": "x"},
    "Body": {
        "E_RESULT": "",
        "E_MSG": "",
        "ET_COMPOSICAO": [
            {
                "BILLING_PERIOD": "08/2026",
                "ENERGIA": 84.21,
                "DISTRIBUICAO": 62.12,
                "TRANSMISSAO": 18.94,
                "ENCARGOS": 59.56,
                "TRIBUTOS": 68.94,
                "DEMAIS_ITENS": 0.29,
                "PERDAS": 14.39,
            },
            {"BILLING_PERIOD": "2026/07", "ENERGIA": 1},
        ],
    },
}


class FakeCall(NamedTuple):
    method: str
    url: str
    data: dict | None
    json: dict | None
    headers: dict


def _response(
    body: str = "", *, status: int = 200, location: str | None = None
) -> MagicMock:
    response = MagicMock()
    response.status = status
    response.headers = {} if location is None else {"Location": location}
    response.text = AsyncMock(return_value=body)

    return response


def _redirect(location: str) -> MagicMock:
    return _response(status=302, location=location)


class FakeEnel:
    """Roteia as requisições como o provedor de identidade e os serviços fazem."""

    def __init__(self, *, accept_credentials: bool = True) -> None:
        self.accept_credentials = accept_credentials
        self.idp_session = False
        self.state = ""
        self.refresh_tokens_issued = 0
        self.valid_refresh_token: str | None = None
        self.services_token_lifetime = 3600.0
        self.rejected_services_calls = 0
        self.rejection_status = 401
        self.id_token = ID_TOKEN
        self.account = ACCOUNT
        self.portal_info = PORTAL_INFO
        self.usage_history = USAGE_HISTORY
        self.rebuilt_usage_history: dict | None = None
        self.bill_composition = BILL_COMPOSITION
        self.calls: list[FakeCall] = []
        self.routes = {
            AUTHORIZE_URL: self._authorize,
            COMMONAUTH_URL: self._commonauth,
            TENANT_AUTHORIZE_URL: self._tenant_authorize,
            TOKEN_URL: self._token,
            REFRESH_URL: self._refresh,
            SERVICES_TOKEN_URL: self._services_token,
            LOGIN_URL: lambda _call: self._service(self.account),
            PORTAL_INFO_URL: self._portal_info,
            USAGE_HISTORY_URL: lambda _call: self._service(self.usage_history),
            COMPOSITION_URL: lambda _call: self._service(self.bill_composition),
        }

    async def request(self, method, url, **kwargs):
        assert kwargs["allow_redirects"] is False
        path = str(URL(url).with_query(None))
        call = FakeCall(method, path, kwargs["data"], kwargs["json"], kwargs["headers"])
        self.calls.append(call)
        if path == AUTHORIZE_URL:
            self.authorize_query = URL(url).query
            self.state = self.authorize_query["state"]

        handler = self.routes.get(path)

        return handler(call) if handler else _response(status=404)

    def _app_redirect(self) -> MagicMock:
        return _redirect(
            f"{APP_REDIRECT_URI}?code=code-123&state={self.state}&session_state=x"
        )

    def _authorize(self, _call):
        if self.idp_session:
            return self._app_redirect()

        return _redirect(f"{LOGIN_PAGE_URL}?sessionDataKey=key-123&type=oidc")

    def _commonauth(self, _call):
        self.idp_session = True
        if self.accept_credentials:
            return _redirect(f"{TENANT_AUTHORIZE_URL}?sessionDataKey=key-123")

        return _redirect(
            f"{LOGIN_PAGE_URL}?authFailure=true&authFailureMsg=login.fail.message"
        )

    def _tenant_authorize(self, _call):
        return self._app_redirect()

    def _issue_user_tokens(self) -> MagicMock:
        self.refresh_tokens_issued += 1
        self.valid_refresh_token = f"refresh-{self.refresh_tokens_issued}"

        return _response(
            json.dumps(
                {"id_token": self.id_token, "refresh_token": self.valid_refresh_token}
            )
        )

    def _token(self, _call):
        return self._issue_user_tokens()

    def _refresh(self, call):
        if call.json["refresh_token"] != self.valid_refresh_token:
            return _response('{"error": "invalid_grant"}', status=400)

        return self._issue_user_tokens()

    def _services_token(self, _call):
        token = _services_token(time.time() + self.services_token_lifetime)

        return _response(json.dumps({"access_token": token}))

    def _service(self, body: dict):
        if self.rejected_services_calls:
            self.rejected_services_calls -= 1

            return _response(
                '{"message": "Token expirado."}', status=self.rejection_status
            )

        return _response(json.dumps(body))

    def _portal_info(self, _call):
        if self.rebuilt_usage_history is not None:
            self.usage_history = self.rebuilt_usage_history

        return self._service(self.portal_info)

    def calls_to(self, url: str) -> list[FakeCall]:
        return [call for call in self.calls if call.url == url]

    def urls(self) -> list[str]:
        return [call.url for call in self.calls]


def _session(handler) -> MagicMock:
    @asynccontextmanager
    async def _request(method, url, **kwargs):
        yield await handler(method, url, **kwargs)

    session = MagicMock()
    session.request = _request

    return session


def _client(fake: FakeEnel) -> EnelSpApiClient:
    return EnelSpApiClient(
        username="user@example.com", password="p", session=_session(fake.request)
    )


def _client_with_tokens(fake: FakeEnel, tokens: EnelSpTokens | None):
    saved: list[EnelSpTokens] = []

    async def _save(new_tokens: EnelSpTokens) -> None:
        saved.append(new_tokens)

    client = EnelSpApiClient(
        username="user@example.com",
        password="p",
        session=_session(fake.request),
        tokens=tokens,
        on_tokens_changed=_save,
    )

    return client, saved


async def _never_answers(*_args, **_kwargs):
    await asyncio.Event().wait()


def _failing_client(side_effect: BaseException) -> EnelSpApiClient:
    return EnelSpApiClient(
        username="u",
        password="p",
        session=_session(AsyncMock(side_effect=side_effect)),
    )


def _override(fake: FakeEnel, url: str, response: MagicMock) -> None:
    fake.routes[url] = lambda _call: response


def test_communication_error_is_api_error():
    assert issubclass(EnelSpApiClientCommunicationError, EnelSpApiClientError)


def test_auth_error_is_api_error():
    assert issubclass(EnelSpApiClientAuthenticationError, EnelSpApiClientError)


async def test_login_walks_the_app_flow_in_order():
    fake = FakeEnel()

    await _client(fake).async_login()

    assert fake.urls() == [*PASSWORD_LOGIN, LOGIN_URL]


async def test_login_uses_pkce_with_the_app_client():
    fake = FakeEnel()
    await _client(fake).async_login()
    query = fake.authorize_query
    verifier = fake.calls_to(TOKEN_URL)[0].json["code_verifier"]

    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )

    assert query["code_challenge"] == challenge
    assert query["code_challenge_method"] == "S256"
    assert query["client_id"] == "dtp9FgNPJbCFF4jQVP0QwbyFk54a"
    assert query["redirect_uri"] == APP_REDIRECT_URI
    assert query["response_type"] == "code"
    assert query["scope"] == "openid"
    assert query["nonce"]


async def test_login_exchanges_the_authorization_code():
    fake = FakeEnel()
    await _client(fake).async_login()

    body = fake.calls_to(TOKEN_URL)[0].json

    assert body["code"] == "code-123"
    assert body["redirect_uri"] == APP_REDIRECT_URI
    assert body["Source_Channel"] == "ENEL_SP_APP_BRA"


async def test_login_posts_the_credentials_with_the_session_key():
    fake = FakeEnel()

    await _client(fake).async_login()

    assert fake.calls_to(COMMONAUTH_URL)[0].data == {
        "username": "user@example.com",
        "password": "p",
        "sessionDataKey": "key-123",
        "tocommonauth": "true",
    }


async def test_login_skips_the_credentials_when_the_idp_session_is_alive():
    fake = FakeEnel()
    fake.idp_session = True

    await _client(fake).async_login()

    assert fake.calls_to(COMMONAUTH_URL) == []
    assert fake.calls_to(TOKEN_URL)


async def test_login_opens_the_services_session_with_the_id_token():
    fake = FakeEnel()
    await _client(fake).async_login()

    call = fake.calls_to(SERVICES_TOKEN_URL)[0]

    assert call.json == {"jwks-base64": ID_TOKEN}
    assert call.headers["client_id"] == "df3574623a724c829ec2343572291180"
    assert call.headers["client_secret"]


async def test_login_identifies_as_the_app():
    fake = FakeEnel()
    await _client(fake).async_login()

    for call in fake.calls:
        assert call.headers["User-Agent"] == "Dart/3.6 (dart:io)"
        assert call.headers["source_channel"] == "ENEL_SP_APP_BRA"
        assert call.headers["touchpoint"] == "APP"


async def test_login_loads_the_account_by_enel_id():
    fake = FakeEnel()
    await _client(fake).async_login()

    call = fake.calls_to(LOGIN_URL)[0]

    assert call.json["Header"]["Funcionalidad"] == "getloginv2"
    assert call.json["Body"] == {
        "I_CANAL": "ZINT",
        "I_ENELID": ENEL_ID,
        "I_BANDEIRA": "X",
    }
    assert call.headers["enel-jwt-token"].count(".") == 2
    assert call.headers["tid"] == call.json["Header"]["IdPeticion"]
    assert len(call.headers["sid"]) == 36


async def test_login_returns_the_account():
    account = await _client(FakeEnel()).async_login()

    assert account.enel_id == ENEL_ID
    assert account.name == "Maria Silva"
    assert account.tariff_flag is EnelSpTariffFlag.YELLOW
    assert [i.number for i in account.installations] == ["0123456789", "0100000001"]
    assert [i.number for i in account.active_installations] == ["0123456789"]


async def test_login_parses_the_installation_fields():
    account = await _client(FakeEnel()).async_login()

    installation = account.installations[0]

    assert installation.nickname == "Casa"
    assert installation.name == "Casa"
    assert installation.meter_serial == "12345678"
    assert installation.partner == "0012345678"
    assert installation.contract == "0098765432"
    assert installation.contract_account == "123456789012"
    assert account.installations[1].name == "0100000001"


async def test_login_rejected_raises_auth_error():
    with pytest.raises(EnelSpApiClientAuthenticationError, match="rejected"):
        await _client(FakeEnel(accept_credentials=False)).async_login()


async def test_login_without_session_key_raises_api_error():
    fake = FakeEnel()
    _override(fake, AUTHORIZE_URL, _redirect(f"{LOGIN_PAGE_URL}?type=oidc"))

    with pytest.raises(
        EnelSpApiClientError,
        match=r"did not start a session, got HTTP 302 to accounts\.enel\.com/"
        r"authenticationendpoint/login\.do$",
    ):
        await _client(fake).async_login()


async def test_login_without_redirect_reports_nowhere():
    fake = FakeEnel()
    _override(fake, AUTHORIZE_URL, _response("<html></html>"))

    with pytest.raises(EnelSpApiClientError, match="got HTTP 200 to nowhere"):
        await _client(fake).async_login()


async def test_login_leaving_the_identity_provider_raises_api_error():
    fake = FakeEnel()
    _override(fake, TENANT_AUTHORIZE_URL, _redirect("https://elsewhere.example/x?a=1"))

    with pytest.raises(
        EnelSpApiClientError,
        match=r"did not return to the app, got HTTP 302 to elsewhere\.example/x$",
    ):
        await _client(fake).async_login()


async def test_login_redirect_loop_raises_api_error():
    fake = FakeEnel()
    _override(fake, TENANT_AUTHORIZE_URL, _redirect(TENANT_AUTHORIZE_URL))

    with pytest.raises(EnelSpApiClientError, match="did not return to the app"):
        await _client(fake).async_login()

    assert len(fake.calls_to(TENANT_AUTHORIZE_URL)) == 5


async def test_login_with_a_foreign_state_raises_api_error():
    fake = FakeEnel()
    _override(
        fake, TENANT_AUTHORIZE_URL, _redirect(f"{APP_REDIRECT_URI}?code=c&state=x")
    )

    with pytest.raises(EnelSpApiClientError, match="no valid code"):
        await _client(fake).async_login()


async def test_login_without_code_raises_api_error():
    fake = FakeEnel()
    fake.routes[TENANT_AUTHORIZE_URL] = lambda _call: _redirect(
        f"{APP_REDIRECT_URI}?error=access_denied&state={fake.state}"
    )

    with pytest.raises(EnelSpApiClientError, match="no valid code"):
        await _client(fake).async_login()


async def test_login_without_id_token_raises_api_error():
    fake = FakeEnel()
    _override(fake, TOKEN_URL, _response('{"refresh_token": "r"}'))

    with pytest.raises(EnelSpApiClientError, match="user tokens: no id_token"):
        await _client(fake).async_login()


async def test_login_with_rejected_code_is_not_a_credentials_error():
    fake = FakeEnel()
    _override(fake, TOKEN_URL, _response("", status=401))

    with pytest.raises(EnelSpApiClientError, match="tokenUid/Get: HTTP 401") as error:
        await _client(fake).async_login()

    assert not isinstance(error.value, EnelSpApiClientAuthenticationError)


async def test_login_with_rejected_id_token_is_not_a_credentials_error():
    fake = FakeEnel()
    _override(fake, SERVICES_TOKEN_URL, _response("", status=401))

    with pytest.raises(EnelSpApiClientError, match="token: HTTP 401") as error:
        await _client(fake).async_login()

    assert not isinstance(error.value, EnelSpApiClientAuthenticationError)


async def test_login_with_an_id_token_without_a_subject_raises_api_error():
    fake = FakeEnel()
    fake.id_token = _jwt({"exp": 4_000_000_000})

    with pytest.raises(EnelSpApiClientError, match="names nobody"):
        await _client(fake).async_login()


async def test_login_without_services_token_raises_api_error():
    fake = FakeEnel()
    _override(fake, SERVICES_TOKEN_URL, _response("{}"))

    with pytest.raises(EnelSpApiClientError, match="no access_token"):
        await _client(fake).async_login()


@pytest.mark.parametrize("token", ["not-a-jwt", "a.!!!.c", "a.W10.c"])
async def test_login_with_unreadable_id_token_raises_api_error(token):
    fake = FakeEnel()
    fake.id_token = token

    with pytest.raises(EnelSpApiClientError, match="token"):
        await _client(fake).async_login()


async def test_get_account_logs_in_first():
    fake = FakeEnel()

    account = await _client(fake).async_get_account()

    assert account.enel_id == ENEL_ID
    assert fake.urls() == [*PASSWORD_LOGIN, LOGIN_URL]


async def test_get_account_reuses_a_valid_token():
    fake = FakeEnel()
    client = _client(fake)
    await client.async_login()

    await client.async_get_account()

    assert fake.urls() == [*PASSWORD_LOGIN, LOGIN_URL, LOGIN_URL]


async def test_expired_token_is_renewed_with_the_refresh_token():
    fake = FakeEnel()
    fake.services_token_lifetime = 30
    client = _client(fake)
    await client.async_login()

    await client.async_get_account()

    assert len(fake.calls_to(COMMONAUTH_URL)) == 1
    assert [call.json["refresh_token"] for call in fake.calls_to(REFRESH_URL)] == [
        "refresh-1",
        "refresh-2",
    ]


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422, 499])
async def test_rejected_refresh_token_falls_back_to_the_password(status):
    fake = FakeEnel()
    _override(fake, REFRESH_URL, _response(status=status))
    client, saved = _client_with_tokens(fake, SAVED_EXPIRED_TOKENS)

    await client.async_get_account()

    assert len(fake.calls_to(REFRESH_URL)) == 1
    assert len(fake.calls_to(COMMONAUTH_URL)) == 1
    assert saved[0].refresh_token is None


async def _drop_connection(_call):
    raise aiohttp.ServerDisconnectedError


@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(_never_answers, id="timeout"),
        pytest.param(_drop_connection, id="connection"),
        pytest.param(AsyncMock(return_value=_response(status=500)), id="500"),
        pytest.param(AsyncMock(return_value=_response(status=503)), id="503"),
        pytest.param(AsyncMock(return_value=_response(status=408)), id="408"),
        pytest.param(AsyncMock(return_value=_response(status=429)), id="429"),
        pytest.param(AsyncMock(return_value=_response("<html>")), id="not-json"),
    ],
)
async def test_failed_renewal_keeps_the_refresh_token(failure):
    fake = FakeEnel()
    fake.valid_refresh_token = SAVED_EXPIRED_TOKENS.refresh_token

    async def _request(method, url, **kwargs):
        if str(url) == REFRESH_URL and failing:
            return await failure(url)

        return await fake.request(method, url, **kwargs)

    saved = []
    client = EnelSpApiClient(
        "u",
        "p",
        _session(_request),
        tokens=SAVED_EXPIRED_TOKENS,
        on_tokens_changed=AsyncMock(side_effect=saved.append),
    )
    failing = True

    with (
        patch("custom_components.enel_sp.api.client.REQUEST_TIMEOUT_SECONDS", 0.01),
        pytest.raises(EnelSpApiClientError) as error,
    ):
        await client.async_get_account()

    assert not isinstance(error.value, EnelSpApiClientAuthenticationError)
    assert saved == []
    assert fake.calls == []

    failing = False
    await client.async_get_account()

    assert fake.urls() == [REFRESH_URL, SERVICES_TOKEN_URL, LOGIN_URL]


@pytest.mark.parametrize(
    "answer",
    [
        '{"error": "invalid_grant", "error_description": "Token expired"}',
        "{}",
        "null",
        "[]",
        '{"id_token": ""}',
        '{"refresh_token": "refresh-10"}',
    ],
)
async def test_a_renewal_without_an_id_token_falls_back_to_the_password(answer):
    fake = FakeEnel()
    _override(fake, REFRESH_URL, _response(answer))
    client, saved = _client_with_tokens(fake, SAVED_EXPIRED_TOKENS)

    account = await client.async_get_account()

    assert account.name == "Maria Silva"
    assert len(fake.calls_to(REFRESH_URL)) == 1
    assert len(fake.calls_to(COMMONAUTH_URL)) == 1
    assert saved[-1].refresh_token == "refresh-1"


@pytest.mark.parametrize("status", [401, 498])
async def test_rejected_services_token_is_renewed_once(status):
    fake = FakeEnel()
    fake.rejection_status = status
    client = _client(fake)
    await client.async_login()
    fake.rejected_services_calls = 1

    account = await client.async_get_account()

    assert account.name == "Maria Silva"
    assert len(fake.calls_to(REFRESH_URL)) == 1


async def test_fresh_token_rejected_again_is_not_a_credentials_error():
    fake = FakeEnel()
    client = _client(fake)
    await client.async_login()
    fake.rejected_services_calls = 2

    with pytest.raises(EnelSpApiClientError, match="getloginv2: HTTP 401") as error:
        await client.async_get_account()

    assert not isinstance(error.value, EnelSpApiClientAuthenticationError)


async def test_concurrent_calls_open_one_session():
    fake = FakeEnel()

    async def _yielding_request(method, url, **kwargs):
        await asyncio.sleep(0)

        return await fake.request(method, url, **kwargs)

    client = EnelSpApiClient(
        username="user@example.com",
        password="p",
        session=_session(_yielding_request),
    )

    await asyncio.gather(client.async_get_account(), client.async_get_account())

    assert fake.urls() == [*PASSWORD_LOGIN, LOGIN_URL, LOGIN_URL]


async def test_concurrent_calls_renew_a_rejected_token_once():
    fake = FakeEnel()

    async def _yielding_request(method, url, **kwargs):
        await asyncio.sleep(0)

        return await fake.request(method, url, **kwargs)

    client = EnelSpApiClient(
        username="user@example.com",
        password="p",
        session=_session(_yielding_request),
    )
    await client.async_login()
    fake.rejected_services_calls = 2

    await asyncio.gather(client.async_get_account(), client.async_get_account())

    assert len(fake.calls_to(REFRESH_URL)) == 1


async def test_saved_valid_session_skips_the_login():
    fake = FakeEnel()
    tokens = EnelSpTokens(
        enel_id="saved-enel-id",
        refresh_token="refresh-9",
        services_token="saved.services.token",
        services_token_expires_at=time.time() + 3600,
    )
    client, saved = _client_with_tokens(fake, tokens)

    await client.async_get_account()

    assert fake.urls() == [LOGIN_URL]

    call = fake.calls_to(LOGIN_URL)[0]

    assert call.headers["enel-jwt-token"] == "saved.services.token"
    assert call.json["Body"]["I_ENELID"] == "saved-enel-id"
    assert saved == []


async def test_saved_expired_session_is_renewed_without_the_password():
    fake = FakeEnel()
    fake.valid_refresh_token = "refresh-9"
    tokens = EnelSpTokens(
        enel_id=ENEL_ID,
        refresh_token="refresh-9",
        services_token="old.services.token",
        services_token_expires_at=time.time() - 1,
    )
    client, saved = _client_with_tokens(fake, tokens)

    await client.async_get_account()

    assert fake.urls() == [REFRESH_URL, SERVICES_TOKEN_URL, LOGIN_URL]
    assert saved[-1].refresh_token == "refresh-1"
    assert saved[-1].services_token != "old.services.token"


async def test_rotated_refresh_token_is_saved_before_the_services_session():
    fake = FakeEnel()
    _override(fake, SERVICES_TOKEN_URL, _response("", status=500))
    client, saved = _client_with_tokens(fake, None)

    with pytest.raises(EnelSpApiClientCommunicationError):
        await client.async_login()

    assert saved == [EnelSpTokens(refresh_token="refresh-1")]


async def test_login_saves_the_whole_session():
    fake = FakeEnel()
    client, saved = _client_with_tokens(fake, None)

    await client.async_login()

    assert saved[-1].enel_id == ENEL_ID
    assert saved[-1].refresh_token == "refresh-1"
    assert saved[-1].services_token is not None
    assert saved[-1].services_token_expires_at > time.time()


async def test_rejected_saved_refresh_token_is_dropped_and_replaced():
    fake = FakeEnel()
    tokens = EnelSpTokens(enel_id=ENEL_ID, refresh_token="revoked")
    client, saved = _client_with_tokens(fake, tokens)

    await client.async_get_account()

    assert saved[0].refresh_token is None
    assert saved[-1].refresh_token == "refresh-1"
    assert len(fake.calls_to(COMMONAUTH_URL)) == 1


async def test_get_account_reports_service_errors():
    fake = FakeEnel()
    fake.account = {"Body": {"E_RESULT": "E", "E_MSG": "Usuário bloqueado"}}

    with pytest.raises(EnelSpApiClientError, match="the account: Usuário bloqueado"):
        await _client(fake).async_get_account()


async def test_get_bills_parses_and_sorts_the_history():
    bills = await _client(FakeEnel()).async_get_bills(ACTIVE_INSTALLATION)

    assert [(bill.year, bill.month) for bill in bills] == [
        (2026, 6),
        (2026, 7),
        (2026, 8),
    ]

    latest = bills[-1]

    assert latest.amount == 290.70
    assert latest.consumption == 300
    assert latest.days == 30
    assert latest.daily_consumption == 10.0
    assert latest.due_date == date(2026, 9, 15)
    assert latest.status is EnelSpBillStatus.PAID
    assert latest.meter_reading == 4600
    assert latest.icms == 50.25
    assert latest.icms_rate == 18.0
    assert latest.energy_amount == 236.81
    assert latest.taxes == 20.15
    assert latest.interest == 0.68


async def test_get_bills_sends_the_installation_keys():
    fake = FakeEnel()
    await _client(fake).async_get_bills(ACTIVE_INSTALLATION)

    body = fake.calls_to(USAGE_HISTORY_URL)[0].json

    assert body["Header"]["Funcionalidad"] == "usagehistory"
    assert body["Header"]["CodSistema"] == "WEB"
    assert body["Body"]["I_CANAL"] == "ZINT"
    assert body["Body"]["I_PARTNER"] == "0012345678"
    assert body["Body"]["I_VERTRAG"] == "0098765432"
    assert body["Body"]["I_VKONT"] == "123456789012"


async def test_get_bills_shows_a_bill_issued_after_the_last_rebuild():
    fake = FakeEnel()
    rows = [
        *USAGE_HISTORY["Body"]["ET_HISTORICO"],
        _history_row("2026/09", 310, 320, 4920),
    ]
    fake.rebuilt_usage_history = {"Body": {"E_RESULT": "", "ET_HISTORICO": rows}}

    bills = await _client(fake).async_get_bills(ACTIVE_INSTALLATION)

    assert (bills[-1].year, bills[-1].month) == (2026, 9)
    assert bills[-1].meter_reading == 4920


async def test_get_bills_rebuilds_the_history_before_reading_it():
    fake = FakeEnel()

    await _client(fake).async_get_bills(ACTIVE_INSTALLATION)

    services_urls = [url for url in fake.urls() if url.startswith(SERVICES_URL)]

    assert services_urls == [PORTAL_INFO_URL, USAGE_HISTORY_URL]

    request = fake.calls_to(PORTAL_INFO_URL)[0].json

    assert request["Header"]["Funcionalidad"] == "portalinfo"
    assert request["Body"] == {
        "I_CANAL": "ZINT",
        "I_COD_SERV": "TC",
        "I_SERVICOS": "X",
        "I_PREFERENCIA_FULL": "",
        "I_ALERTAS_FULL": "",
        "I_CONTAS": "X",
        "I_ENELID": ENEL_ID,
        "I_ANLAGE": "0123456789",
        "I_PARTNER": "0012345678",
        "I_VERTRAG": "0098765432",
        "I_VKONT": "123456789012",
    }


@pytest.mark.parametrize("answer", [{}, {"Body": None}, {"Header": {}}])
async def test_rebuilding_the_history_needs_no_body(answer):
    fake = FakeEnel()
    fake.portal_info = answer

    bills = await _client(fake).async_get_bills(ACTIVE_INSTALLATION)

    assert len(bills) == 3


async def test_get_bills_reports_a_refused_rebuild():
    fake = FakeEnel()
    fake.portal_info = {"Body": {"E_RESULT": "E", "E_MSG": "Falha ao listar as contas"}}

    with pytest.raises(EnelSpApiClientError, match="Falha ao listar as contas"):
        await _client(fake).async_get_bills(ACTIVE_INSTALLATION)

    assert fake.calls_to(USAGE_HISTORY_URL) == []


async def test_get_bills_renews_the_session_when_the_token_is_rejected():
    fake = FakeEnel()
    client = _client(fake)
    await client.async_login()
    fake.rejected_services_calls = 1

    bills = await client.async_get_bills(ACTIVE_INSTALLATION)

    assert len(bills) == 3
    assert len(fake.calls_to(REFRESH_URL)) == 1


async def test_get_bills_reports_service_errors():
    fake = FakeEnel()
    fake.usage_history = {
        "Body": {"E_RESULT": "E", "E_MSG": "Instalação não encontrada"}
    }

    with pytest.raises(EnelSpApiClientError, match="Instalação não encontrada"):
        await _client(fake).async_get_bills(ACTIVE_INSTALLATION)


async def test_get_bills_falls_back_to_the_result_description():
    fake = FakeEnel()
    fake.usage_history = {"Body": {"E_RESULT": "E", "DescripcionResultado": "Erro SAP"}}

    with pytest.raises(EnelSpApiClientError, match="Erro SAP"):
        await _client(fake).async_get_bills(ACTIVE_INSTALLATION)


@pytest.mark.parametrize("answer", [{}, {"Body": None}, {"Body": []}])
async def test_an_answer_without_a_body_is_not_an_empty_history(answer):
    fake = FakeEnel()
    fake.usage_history = answer

    with pytest.raises(EnelSpApiClientError, match="no body"):
        await _client(fake).async_get_bills(ACTIVE_INSTALLATION)


async def test_get_bills_treats_missing_history_as_no_bills():
    fake = FakeEnel()

    fake.usage_history = {"Body": {"E_RESULT": "", "ET_HISTORICO": None}}

    assert await _client(fake).async_get_bills(ACTIVE_INSTALLATION) == ()


async def test_get_bill_compositions_parses_the_composition():
    compositions = await _client(FakeEnel()).async_get_bill_compositions(
        ACTIVE_INSTALLATION
    )

    assert len(compositions) == 1

    composition = compositions[0]

    assert (composition.year, composition.month) == (2026, 8)
    assert composition.energy == 84.21
    assert composition.distribution == 62.12
    assert composition.transmission == 18.94
    assert composition.sector_charges == 59.56
    assert composition.losses == 14.39
    assert composition.taxes == 68.94
    assert composition.other_items == 0.29
    assert composition.supply_amount == 308.16


async def test_get_bill_compositions_calls_the_web_gateway():
    fake = FakeEnel()
    await _client(fake).async_get_bill_compositions(ACTIVE_INSTALLATION)

    call = fake.calls_to(COMPOSITION_URL)[0]

    assert call.json["Header"]["Funcionalidad"] == "getIndicadores"
    assert call.json["Body"]["I_COD_SERV"] == "HF"
    assert call.json["Body"]["I_CANAL"] == "ZINT"
    assert call.json["Body"]["I_VKONT"] == "123456789012"
    assert call.headers["enel-jwt-token"].count(".") == 2


async def test_get_bill_compositions_renews_the_session_when_the_token_is_rejected():
    fake = FakeEnel()
    client = _client(fake)
    await client.async_login()
    fake.rejected_services_calls = 1

    compositions = await client.async_get_bill_compositions(ACTIVE_INSTALLATION)

    assert len(compositions) == 1
    assert len(fake.calls_to(REFRESH_URL)) == 1


async def test_get_bill_compositions_reports_service_errors():
    fake = FakeEnel()
    fake.bill_composition = {"Body": {"E_RESULT": "E", "E_MSG": "Sem faturas"}}

    with pytest.raises(EnelSpApiClientError, match="bill composition: Sem faturas"):
        await _client(fake).async_get_bill_compositions(ACTIVE_INSTALLATION)


async def test_get_bill_compositions_treats_missing_rows_as_none():
    fake = FakeEnel()

    fake.bill_composition = {"Body": {"E_RESULT": "", "ET_COMPOSICAO": None}}

    assert await _client(fake).async_get_bill_compositions(ACTIVE_INSTALLATION) == ()


async def test_invalid_json_raises_api_error():
    fake = FakeEnel()
    _override(fake, USAGE_HISTORY_URL, _response("<html>oops</html>"))

    with pytest.raises(EnelSpApiClientError, match="parse the usage history"):
        await _client(fake).async_get_bills(ACTIVE_INSTALLATION)


async def test_non_object_json_raises_api_error():
    fake = FakeEnel()
    _override(fake, USAGE_HISTORY_URL, _response("[]"))

    with pytest.raises(EnelSpApiClientError, match="unexpected shape"):
        await _client(fake).async_get_bills(ACTIVE_INSTALLATION)


def test_the_portal_has_a_minute_to_answer():
    assert REQUEST_TIMEOUT_SECONDS == 60


async def test_a_request_without_an_answer_says_so():
    client = EnelSpApiClient("u", "p", _session(_never_answers))

    with (
        patch("custom_components.enel_sp.api.client.REQUEST_TIMEOUT_SECONDS", 0),
        pytest.raises(
            EnelSpApiClientCommunicationError,
            match=r"^Failed to fetch /oauth2/authorize: no answer in 0 s$",
        ),
    ):
        await client.async_login()


@pytest.mark.parametrize(
    ("error", "cause"),
    [
        (aiohttp.ClientError("refused"), "ClientError"),
        (socket.gaierror("dns"), "gaierror"),
        (TimeoutError(), "no answer in 60 s"),
    ],
)
async def test_transport_errors_are_communication_errors(error, cause):
    with pytest.raises(EnelSpApiClientCommunicationError, match=cause):
        await _failing_client(error).async_login()


@pytest.mark.parametrize("status", [400, 403, 404, 500, 503])
async def test_http_errors_are_communication_errors(status):
    fake = FakeEnel()
    _override(fake, AUTHORIZE_URL, _response(status=status))

    with pytest.raises(EnelSpApiClientCommunicationError, match=f"HTTP {status}"):
        await _client(fake).async_login()


async def test_a_401_outside_the_login_form_is_not_a_credentials_error():
    fake = FakeEnel()
    _override(fake, AUTHORIZE_URL, _response(status=401))

    with pytest.raises(EnelSpApiClientError) as error:
        await _client(fake).async_login()

    assert not isinstance(error.value, EnelSpApiClientAuthenticationError)


async def test_an_unreadable_redirect_is_an_api_error():
    fake = FakeEnel()
    _override(fake, AUTHORIZE_URL, _redirect("https://[broken"))

    with pytest.raises(EnelSpApiClientError, match="not readable"):
        await _client(fake).async_login()


async def test_an_undecodable_answer_is_an_api_error():
    fake = FakeEnel()
    response = _response()
    response.text.side_effect = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid")
    _override(fake, LOGIN_URL, response)

    with pytest.raises(EnelSpApiClientError, match="not readable"):
        await _client(fake).async_login()


async def test_errors_never_carry_the_query_string():
    fake = FakeEnel()

    async def _failing_authorize(method, url, **kwargs):
        if URL(url).path == URL(TENANT_AUTHORIZE_URL).path:
            msg = f"Cannot connect to {url}"
            raise aiohttp.ClientError(msg)

        return await fake.request(method, url, **kwargs)

    client = EnelSpApiClient("u", "p", _session(_failing_authorize))

    with pytest.raises(EnelSpApiClientCommunicationError) as error:
        await client.async_login()

    printed = "".join(traceback.format_exception(error.value))

    assert "/t/carbon.super/oauth2/authorize: ClientError" in printed
    assert "key-123" not in printed
