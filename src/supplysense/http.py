"""Cliente HTTP cortés, compartido por todas las fuentes.

* Peticiones en serie, al menos ``min_interval`` segundos entre una y otra al mismo host.
* User-Agent genérico y descriptivo, sin datos personales.
* Reintentos con espera exponencial en errores de red, 429 y 5xx.
* Un host que falla dos veces seguidas por red (sin respuesta) se da por caído en la corrida, y
  cada fuente tiene un tope de tiempo (``deadline``): un portal que no contesta no tumba la
  actualización de las demás.
* Descargas grandes en streaming a disco, con GET condicional (ETag / Last-Modified).
* Verificación TLS completa con los certificados raíz de certifi más los intermedios oficiales de
  ``certs/`` que algunos servidores de gobierno no envían (por ejemplo RapidSSL TLS RSA CA G1, de
  DigiCert, en finanzas.bcs.gob.mx). No se desactiva ninguna verificación.
* Hosts oficiales con guion bajo en el nombre (``UNDERSCORE_HOSTS``): OpenSSL no acepta un
  certificado comodín sobre una etiqueta con "_". Para ellos la cadena se verifica igual que
  siempre y el nombre se compara contra el certificado con ``wildcard_matches``, que solo suma
  "_" a los caracteres válidos; si no coincide, la conexión se corta en el saludo TLS, antes de
  enviar nada.
"""

from __future__ import annotations

import logging
import re
import ssl
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import certifi
import httpx

from . import __version__

log = logging.getLogger(__name__)

USER_AGENT = f"SupplySense/{__version__} (+https://github.com/BEG-lag/SupplySense)"
RETRY_STATUS = {429, 500, 502, 503, 504}
CONNECT_TIMEOUT = 20.0
MAX_HOST_FAILS = 2


CERTS_DIR = Path(__file__).parent / "certs"


def ssl_context() -> ssl.SSLContext:
    """Raíces de certifi más los intermedios incluidos en ``certs/``."""
    context = ssl.create_default_context(cafile=certifi.where())
    for pem in sorted(CERTS_DIR.glob("*.pem")):
        context.load_verify_locations(cafile=str(pem))
    return context


# Aprobado por BEG el 14-12-2026 para Sonora (API de CompraNet Sonora v2).
UNDERSCORE_HOSTS = frozenset({"compranetv2_2.sonora.gob.mx"})
_LABEL = re.compile(r"^[a-z0-9_-]+$")


def wildcard_matches(hostname: str, cert: dict[str, Any]) -> bool:
    """¿El nombre coincide con algún DNS del certificado? Igual que OpenSSL (un comodín cubre una
    sola etiqueta, nunca un dominio de primer nivel), salvo que la etiqueta puede llevar "_"."""
    host = hostname.lower().rstrip(".")
    first, _, rest = host.partition(".")
    for kind, value in cert.get("subjectAltName", ()):
        name = value.lower().rstrip(".") if kind == "DNS" else ""
        if not name:
            continue
        if name == host:
            return True
        wildcard = name.startswith("*.") and rest == name[2:] and rest.count(".") >= 1
        if wildcard and _LABEL.match(first):
            return True
    return False


class _UnderscoreSocket(ssl.SSLSocket):
    def do_handshake(self, block: bool = False) -> None:
        super().do_handshake(block)
        if not wildcard_matches(self.server_hostname or "", self.getpeercert() or {}):
            self.close()
            raise ssl.SSLCertVerificationError(
                f"CERTIFICATE_VERIFY_FAILED: {self.server_hostname} no coincide con el certificado"
            )


def underscore_context() -> ssl.SSLContext:
    """Misma verificación de cadena que ``ssl_context``; el nombre lo revisa
    ``_UnderscoreSocket`` en vez de OpenSSL."""
    context = ssl_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_REQUIRED
    context.sslsocket_class = _UnderscoreSocket
    return context


