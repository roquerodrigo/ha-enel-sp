"""Cliente da API do app oficial da Enel São Paulo."""

import asyncio
import time
from dataclasses import replace
from datetime import UTC, datetime
from http import HTTPStatus
from typing import TYPE_CHECKING, Literal
from uuid import uuid4

import aiohttp
from yarl import URL

from ..const import (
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
from ..models import EnelSpTokens
from .exceptions import (
    EnelSpApiClientAuthenticationError,
    EnelSpApiClientCommunicationError,
    EnelSpApiClientError,
    EnelSpApiClientTokenRejectedError,
)
from .http_response import EnelSpHttpResponse
from .parsers import (
    parse_account,
    parse_bill_compositions,
    parse_bills,
    parse_service_body,
    parse_services_token,
    parse_token_claims,
    parse_user_tokens,
)
from .pkce import code_challenge, random_url_safe_text

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

    from ..models import (
        EnelSpAccount,
        EnelSpBill,
        EnelSpBillComposition,
        EnelSpInstallation,
        JsonObject,
    )


REQUEST_TIMEOUT_SECONDS = 60
_TOKEN_EXPIRY_MARGIN_SECONDS = 60
_MAX_AUTHORIZATION_REDIRECTS = 5
_AUTH_FAILURE_QUERY = "authFailure"
_APP_REDIRECT = URL(APP_REDIRECT_URI)
_EXPIRED_SERVICES_TOKEN_STATUSES = frozenset({HTTPStatus.UNAUTHORIZED, 498})
# O provedor recusa um refresh_token vencido com um 400 que não se distingue de
# outras recusas. Só um pedido lento ou em excesso não diz nada sobre o token.
_REJECTED_REFRESH_TOKEN_STATUSES = frozenset(range(400, 500)) - {
    HTTPStatus.REQUEST_TIMEOUT,
    HTTPStatus.TOO_MANY_REQUESTS,
}
_CHANNEL = "ZINT"
_WEB_SYSTEM = "WEB"
_REQUESTED_FLAG = "X"

type _Gateway = Literal["exp-portalsp-pro", "exp-portalweb-pro"]
_APP_HEADERS: Mapping[str, str] = {
    "User-Agent": "Dart/3.6 (dart:io)",
    "source_channel": APP_SOURCE_CHANNEL,
    "touchpoint": "APP",
}


def _returned_to_app(url: URL) -> bool:
    """Indica se o provedor redirecionou ao deep link do app."""
    return (url.scheme, url.host) == (_APP_REDIRECT.scheme, _APP_REDIRECT.host)


def _describe_redirect(response: EnelSpHttpResponse) -> str:
    """Resume uma resposta inesperada do provedor sem vazar a query string."""
    location = response.location
    destination = f"{location.host or ''}{location.path}" if location else "nowhere"

    return f"HTTP {response.status} to {destination}"


def _service_timestamp() -> str:
    """Retorna o timestamp da requisição no formato que os serviços esperam."""
    return (
        datetime.now(tz=UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    )


def _installation_keys(installation: EnelSpInstallation) -> JsonObject:
    """Retorna as chaves SAP que identificam a instalação nos serviços."""
    return {
        "I_PARTNER": installation.partner,
        "I_VERTRAG": installation.contract,
        "I_VKONT": installation.contract_account,
    }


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

        Uma recusa a um token recém-emitido não diz nada sobre as credenciais, então a
        segunda é um erro comum da API e não abre o reauth.
        """
        services_token = await self._async_services_token()
        try:
            return await call()
        except EnelSpApiClientTokenRejectedError:
            LOGGER.debug("Services token rejected; renewing the session")

        await self._async_services_token(rejected=services_token)

        return await call()

    async def _async_services_token(self, *, rejected: str | None = None) -> str | None:
        """
        Retorna o ``enel-jwt-token``, renovado se ele expirou ou é o recusado.

        Duas chamadas simultâneas podem ter o mesmo token recusado; a segunda encontra
        aqui o que a primeira já renovou.
        """
        async with self._login_lock:
            if (
                self._tokens.services_token in (None, rejected)
                or time.time() >= self._tokens.services_token_expires_at
            ):
                await self._async_open_services_session(
                    await self._async_renew_id_token()
                )

            return self._tokens.services_token

    async def _async_renew_id_token(self) -> str:
        """
        Obtém um ``id_token`` novo, pelo ``refresh_token`` quando há um.

        Só a recusa do provedor descarta o ``refresh_token`` e volta à senha. Uma
        resposta em JSON sem o ``id_token`` também é uma recusa: sem a senha, ela se
        repetiria para sempre. Numa falha de rede ou do próprio provedor o token
        continua valendo para a próxima tentativa.
        """
        if self._tokens.refresh_token is not None:
            try:
                return await self._async_refresh_id_token(self._tokens.refresh_token)
            except EnelSpApiClientTokenRejectedError as exception:
                LOGGER.debug("Refresh token rejected; logging in again: %s", exception)
                await self._async_store_tokens(
                    replace(self._tokens, refresh_token=None)
                )

        return await self._async_log_in_with_password()

    async def _async_log_in_with_password(self) -> str:
        """Percorre o OIDC do app com as credenciais e retorna o ``id_token``."""
        code_verifier = random_url_safe_text(48)
        state = random_url_safe_text(16)
        authorize_url = URL(f"{ACCOUNTS_BASE_URL}/oauth2/authorize").with_query(
            response_type="code",
            client_id=APP_OIDC_CLIENT_ID,
            scope="openid",
            redirect_uri=APP_REDIRECT_URI,
            code_challenge_method="S256",
            code_challenge=code_challenge(code_verifier),
            state=state,
            nonce=random_url_safe_text(16),
        )
        landing = await self._async_request(authorize_url)
        redirect = (
            landing
            if _returned_to_app(landing.location)
            else await self._async_submit_credentials(landing)
        )
        authorization = redirect.location.query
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
        session_data_key = landing.location.query.get("sessionDataKey")
        if not session_data_key:
            msg = (
                "Failed to log in: the identity provider did not start a session, "
                f"got {_describe_redirect(landing)}"
            )
            raise EnelSpApiClientError(msg)

        reply = await self._async_request(
            URL(f"{ACCOUNTS_BASE_URL}/commonauth"),
            form={
                "username": self._username,
                "password": self._password,
                "sessionDataKey": session_data_key,
                "tocommonauth": "true",
            },
        )
        if _AUTH_FAILURE_QUERY in reply.location.query:
            msg = "Failed to log in: the identity provider rejected the credentials"
            raise EnelSpApiClientAuthenticationError(msg)

        for _ in range(_MAX_AUTHORIZATION_REDIRECTS):
            if _returned_to_app(reply.location):
                return reply

            if reply.location.host != URL(ACCOUNTS_BASE_URL).host:
                break

            reply = await self._async_request(reply.location)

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
            rejection_statuses=_REJECTED_REFRESH_TOKEN_STATUSES,
        )
        LOGGER.debug("Refreshed the Enel identity token")

        return id_token

    async def _async_request_user_tokens(
        self,
        path: str,
        body: JsonObject,
        rejection_statuses: frozenset[int] = frozenset(),
    ) -> str:
        """
        Pede os tokens do usuário e guarda o ``refresh_token`` que veio junto.

        O ``refresh_token`` gira a cada uso e o anterior deixa de valer, então o
        novo é guardado antes de qualquer outra coisa.
        """
        reply = await self._async_request(
            URL(f"{IDENTITY_GATEWAY_URL}/{path}"),
            body=body,
            rejection_statuses=rejection_statuses,
        )
        tokens = parse_user_tokens(reply.text)
        if tokens.refresh_token is not None:
            await self._async_store_tokens(
                replace(self._tokens, refresh_token=tokens.refresh_token)
            )

        if tokens.id_token is None:
            msg = "Failed to obtain the user tokens: no id_token"
            raise EnelSpApiClientTokenRejectedError(msg)

        return tokens.id_token

    async def _async_open_services_session(self, id_token: str) -> None:
        """Troca o ``id_token`` pelo ``enel-jwt-token`` dos serviços."""
        enel_id = parse_token_claims(id_token).subject
        if enel_id is None:
            msg = "Failed to open the services session: the id_token names nobody"
            raise EnelSpApiClientError(msg)

        reply = await self._async_request(
            URL(f"{SERVICES_BASE_URL}/exp-autenticar-aux-pro/api/token"),
            body={"jwks-base64": id_token},
            headers={
                "client_id": APP_SERVICES_CLIENT_ID,
                "client_secret": APP_SERVICES_CLIENT_SECRET,
            },
        )
        token = parse_services_token(reply.text)
        await self._async_store_tokens(
            replace(
                self._tokens,
                enel_id=enel_id,
                services_token=token,
                services_token_expires_at=(
                    (parse_token_claims(token).expires_at or 0)
                    - _TOKEN_EXPIRY_MARGIN_SECONDS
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
        answer = await self._async_call_service(
            gateway="exp-portalsp-pro",
            path="getloginv2",
            functionality="getloginv2",
            request_body={
                "I_ENELID": self._tokens.enel_id,
                "I_BANDEIRA": _REQUESTED_FLAG,
            },
        )

        return parse_account(
            self._tokens.enel_id, parse_service_body(answer, "the account")
        )

    async def _async_fetch_bills(
        self, installation: EnelSpInstallation
    ) -> tuple[EnelSpBill, ...]:
        """
        Chama o serviço de histórico de consumo para uma instalação.

        O ``usagehistory`` só lê uma tabela que o SAP reconstrói quando o
        ``portalinfo`` é chamado, como faz a tela inicial do portal. Sem essa chamada
        antes, o histórico para no dia em que o cliente abriu o portal pela última vez
        e as contas novas nunca aparecem.
        """
        answer = await self._async_call_service(
            gateway="exp-portalsp-pro",
            path="portalinfo",
            functionality="portalinfo",
            request_body={
                "I_COD_SERV": "TC",
                "I_SERVICOS": _REQUESTED_FLAG,
                "I_PREFERENCIA_FULL": "",
                "I_ALERTAS_FULL": "",
                "I_CONTAS": _REQUESTED_FLAG,
                "I_ENELID": self._tokens.enel_id,
                "I_ANLAGE": installation.number,
                **_installation_keys(installation),
            },
        )
        parse_service_body(answer, "the portal overview", is_required=False)

        answer = await self._async_call_service(
            gateway="exp-portalsp-pro",
            path="usagehistory",
            functionality="usagehistory",
            request_body={
                "I_COD_SERV": "AF",
                "I_SSO_GUID": "GUID",
                **_installation_keys(installation),
            },
        )

        return parse_bills(parse_service_body(answer, "the usage history"))

    async def _async_fetch_bill_compositions(
        self, installation: EnelSpInstallation
    ) -> tuple[EnelSpBillComposition, ...]:
        """Chama o serviço de composição das contas para uma instalação."""
        answer = await self._async_call_service(
            gateway="exp-portalweb-pro",
            path="validatecomposicaofatura",
            functionality="getIndicadores",
            request_body={"I_COD_SERV": "HF", **_installation_keys(installation)},
        )

        return parse_bill_compositions(
            parse_service_body(answer, "the bill composition")
        )

    async def _async_call_service(
        self,
        *,
        gateway: _Gateway,
        path: str,
        functionality: str,
        request_body: JsonObject,
    ) -> str:
        """Chama um serviço apoiado no SAP e retorna o texto da resposta."""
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
        reply = await self._async_request(
            URL(f"{SERVICES_BASE_URL}/{gateway}/api/{path}"),
            body=payload,
            headers={
                "enel-jwt-token": self._tokens.services_token or "",
                "tid": request_id,
                "sid": self._session_id,
            },
            rejection_statuses=_EXPIRED_SERVICES_TOKEN_STATUSES,
        )

        return reply.text

    async def _async_request(
        self,
        url: URL,
        *,
        form: Mapping[str, str] | None = None,
        body: JsonObject | None = None,
        headers: Mapping[str, str] | None = None,
        rejection_statuses: frozenset[int] = frozenset(),
    ) -> EnelSpHttpResponse:
        """
        Executa um POST quando há corpo, senão um GET, sem seguir redirecionamentos.

        O provedor de identidade termina num deep link ``enelfd://`` que nenhum
        cliente HTTP abre, então os redirecionamentos são seguidos à mão.

        ``rejection_statuses`` são os status com que este endereço recusa o token
        enviado. Os erros citam só o caminho e são levantados com ``from None``: a
        query string leva a sessão de login e o código de autorização, e o aiohttp
        cita a URL nas mensagens dele.
        """
        try:
            async with (
                asyncio.timeout(REQUEST_TIMEOUT_SECONDS),
                self._session.request(
                    method="get" if form is None and body is None else "post",
                    url=url,
                    data=form,
                    json=body,
                    headers={**_APP_HEADERS, **(headers or {})},
                    allow_redirects=False,
                ) as response,
            ):
                if response.status in rejection_statuses:
                    msg = f"Failed to fetch {url.path}: HTTP {response.status}"
                    raise EnelSpApiClientTokenRejectedError(msg)

                if response.status >= HTTPStatus.BAD_REQUEST:
                    msg = f"Failed to fetch {url.path}: HTTP {response.status}"
                    raise EnelSpApiClientCommunicationError(msg)

                return EnelSpHttpResponse(
                    status=response.status,
                    location=URL(response.headers.get("Location", "")),
                    text=await response.text(),
                )
        except TimeoutError:
            msg = (
                f"Failed to fetch {url.path}: no answer in {REQUEST_TIMEOUT_SECONDS} s"
            )
            raise EnelSpApiClientCommunicationError(msg) from None
        except (aiohttp.ClientError, OSError) as exception:
            msg = f"Failed to fetch {url.path}: {type(exception).__name__}"
            raise EnelSpApiClientCommunicationError(msg) from None
        except ValueError:
            msg = f"Failed to fetch {url.path}: the answer is not readable"
            raise EnelSpApiClientError(msg) from None
