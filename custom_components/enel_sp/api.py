"""Cliente da API do app oficial da Enel São Paulo."""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import json
import re
import secrets
import socket
import time
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Literal, cast
from uuid import uuid4

import aiohttp
from yarl import URL

from .const import (
    ACCOUNTS_BASE_URL,
    APP_OIDC_CLIENT_ID,
    APP_REDIRECT_URI,
    APP_SERVICES_CLIENT_ID,
    APP_SERVICES_CLIENT_SECRET,
    APP_SOURCE_CHANNEL,
    IDENTITY_GATEWAY_URL,
    LOGGER,
    SERVICES_BASE_URL,
)
from .data import (
    EnelSpAccount,
    EnelSpBill,
    EnelSpBillComposition,
    EnelSpHttpResponse,
    EnelSpInstallation,
    EnelSpTariffFlag,
    EnelSpTokens,
)
from .exceptions import (
    EnelSpApiClientAuthenticationError,
    EnelSpApiClientCommunicationError,
    EnelSpApiClientError,
)

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from .data import (
        EnelSpCompositionRow,
        EnelSpHistoryRow,
        EnelSpInstallationRow,
        EnelSpServiceBody,
        EnelSpServiceResponse,
        EnelSpServicesToken,
        EnelSpTokenClaims,
        EnelSpUserTokens,
        JsonObject,
        JsonValue,
    )


_URL_QUERY_STRING = re.compile(r"\?\S*")
_BILLING_PERIOD = re.compile(r"^(\d{4})/(\d{2})$")
_COMPOSITION_PERIOD = re.compile(r"^(\d{2})/(\d{4})$")
_SERVICE_DATE = re.compile(r"^(\d{4})(\d{2})(\d{2})$")

_REQUEST_TIMEOUT_SECONDS = 60
_TOKEN_EXPIRY_MARGIN_SECONDS = 60
_MAX_AUTHORIZATION_REDIRECTS = 5
_HTTP_UNAUTHORIZED = 401
_HTTP_SESSION_EXPIRED = 498
_AUTH_FAILURE_QUERY = "authFailure"
_CHANNEL = "ZINT"
_WEB_SYSTEM = "WEB"
_REQUESTED_FLAG = "X"

type _Gateway = Literal["exp-portalsp-pro", "exp-portalweb-pro"]
_APP_HEADERS: Mapping[str, str] = {
    "User-Agent": "Dart/3.6 (dart:io)",
    "source_channel": APP_SOURCE_CHANNEL,
    "touchpoint": "APP",
}


def _verify_response_or_raise(response: aiohttp.ClientResponse) -> None:
    """Transforma os erros de sessão dos serviços em erros de autenticação."""
    if response.status in (_HTTP_UNAUTHORIZED, _HTTP_SESSION_EXPIRED):
        msg = "The services session is not authenticated"
        raise EnelSpApiClientAuthenticationError(msg)
    response.raise_for_status()


def _sanitized_error_text(exception: BaseException) -> str:
    """
    Remove as query strings de URL do texto de erro do upstream antes do log.

    As bibliotecas de cliente HTTP citam a URL da requisição nas mensagens de exceção, e
    o Home Assistant grava no log a mensagem de um ``UpdateFailed`` a cada atualização
    que falha. O provedor de identidade carrega a sessão de login e o código de
    autorização na query string, portanto ela é ocultada na saída.
    """
    return _URL_QUERY_STRING.sub("?<redacted>", str(exception))


def _parse_json_object(text: str, what: str) -> JsonObject:
    """Interpreta um objeto JSON, nomeando o payload no erro quando não é um."""
    try:
        parsed = json.loads(text)
    except ValueError as exception:
        msg = f"Failed to parse {what}: {exception}"
        raise EnelSpApiClientError(msg) from exception
    if not isinstance(parsed, dict):
        msg = f"Failed to parse {what}: unexpected shape"
        raise EnelSpApiClientError(msg)
    return cast("JsonObject", parsed)


def _token_claims(token: str) -> EnelSpTokenClaims:
    """
    Lê as claims de um JWT sem validar a assinatura.

    A assinatura é problema de quem recebe o token; o cliente só precisa saber de
    quem ele é e quando expira.
    """
    try:
        payload = token.split(".")[1]
        decoded = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
    except (IndexError, ValueError, binascii.Error) as exception:
        msg = f"Failed to read the token: {exception}"
        raise EnelSpApiClientError(msg) from exception
    return cast("EnelSpTokenClaims", _parse_json_object(decoded.decode(), "a token"))


