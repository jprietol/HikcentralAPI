import base64
import hashlib
import hmac
import logging
import time
import uuid
from types import TracebackType
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests
from typing_extensions import Self

from JSON.jsonLib import serialize_json

logger = logging.getLogger(__name__)

Timeout = float | tuple[float, float]


class HikCentralError(Exception):
    """Error de transporte, HTTP o negocio devuelto por HikCentral."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class HikCentralAPI:
    """Cliente para HikCentral Professional OpenAPI mediante Artemis."""

    DEFAULT_TIMEOUT: tuple[float, float] = (5.0, 30.0)
    SUPPORTED_METHODS = frozenset({"GET", "POST"})

    def __init__(
        self,
        host: str,
        port: int | str | None,
        Ak: str,
        SK: str,
        verify_ssl: bool | str = True,
        debug: bool = False,
        session: requests.Session | None = None,
    ) -> None:
        self.__host = self._normalize_host(host)
        self.__port = self._normalize_port(port)
        self.__AK = self._normalize_credential(Ak, "App Key")
        self.__SK = self._normalize_credential(SK, "Secret Key")
        self.verify_ssl = self._normalize_verify_ssl(verify_ssl)
        self.debug = debug

        self._validate_host_port()

        self.session = session or requests.Session()
        self.session.verify = self.verify_ssl

    @staticmethod
    def _normalize_credential(value: str, name: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} no puede estar vacío.")
        return value.strip()

    @staticmethod
    def _normalize_host(host: str) -> str:
        if not isinstance(host, str) or not host.strip():
            raise ValueError("El host no puede estar vacío.")

        normalized = host.strip().rstrip("/")
        parsed = urlsplit(normalized)

        if parsed.scheme.lower() not in {"http", "https"}:
            raise ValueError("El host debe comenzar con http:// o https://.")
        if not parsed.hostname:
            raise ValueError("El host debe incluir un nombre o una dirección IP.")
        if parsed.username or parsed.password:
            raise ValueError("El host no debe contener credenciales.")
        if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
            raise ValueError("El host no debe contener rutas, consultas ni fragmentos.")

        try:
            _ = parsed.port
        except ValueError as error:
            raise ValueError("El puerto incluido en el host no es válido.") from error

        return urlunsplit(
            (parsed.scheme.lower(), parsed.netloc, "", "", "")
        ).rstrip("/")

    @staticmethod
    def _normalize_port(port: int | str | None) -> int | None:
        if port is None or port == "":
            return None
        if isinstance(port, bool):
            raise TypeError("El puerto debe ser un número entre 1 y 65535.")

        try:
            normalized = int(port)
        except (TypeError, ValueError) as error:
            raise ValueError(
                "El puerto debe ser un número entre 1 y 65535."
            ) from error

        if not 1 <= normalized <= 65535:
            raise ValueError("El puerto debe estar entre 1 y 65535.")
        return normalized

    @staticmethod
    def _normalize_verify_ssl(verify_ssl: bool | str) -> bool | str:
        if isinstance(verify_ssl, bool):
            return verify_ssl
        if isinstance(verify_ssl, str) and verify_ssl.strip():
            return verify_ssl.strip()
        raise ValueError("verify_ssl debe ser un booleano o una ruta de certificado.")

    def _validate_host_port(self) -> None:
        host_port = urlsplit(self.__host).port
        if host_port is not None:
            if self.__port is not None and host_port != self.__port:
                raise ValueError(
                    "El puerto del host no coincide con el parámetro port."
                )
            self.__port = host_port

    def _base_url(self) -> str:
        parsed = urlsplit(self.__host)
        if parsed.port is not None or self.__port is None:
            return self.__host

        netloc = f"{parsed.netloc}:{self.__port}"
        return urlunsplit((parsed.scheme, netloc, "", "", ""))

    @staticmethod
    def _normalize_endpoint(endpoint: str) -> str:
        if not isinstance(endpoint, str) or not endpoint.strip():
            raise ValueError("El endpoint no puede estar vacío.")

        parsed = urlsplit(endpoint.strip())
        if parsed.scheme or parsed.netloc:
            raise ValueError("El endpoint debe ser una URI, no una URL completa.")
        if parsed.fragment:
            raise ValueError("El endpoint no debe contener fragmentos.")

        path = "/" + parsed.path.lstrip("/")
        if parsed.query:
            return f"{path}?{parsed.query}"
        return path

    def getHost(self) -> str:
        return self.__host

    def setHost(self, host: str) -> None:
        previous_host = self.__host
        self.__host = self._normalize_host(host)
        try:
            self._validate_host_port()
        except ValueError:
            self.__host = previous_host
            raise

    def getPort(self) -> int | None:
        return self.__port

    def setPort(self, port: int | str | None) -> None:
        previous_port = self.__port
        self.__port = self._normalize_port(port)
        try:
            self._validate_host_port()
        except ValueError:
            self.__port = previous_port
            raise

    def getAppKey(self) -> str:
        return self.__AK

    def setAppKey(self, AK: str) -> None:
        self.__AK = self._normalize_credential(AK, "App Key")

    def getSecretKey(self) -> str:
        return self.__SK

    def setSecretKey(self, SK: str) -> None:
        self.__SK = self._normalize_credential(SK, "Secret Key")

    def get(
        self,
        endpoint: str,
        *,
        timeout: Timeout | None = None,
    ) -> Any:
        return self._request("GET", endpoint, timeout=timeout)

    def post(
        self,
        endpoint: str,
        body: Any = None,
        *,
        timeout: Timeout | None = None,
    ) -> Any:
        return self._request("POST", endpoint, body, timeout=timeout)

    def _request(
        self,
        method: str,
        endpoint: str,
        body: Any = None,
        timeout: Timeout | None = None,
    ) -> Any:
        method = method.upper()
        if method not in self.SUPPORTED_METHODS:
            raise ValueError(f"Método HTTP no soportado: {method}")

        normalized_endpoint = self._normalize_endpoint(endpoint)
        url = self._base_url() + normalized_endpoint
        body_text = serialize_json(body)
        headers = self._headers(method=method, endpoint=normalized_endpoint)

        if self.debug:
            logger.debug("HikCentral request: %s %s", method, url)

        try:
            response = self.session.request(
                method=method,
                url=url,
                headers=headers,
                data=body_text.encode("utf-8") if body_text else None,
                timeout=timeout if timeout is not None else self.DEFAULT_TIMEOUT,
            )
        except requests.exceptions.Timeout as error:
            raise HikCentralError(
                f"Tiempo de conexión o lectura agotado: {url}"
            ) from error
        except requests.exceptions.ConnectionError as error:
            raise HikCentralError(
                f"No fue posible conectarse con HikCentral: {url}"
            ) from error
        except requests.exceptions.RequestException as error:
            raise HikCentralError(
                f"Error realizando la solicitud a HikCentral: {error}"
            ) from error

        if not 200 <= response.status_code < 300:
            raise HikCentralError(
                f"HTTP {response.status_code}: {response.text}",
                status_code=response.status_code,
            )

        try:
            data = response.json()
        except ValueError:
            return response.text

        if isinstance(data, dict):
            code = str(data.get("code", "0"))
            if code != "0":
                message = data.get("msg", data.get("message"))
                raise HikCentralError(
                    f"HikCentral error code={code}, msg={message}",
                    code=code,
                )

        return data

    def _headers(self, method: str, endpoint: str) -> dict[str, str]:
        timestamp = str(int(time.time() * 1000))
        nonce = str(uuid.uuid4())

        accept = "*/*"
        content_type = "application/json;charset=UTF-8"

        ca_headers = {
            "x-ca-key": self.__AK,
            "x-ca-nonce": nonce,
            "x-ca-timestamp": timestamp,
        }

        signature = self._build_signature(
            method=method,
            endpoint=endpoint,
            accept=accept,
            content_type=content_type,
            ca_headers=ca_headers,
        )

        return {
            "Accept": accept,
            "Content-Type": content_type,
            "X-Ca-Key": self.__AK,
            "X-Ca-Nonce": nonce,
            "X-Ca-Timestamp": timestamp,
            "X-Ca-Signature": signature,
            "X-Ca-Signature-Headers": "x-ca-key,x-ca-nonce,x-ca-timestamp",
        }

    def _build_signature(
        self,
        method: str,
        endpoint: str,
        accept: str,
        content_type: str,
        ca_headers: dict[str, str],
    ) -> str:
        canonical_uri = self._canonical_path(endpoint)
        signed_header_lines = [
            f"{key}:{ca_headers[key]}" for key in sorted(ca_headers)
        ]

        # Artemis solo incluye en la cadena los encabezados que realmente
        # existen. Como no enviamos Content-MD5 ni Date, tampoco se agregan
        # líneas vacías para ellos.
        string_to_sign = "\n".join(
            [
                method.upper(),
                accept,
                content_type,
                *signed_header_lines,
                canonical_uri,
            ]
        )

        digest = hmac.new(
            self.__SK.encode("utf-8"),
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        return base64.b64encode(digest).decode("utf-8")

    def _canonical_path(self, endpoint: str) -> str:
        normalized_endpoint = self._normalize_endpoint(endpoint)
        parsed = urlsplit(normalized_endpoint)

        if not parsed.query:
            return parsed.path

        params = parse_qsl(parsed.query, keep_blank_values=True)
        params.sort()
        return parsed.path + "?" + urlencode(params)

    def get_version(self) -> Any:
        return self.post("/artemis/api/common/v1/version", {})

    def get_access_events_by_person_name(
        self,
        person_name: str,
        start_time: str,
        end_time: str,
        page_no: int = 1,
        page_size: int = 100,
    ) -> Any:
        body = {
            "pageNo": page_no,
            "pageSize": page_size,
            "startTime": start_time,
            "endTime": end_time,
            "personName": person_name,
            "sortField": "SwipeTime",
            "orderType": 1,
        }
        return self.post("/artemis/api/acs/v1/door/events", body)

    def get_access_devices(
        self,
        page_no: int = 1,
        page_size: int = 100,
    ) -> Any:
        body = {"pageNo": page_no, "pageSize": page_size}
        return self.post(
            "/artemis/api/resource/v1/acsDevice/acsDeviceList",
            body,
        )

    def get_doors(
        self,
        page_no: int = 1,
        page_size: int = 100,
    ) -> Any:
        body = {"pageNo": page_no, "pageSize": page_size}
        return self.post(
            "/artemis/api/resource/v1/acsDoor/acsDoorList",
            body,
        )

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


def get_version(api_instance: HikCentralAPI) -> Any:
    """Compatibilidad con la función pública existente."""

    return api_instance.get_version()