class FetchError(RuntimeError):
    """Una fuente no se pudo leer; quien llama lo registra y sigue. ``status`` es el código HTTP
    cuando el servidor respondió con error."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class PoliteClient:
    def __init__(
        self,
        *,
        min_interval: float = 1.0,
        timeout: float = 120.0,
        retries: int = 3,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.min_interval = min_interval
        self.retries = retries
        self.deadline: float | None = None  # time.monotonic() tope para la fuente en curso
        self._last: dict[str, float] = {}
        self._fails: dict[str, int] = {}
        self._dead: set[str] = set()
        self._timeout = timeout
        self._transport = transport
        self._client = self._make_client(ssl_context())
        self._underscore_client: httpx.Client | None = None

    def _make_client(self, context: ssl.SSLContext) -> httpx.Client:
        return httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(self._timeout, connect=CONNECT_TIMEOUT),
            verify=context,
            follow_redirects=True,
            transport=self._transport,
        )

    def _client_for(self, url: str) -> httpx.Client:
        if urlsplit(url).hostname not in UNDERSCORE_HOSTS:
            return self._client
        if self._underscore_client is None:
            self._underscore_client = self._make_client(underscore_context())
        return self._underscore_client

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()
        if self._underscore_client is not None:
            self._underscore_client.close()

    def _wait(self, host: str) -> None:
        last = self._last.get(host)
        if last is not None:
            delay = self.min_interval - (time.monotonic() - last)
            if delay > 0:
                time.sleep(delay)
        self._last[host] = time.monotonic()

    def _check(self, host: str) -> None:
        if host in self._dead:
            raise FetchError(f"{host} no responde en esta corrida")
        if self.deadline is not None and time.monotonic() > self.deadline:
            raise FetchError("se acabó el tiempo asignado a esta fuente")

    def _network_failure(self, host: str, exc: Exception) -> None:
        self._fails[host] = self._fails.get(host, 0) + 1
        if self._fails[host] >= MAX_HOST_FAILS:
            self._dead.add(host)
            if "CERTIFICATE_VERIFY_FAILED" in str(exc):
                raise FetchError(f"{host}: el certificado TLS no se pudo verificar")
            raise FetchError(f"{host} no responde: se deja para la siguiente corrida")

    def request(
        self, method: str, url: str, *, retries: int | None = None, **kwargs: Any
    ) -> httpx.Response:
        host = urlsplit(url).netloc
        error: Exception | None = None
        retries = self.retries if retries is None else retries
        for attempt in range(retries + 1):
            self._check(host)
            self._wait(host)
            try:
                response = self._client_for(url).request(method, url, **kwargs)
            except httpx.HTTPError as exc:
                error = exc
                log.warning("%s %s falló (%s), intento %d", method, url, exc, attempt + 1)
                self._network_failure(host, exc)
            else:
                self._fails[host] = 0
                if response.status_code not in RETRY_STATUS:
                    return response
                error = FetchError(f"HTTP {response.status_code} en {url}")
                log.warning(
                    "%s %s respondió %d, intento %d", method, url, response.status_code, attempt + 1
                )
                retry_after = response.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    time.sleep(min(int(retry_after), 60))
            if attempt < retries:
                time.sleep(min(2**attempt * 2, 30))
        raise FetchError(f"Se abandona {url}: {error}")

    def get_ok(self, url: str, **kwargs: Any) -> httpx.Response:
        response = self.request("GET", url, **kwargs)
        if response.status_code != 200:
            raise FetchError(f"HTTP {response.status_code} en {url}")
        return response

    def post_ok(self, url: str, **kwargs: Any) -> httpx.Response:
        response = self.request("POST", url, **kwargs)
        if response.status_code != 200:
            raise FetchError(f"HTTP {response.status_code} en {url}")
        return response

    def download(
        self, url: str, dest: Path, validators: dict[str, str] | None = None
    ) -> dict[str, str] | None:
        """Descarga ``url`` a ``dest``. Devuelve los validadores nuevos, o None si el servidor
        dice que no cambió (304) y ``dest`` ya existe."""
        headers: dict[str, str] = {}
        if validators and dest.exists():
            if validators.get("etag"):
                headers["If-None-Match"] = validators["etag"]
            if validators.get("last_modified"):
                headers["If-Modified-Since"] = validators["last_modified"]
        host = urlsplit(url).netloc
        error: Exception | None = None
        for attempt in range(self.retries + 1):
            self._check(host)
            self._wait(host)
            tmp = dest.with_suffix(dest.suffix + ".part")
            try:
                with self._client_for(url).stream("GET", url, headers=headers) as response:
                    if response.status_code == 304:
                        return None
                    if response.status_code != 200:
                        raise FetchError(
                            f"HTTP {response.status_code} en {url}", status=response.status_code
                        )
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with tmp.open("wb") as fh:
                        for chunk in response.iter_bytes(1 << 20):
                            fh.write(chunk)
                    tmp.replace(dest)
                    return {
                        "etag": response.headers.get("ETag", ""),
                        "last_modified": response.headers.get("Last-Modified", ""),
                    }
            except (httpx.HTTPError, FetchError) as exc:
                tmp.unlink(missing_ok=True)
                if isinstance(exc, FetchError) and exc.status == 404:
                    raise  # el archivo no existe: reintentar no sirve
                error = exc
                log.warning("descarga %s falló (%s), intento %d", url, exc, attempt + 1)
                if isinstance(exc, httpx.TransportError):
                    self._network_failure(host, exc)
            if attempt < self.retries:
                time.sleep(min(2**attempt * 5, 60))
        raise FetchError(f"Se abandona la descarga de {url}: {error}")