def _random_url_safe_text(byte_count: int) -> str:
    """Gera um texto aleatório em base64url sem preenchimento."""
    return (
        base64.urlsafe_b64encode(secrets.token_bytes(byte_count)).rstrip(b"=").decode()
    )


def _code_challenge(code_verifier: str) -> str:
    """Deriva o ``code_challenge`` S256 do PKCE a partir do ``code_verifier``."""
    digest = hashlib.sha256(code_verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _describe_redirect(response: EnelSpHttpResponse) -> str:
    """Resume uma resposta inesperada do provedor sem vazar a query string."""
    target = URL(response.location)
    destination = f"{target.host}{target.path}" if response.location else "nowhere"
    return f"HTTP {response.status} to {destination}"


def _service_timestamp() -> str:
    """Retorna o timestamp da requisição no formato que os serviços esperam."""
    return (
        datetime.now(tz=UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def _number(value: float | str | None) -> float:
    """Lê um campo numérico do serviço que pode vir como texto ou estar ausente."""
    if value in (None, ""):
        return 0.0
    return float(value)


def _parse_service_date(raw: str | None) -> date | None:
    """Lê uma data ``YYYYMMDD`` do serviço; brancos e zeros significam sem data."""
    match = _SERVICE_DATE.match(raw or "")
    if match is None or match.group(1) == "0000":
        return None
    return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _installation_from_row(row: EnelSpInstallationRow) -> EnelSpInstallation:
    """Monta uma instalação a partir de uma linha de ``ET_INST``."""
    return EnelSpInstallation(
        number=row.get("ANLAGE", ""),
        nickname=row.get("APELIDO", "").strip(),
        address=row.get("ENDERECO", "").strip(),
        partner=row.get("PARTNER", ""),
        contract=row.get("VERTRAG", ""),
        contract_account=row.get("VKONT", ""),
        voltage_level=row.get("NIVEL_TENSAO", ""),
        meter_serial=row.get("SERIE", "").lstrip("0"),
        move_in=row.get("EINZDAT", ""),
        move_out=row.get("AUSZDAT", ""),
    )


def _account_from_login(enel_id: str, body: EnelSpServiceBody) -> EnelSpAccount:
    """Monta a conta a partir do cadastro que o ``getloginv2`` retorna."""
    installations = tuple(
        _installation_from_row(row)
        for row in body.get("ET_INST") or []
        if row.get("ANLAGE")
    )
    name = " ".join(
        part for part in (body.get("E_NOME", ""), body.get("E_SOBRENOME", "")) if part
    )
    return EnelSpAccount(
        enel_id=enel_id,
        name=name,
        tariff_flag=EnelSpTariffFlag.from_portal(body.get("E_BANDEIRA", "")),
        installations=installations,
    )


def _bill_from_row(row: EnelSpHistoryRow) -> EnelSpBill | None:
    """Monta uma conta de uma linha de ``ET_HISTORICO``, ou None sem período."""
    match = _BILLING_PERIOD.match(row.get("BILLING_PERIOD", ""))
    if match is None:
        return None
    return EnelSpBill(
        year=int(match.group(1)),
        month=int(match.group(2)),
        amount=round(_number(row.get("VALOR_TOTAL")), 2),
        consumption=_number(row.get("VALOR_CONSUMO")),
        days=int(_number(row.get("VALOR_DIAS"))),
        daily_consumption=round(_number(row.get("VALOR_CONSUMO_DIA")), 3),
        due_date=_parse_service_date(row.get("VENCIMENTO")),
        status_text=row.get("STATUS", "").strip(),
        meter_reading=_number(row.get("VALOR_LEIT_PER1")),
        icms=round(_number(row.get("VALOR_ICMS_FAT")), 2),
        icms_rate=_number(row.get("VALOR_ICMS")),
        energy_amount=round(_number(row.get("VALOR_DIAS_FAT")), 2),
        taxes=round(_number(row.get("VALOR_IMPO")), 2),
        interest=round(_number(row.get("VALOR_JUROS")), 2),
    )


def _installation_keys(installation: EnelSpInstallation) -> JsonObject:
    """Retorna as chaves SAP que identificam a instalação nos serviços."""
    return {
        "I_PARTNER": installation.partner,
        "I_VERTRAG": installation.contract,
        "I_VKONT": installation.contract_account,
    }


def _bills_from_rows(rows: list[EnelSpHistoryRow]) -> tuple[EnelSpBill, ...]:
    """Transforma as linhas do histórico em contas, da mais antiga à mais nova."""
    bills = [bill for row in rows if (bill := _bill_from_row(row)) is not None]
    return tuple(sorted(bills, key=lambda bill: (bill.year, bill.month)))


def _composition_from_row(row: EnelSpCompositionRow) -> EnelSpBillComposition | None:
    """Monta a composição de uma linha de ``ET_COMPOSICAO``, ou None sem período."""
    match = _COMPOSITION_PERIOD.match(row.get("BILLING_PERIOD", ""))
    if match is None:
        return None
    return EnelSpBillComposition(
        year=int(match.group(2)),
        month=int(match.group(1)),
        energy=_number(row.get("ENERGIA")),
        distribution=_number(row.get("DISTRIBUICAO")),
        transmission=_number(row.get("TRANSMISSAO")),
        sector_charges=_number(row.get("ENCARGOS")),
        losses=_number(row.get("PERDAS")),
        taxes=_number(row.get("TRIBUTOS")),
        other_items=_number(row.get("DEMAIS_ITENS")),
    )


class EnelSpApiClient:
    """
    Cliente da API do app oficial da Enel São Paulo.

    O login é o OIDC com PKCE do app em ``accounts.enel.com``: as credenciais vão ao
    ``commonauth`` e o provedor redireciona ao deep link do app com o código de
    autorização, que vira um ``id_token`` e um ``refresh_token``. O ``id_token`` é
    trocado pelo ``enel-jwt-token`` que os serviços apoiados no SAP esperam, e o
    ``getloginv2`` transforma o ``enelId`` (o ``sub`` do ``id_token``) no cadastro do
    cliente com as instalações. O ``enel-jwt-token`` vale quatro horas; o
    ``refresh_token``, que gira a cada uso, o renova sem passar pelo provedor de
    identidade de novo, e a senha só volta a ser usada quando ele deixa de valer.
    Cada troca de tokens é entregue a ``on_tokens_changed``, para que a sessão
    sobreviva a reinícios.
    """

    def __init__(
        self,
        username: str,
        password: str,
        session: aiohttp.ClientSession,
        *,
        tokens: EnelSpTokens | None = None,
        on_tokens_changed: Callable[[EnelSpTokens], Awaitable[None]] | None = None,
    ) -> None:
        """Inicializa, retomando a sessão de ``tokens`` quando houver."""
        self._username = username
        self._password = password
        self._session = session
        self._session_id = str(uuid4())
        self._tokens = tokens or EnelSpTokens()
        self._on_tokens_changed = on_tokens_changed
        self._login_lock = asyncio.Lock()

    async def async_login(self) -> EnelSpAccount:
        """Faz login com as credenciais e carrega o cadastro do cliente."""
        async with self._login_lock:
            await self._async_open_services_session(
                await self._async_log_in_with_password()
            )
        return await self._async_with_services_session(self._async_load_account)

    async def async_get_account(self) -> EnelSpAccount:
        """Retorna o cadastro do cliente, renovando a sessão quando ela expirou."""
        return await self._async_with_services_session(self._async_load_account)

    async def async_get_bills(
        self, installation: EnelSpInstallation
    ) -> tuple[EnelSpBill, ...]:
        """Retorna os meses faturados de uma instalação, do mais antigo ao mais novo."""
        return await self._async_with_services_session(
            lambda: self._async_fetch_bills(installation)
        )

    async def async_get_bill_compositions(
        self, installation: EnelSpInstallation
    ) -> tuple[EnelSpBillComposition, ...]:
        """Retorna as parcelas que compõem o valor de cada conta da instalação."""
        return await self._async_with_services_session(
            lambda: self._async_fetch_bill_compositions(installation)
        )

    async def _async_with_services_session[T](
        self, call: Callable[[], Awaitable[T]]
    ) -> T:
        """
        Executa uma chamada aos serviços com um token válido.

        Um 401 com um token recém-emitido não diz nada sobre as credenciais, então a
        segunda recusa vira um erro comum da API e não abre o reauth.
        """
        await self._async_ensure_services_session(force=False)
        try:
            return await call()
        except EnelSpApiClientAuthenticationError:
            LOGGER.debug("Services token rejected; renewing the session")
        await self._async_ensure_services_session(force=True)
        try:
            return await call()
        except EnelSpApiClientAuthenticationError as exception:
            msg = "Failed to call the services: a fresh token was rejected"
            raise EnelSpApiClientError(msg) from exception

    async def _async_ensure_services_session(self, *, force: bool) -> None:
        """Renova o ``enel-jwt-token`` quando ele expirou ou foi recusado."""
        async with self._login_lock:
            if not force and self._services_token_is_valid():
                return
            await self._async_open_services_session(await self._async_renew_id_token())

    def _services_token_is_valid(self) -> bool:
        """Indica se há um ``enel-jwt-token`` longe de expirar."""
        return (
            self._tokens.services_token is not None
            and time.time() < self._tokens.services_token_expires_at
        )

    async def _async_renew_id_token(self) -> str:
        """
        Obtém um ``id_token`` novo, pelo ``refresh_token`` quando há um.

        O provedor recusa um ``refresh_token`` vencido com um 400 que não se distingue
        de outras falhas, então qualquer erro na renovação cai no login com a senha.
        """
        if self._tokens.refresh_token is not None:
            try:
                return await self._async_refresh_id_token(self._tokens.refresh_token)
            except EnelSpApiClientError as exception:
                LOGGER.debug("Refresh token rejected; logging in again: %s", exception)
                await self._async_store_tokens(
                    replace(self._tokens, refresh_token=None)
                )
        return await self._async_log_in_with_password()

    async def _async_log_in_with_password(self) -> str:
        """Percorre o OIDC do app com as credenciais e retorna o ``id_token``."""
        code_verifier = _random_url_safe_text(48)
        state = _random_url_safe_text(16)
        authorize_url = URL(f"{ACCOUNTS_BASE_URL}/oauth2/authorize").with_query(
            response_type="code",
            client_id=APP_OIDC_CLIENT_ID,
            scope="openid",
            redirect_uri=APP_REDIRECT_URI,
            code_challenge_method="S256",
            code_challenge=_code_challenge(code_verifier),
            state=state,
            nonce=_random_url_safe_text(16),
        )
        landing = await self._request(str(authorize_url))
        redirect = (
            landing
            if landing.location.startswith(APP_REDIRECT_URI)
            else await self._async_submit_credentials(landing)
        )
        authorization = URL(
            redirect.location.replace(APP_REDIRECT_URI, "https://app.invalid/", 1)
        ).query
        code = authorization.get("code")
        if not code or authorization.get("state") != state:
            msg = "Failed to log in: the identity provider returned no valid code"
            raise EnelSpApiClientError(msg)
        tokens = await self._async_request_user_tokens(
            "tokenUid/Get",
            {
                "Source_Channel": APP_SOURCE_CHANNEL,
                "code": code,
                "redirect_uri": APP_REDIRECT_URI,
                "code_verifier": code_verifier,
            },
        )
        LOGGER.debug("Logged in to the Enel identity provider")
        return tokens

    async def _async_submit_credentials(
        self, landing: EnelSpHttpResponse
    ) -> EnelSpHttpResponse:
        """Envia as credenciais e segue o provedor até o deep link do app."""
        session_data_key = URL(landing.location).query.get("sessionDataKey")
        if not session_data_key:
            msg = (
                "Failed to log in: the identity provider did not start a session, "
                f"got {_describe_redirect(landing)}"
            )
            raise EnelSpApiClientError(msg)
        reply = await self._request(
            f"{ACCOUNTS_BASE_URL}/commonauth",
            data={
                "username": self._username,
                "password": self._password,
                "sessionDataKey": session_data_key,
                "tocommonauth": "true",
            },
        )
        if _AUTH_FAILURE_QUERY in URL(reply.location).query:
            msg = "Failed to log in: the identity provider rejected the credentials"
            raise EnelSpApiClientAuthenticationError(msg)
        for _ in range(_MAX_AUTHORIZATION_REDIRECTS):
            if reply.location.startswith(APP_REDIRECT_URI):
                return reply
            if URL(reply.location).host != URL(ACCOUNTS_BASE_URL).host:
                break
            reply = await self._request(reply.location)
        msg = (
            "Failed to log in: the identity provider did not return to the app, "
            f"got {_describe_redirect(reply)}"
        )
        raise EnelSpApiClientError(msg)

    async def _async_refresh_id_token(self, refresh_token: str) -> str:
        """Troca o ``refresh_token`` por um ``id_token`` novo, sem as credenciais."""
        id_token = await self._async_request_user_tokens(
            "refreshTokenUid/Get",
            {
                "refresh_token": refresh_token,
                "redirect_uri": APP_REDIRECT_URI,
                "Source_Channel": APP_SOURCE_CHANNEL,
            },
        )
        LOGGER.debug("Refreshed the Enel identity token")
        return id_token

    async def _async_request_user_tokens(self, path: str, body: JsonObject) -> str:
        """
        Pede os tokens do usuário e guarda o ``refresh_token`` que veio junto.

        O ``refresh_token`` gira a cada uso e o anterior deixa de valer, então o
        novo é guardado antes de qualquer outra coisa.
        """
        try:
            reply = await self._request(f"{IDENTITY_GATEWAY_URL}/{path}", json=body)
        except EnelSpApiClientAuthenticationError as exception:
            msg = f"Failed to obtain the user tokens: {exception}"
            raise EnelSpApiClientError(msg) from exception
        tokens = cast(
            "EnelSpUserTokens", _parse_json_object(reply.text, "the user tokens")
        )
        id_token = tokens.get("id_token")
        if not id_token:
            msg = "Failed to obtain the user tokens: no id_token"
            raise EnelSpApiClientError(msg)
        await self._async_store_tokens(
            replace(self._tokens, refresh_token=tokens.get("refresh_token") or None)
        )
        return id_token

    async def _async_open_services_session(self, id_token: str) -> None:
        """Troca o ``id_token`` pelo ``enel-jwt-token`` dos serviços."""
        enel_id = _token_claims(id_token).get("sub", "")
        try:
            reply = await self._request(
                f"{SERVICES_BASE_URL}/exp-autenticar-aux-pro/api/token",
                json={"jwks-base64": id_token},
                headers={
                    "client_id": APP_SERVICES_CLIENT_ID,
                    "client_secret": APP_SERVICES_CLIENT_SECRET,
                },
            )
        except EnelSpApiClientAuthenticationError as exception:
            msg = f"Failed to open the services session: {exception}"
            raise EnelSpApiClientError(msg) from exception
        token = cast(
            "EnelSpServicesToken",
            _parse_json_object(reply.text, "the services token"),
        ).get("access_token")
        if not token:
            msg = "Failed to open the services session: no access_token"
            raise EnelSpApiClientError(msg)
        await self._async_store_tokens(
            replace(
                self._tokens,
                enel_id=enel_id,
                services_token=token,
                services_token_expires_at=(
                    _token_claims(token).get("exp", 0) - _TOKEN_EXPIRY_MARGIN_SECONDS
                ),
            )
        )

    async def _async_store_tokens(self, tokens: EnelSpTokens) -> None:
        """Adota os tokens novos e os entrega a quem guarda a sessão."""
        self._tokens = tokens
        if self._on_tokens_changed is not None:
            await self._on_tokens_changed(tokens)

    async def _async_load_account(self) -> EnelSpAccount:
        """Lê o cadastro do cliente, com as instalações e a bandeira tarifária."""
        body = await self._async_call_service(
            gateway="exp-portalsp-pro",
            path="getloginv2",
            functionality="getloginv2",
            request_body={
                "I_ENELID": self._tokens.enel_id,
                "I_BANDEIRA": _REQUESTED_FLAG,
            },
            what="the account",
        )
        return _account_from_login(self._tokens.enel_id, body)

    async def _async_fetch_bills(
        self, installation: EnelSpInstallation
    ) -> tuple[EnelSpBill, ...]:
        """
        Chama o serviço de histórico de consumo para uma instalação.

        O ``usagehistory`` só lê uma tabela que o SAP reconstrói quando o
        ``showBills`` é chamado, como faz a tela de contas do portal. Sem essa
        chamada antes, o histórico para no dia em que o cliente abriu o portal pela
        última vez e as contas novas nunca aparecem.
        """
        await self._async_call_service(
            gateway="exp-portalsp-pro",
            path="showBills",
            functionality="showbills",
            request_body={
                "I_COD_SERV": "AF",
                "I_SSO_GUID": "",
                "I_ANLAGE": installation.number,
                **_installation_keys(installation),
            },
            what="the bills",
        )
        body = await self._async_call_service(
            gateway="exp-portalsp-pro",
            path="usagehistory",
            functionality="usagehistory",
            request_body={
                "I_COD_SERV": "AF",
                "I_SSO_GUID": "GUID",
                **_installation_keys(installation),
            },
            what="the usage history",
        )
        return _bills_from_rows(body.get("ET_HISTORICO") or [])

    async def _async_fetch_bill_compositions(
        self, installation: EnelSpInstallation
    ) -> tuple[EnelSpBillComposition, ...]:
        """Chama o serviço de composição das contas para uma instalação."""
        body = await self._async_call_service(
            gateway="exp-portalweb-pro",
            path="validatecomposicaofatura",
            functionality="getIndicadores",
            request_body={"I_COD_SERV": "HF", **_installation_keys(installation)},
            what="the bill composition",
        )
        return tuple(
            composition
            for row in body.get("ET_COMPOSICAO") or []
            if (composition := _composition_from_row(row)) is not None
        )

    async def _async_call_service(
        self,
        *,
        gateway: _Gateway,
        path: str,
        functionality: str,
        request_body: JsonObject,
        what: str,
    ) -> EnelSpServiceBody:
        """Chama um serviço apoiado no SAP e retorna o corpo da resposta de sucesso."""
        request_id = str(uuid4())
        payload: JsonObject = {
            "Header": {
                "Funcionalidad": functionality,
                "CodSistema": _WEB_SYSTEM,
                "SistemaOrigen": _WEB_SYSTEM,
                "FechaHora": _service_timestamp(),
                "IdPeticion": request_id,
            },
            "Body": {"I_CANAL": _CHANNEL, **request_body},
        }
        reply = await self._request(
            f"{SERVICES_BASE_URL}/{gateway}/api/{path}",
            json=payload,
            headers={
                "enel-jwt-token": self._tokens.services_token or "",
                "tid": request_id,
                "sid": self._session_id,
            },
        )
        response = cast(
            "EnelSpServiceResponse",
            _parse_json_object(reply.text, what),
        )
        service_body = response.get("Body") or {}
        if service_body.get("E_RESULT"):
            reason = service_body.get("E_MSG") or service_body.get(
                "DescripcionResultado", ""
            )
            msg = f"Failed to fetch {what}: {reason}"
            raise EnelSpApiClientError(msg)
        return service_body

    async def _request(
        self,
        url: str,
        *,
        data: Mapping[str, str] | None = None,
        json: Mapping[str, JsonValue] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> EnelSpHttpResponse:
        """
        Executa um POST quando há corpo, senão um GET, sem seguir redirecionamentos.

        O provedor de identidade termina num deep link ``enelfd://`` que nenhum
        cliente HTTP abre, então os redirecionamentos são seguidos à mão.
        """
        method = "get" if data is None and json is None else "post"
        try:
            async with asyncio.timeout(_REQUEST_TIMEOUT_SECONDS):
                response = await self._session.request(
                    method=method,
                    url=url,
                    data=data,
                    json=json,
                    headers={**_APP_HEADERS, **(headers or {})},
                    allow_redirects=False,
                )
                _verify_response_or_raise(response)
                return EnelSpHttpResponse(
                    status=response.status,
                    location=response.headers.get("Location", ""),
                    text=await response.text(),
                )

        except TimeoutError as exception:
            detail = _sanitized_error_text(exception)
            msg = f"Timeout error fetching information - {detail}"
            raise EnelSpApiClientCommunicationError(msg) from exception
        except (aiohttp.ClientError, socket.gaierror) as exception:
            detail = _sanitized_error_text(exception)
            msg = f"Error fetching information - {detail}"
            raise EnelSpApiClientCommunicationError(msg) from exception
        except EnelSpApiClientError:
            raise
        except Exception as exception:
            msg = f"Failed to process the API response: {exception}"
            raise EnelSpApiClientError(msg) from exception
