import logging

import pytest
import requests

from Hikcentral import HikCentralAPI, HikCentralError, __version__, get_version


class FakeResponse:
    def __init__(self, status_code=200, data=None, text="", json_error=False):
        self.status_code = status_code
        self._data = {"code": "0", "data": {}} if data is None else data
        self.text = text
        self.json_error = json_error

    def json(self):
        if self.json_error:
            raise ValueError("La respuesta no es JSON")
        return self._data


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response or FakeResponse()
        self.error = error
        self.verify = None
        self.closed = False
        self.last_request = None

    def request(self, **kwargs):
        self.last_request = kwargs
        if self.error:
            raise self.error
        return self.response

    def close(self):
        self.closed = True


def make_api(*, host="https://192.168.1.100", port=443, session=None, **kwargs):
    return HikCentralAPI(
        host=host,
        port=port,
        Ak="test-ak",
        SK="test-sk",
        session=session,
        **kwargs,
    )


def test_version_is_consistent_with_project():
    assert __version__ == "1.0.0"


def test_builds_url_with_explicit_port_and_normalizes_endpoint():
    session = FakeSession()
    api = make_api(session=session)

    api.post("artemis/api/common/v1/version", {})

    assert session.last_request["url"] == (
        "https://192.168.1.100:443/artemis/api/common/v1/version"
    )
    assert session.last_request["timeout"] == (5.0, 30.0)


def test_does_not_duplicate_port_already_in_host():
    session = FakeSession()
    api = make_api(
        host="https://192.168.1.100:443",
        port=443,
        session=session,
    )

    api.get("/artemis/api/common/v1/version")

    assert session.last_request["url"].startswith(
        "https://192.168.1.100:443/artemis/"
    )
    assert ":443:443" not in session.last_request["url"]


def test_rejects_conflicting_ports():
    with pytest.raises(ValueError, match="no coincide"):
        make_api(host="https://192.168.1.100:8443", port=443)


def test_uses_port_from_host_when_port_parameter_is_none():
    session = FakeSession()
    api = make_api(
        host="https://192.168.1.100:8443",
        port=None,
        session=session,
    )

    api.get("/health")

    assert api.getPort() == 8443
    assert session.last_request["url"] == "https://192.168.1.100:8443/health"


def test_allows_host_without_explicit_port():
    session = FakeSession()
    api = make_api(port=None, session=session)

    api.get("/health")

    assert session.last_request["url"] == "https://192.168.1.100/health"


@pytest.mark.parametrize("port", [0, 65536, "abc"])
def test_rejects_invalid_port(port):
    with pytest.raises(ValueError, match="puerto"):
        make_api(port=port)


def test_rejects_boolean_port():
    with pytest.raises(TypeError, match="puerto"):
        make_api(port=True)


@pytest.mark.parametrize(
    "host",
    [
        "",
        "192.168.1.100",
        "https://",
        "https://user:password@server",
        "https://server/base-path",
        "https://server?query=1",
        "https://server:invalid",
    ],
)
def test_rejects_invalid_host(host):
    with pytest.raises(ValueError):
        make_api(host=host)


@pytest.mark.parametrize("credentials", [("", "sk"), ("ak", "")])
def test_rejects_empty_credentials(credentials):
    app_key, secret_key = credentials

    with pytest.raises(ValueError, match="vacío"):
        HikCentralAPI("https://server", 443, app_key, secret_key)


def test_accepts_ca_bundle_path_for_ssl_verification():
    session = FakeSession()

    make_api(session=session, verify_ssl=" certs/hikcentral-ca.pem ")

    assert session.verify == "certs/hikcentral-ca.pem"


@pytest.mark.parametrize("verify_ssl", [None, ""])
def test_rejects_invalid_ssl_verification_setting(verify_ssl):
    with pytest.raises(ValueError, match="verify_ssl"):
        make_api(verify_ssl=verify_ssl)


def test_getters_and_setters_preserve_valid_configuration():
    api = make_api(host="https://server", port=443)

    api.setHost("http://other-server")
    api.setPort(8080)
    api.setAppKey("new-ak")
    api.setSecretKey("new-sk")

    assert api.getHost() == "http://other-server"
    assert api.getPort() == 8080
    assert api.getAppKey() == "new-ak"
    assert api.getSecretKey() == "new-sk"


def test_setters_restore_previous_value_after_port_conflict():
    api = make_api(host="https://server:443", port=443)

    with pytest.raises(ValueError, match="no coincide"):
        api.setPort(8443)
    with pytest.raises(ValueError, match="no coincide"):
        api.setHost("https://other-server:8443")

    assert api.getHost() == "https://server:443"
    assert api.getPort() == 443


def test_rejects_absolute_endpoint():
    api = make_api()

    with pytest.raises(ValueError, match="URI"):
        api.get("https://other-server/artemis/api/common/v1/version")


@pytest.mark.parametrize("endpoint", ["", "   ", "/health#fragment"])
def test_rejects_invalid_endpoint(endpoint):
    api = make_api()

    with pytest.raises(ValueError):
        api.get(endpoint)


def test_rejects_unsupported_http_method():
    api = make_api()

    with pytest.raises(ValueError, match="no soportado"):
        api._request("DELETE", "/health")


def test_canonical_path_sorts_query_parameters():
    api = make_api()

    result = api._canonical_path("artemis/test?z=2&a=3&a=1")

    assert result == "/artemis/test?a=1&a=3&z=2"


def test_signature_is_stable_for_known_values(monkeypatch):
    api = make_api()
    monkeypatch.setattr("Hikcentral.apiHik.time.time", lambda: 1_720_000_000)
    monkeypatch.setattr(
        "Hikcentral.apiHik.uuid.uuid4",
        lambda: "00000000-0000-0000-0000-000000000001",
    )

    headers = api._headers(
        method="POST",
        endpoint="/artemis/api/common/v1/version",
    )

    assert headers["X-Ca-Timestamp"] == "1720000000000"
    assert headers["X-Ca-Nonce"] == (
        "00000000-0000-0000-0000-000000000001"
    )
    assert headers["X-Ca-Signature"] == (
        "UtidXcpdp0jLXyvv4Uxtn2hKKfEm8Yl4Gf2ctKKZbks="
    )


def test_http_error_preserves_status_code():
    session = FakeSession(FakeResponse(status_code=503, text="Unavailable"))
    api = make_api(session=session)

    with pytest.raises(HikCentralError) as captured:
        api.get("/artemis/api/common/v1/version")

    assert captured.value.status_code == 503
    assert captured.value.code is None


def test_hikcentral_error_preserves_business_code():
    session = FakeSession(
        FakeResponse(data={"code": "10002", "msg": "Invalid signature"})
    )
    api = make_api(session=session)

    with pytest.raises(HikCentralError) as captured:
        api.post("/artemis/api/common/v1/version", {})

    assert captured.value.code == "10002"
    assert "Invalid signature" in str(captured.value)


def test_returns_text_when_response_is_not_json():
    session = FakeSession(FakeResponse(text="OK", json_error=True))
    api = make_api(session=session)

    assert api.get("/health") == "OK"


def test_wraps_timeout_as_hikcentral_error():
    session = FakeSession(error=requests.exceptions.ReadTimeout("timeout"))
    api = make_api(session=session)

    with pytest.raises(HikCentralError, match="agotado"):
        api.get("/artemis/api/common/v1/version")


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (requests.exceptions.ConnectionError("offline"), "conectarse"),
        (requests.exceptions.InvalidURL("invalid"), "solicitud"),
    ],
)
def test_wraps_request_errors(error, message):
    session = FakeSession(error=error)
    api = make_api(session=session)

    with pytest.raises(HikCentralError, match=message):
        api.get("/health")


def test_debug_logs_only_method_and_url(caplog):
    session = FakeSession()
    api = make_api(session=session, debug=True)

    with caplog.at_level(logging.DEBUG, logger="Hikcentral.apiHik"):
        api.get("/health")

    assert "GET https://192.168.1.100:443/health" in caplog.text
    assert "test-sk" not in caplog.text
    assert "X-Ca-Signature" not in caplog.text


def test_convenience_methods_use_the_centralized_client():
    session = FakeSession()
    api = make_api(session=session)

    get_version(api)
    assert session.last_request["url"].endswith(
        "/artemis/api/common/v1/version"
    )

    api.get_access_events_by_person_name(
        "Juan",
        "2026-08-20T00:00:00-05:00",
        "2026-08-20T23:59:59-05:00",
        page_size=50,
    )
    assert session.last_request["url"].endswith(
        "/artemis/api/acs/v1/door/events"
    )
    assert b'"personName":"Juan"' in session.last_request["data"]

    api.get_access_devices(page_size=25)
    assert session.last_request["url"].endswith("acsDevice/acsDeviceList")

    api.get_doors(page_size=25)
    assert session.last_request["url"].endswith("acsDoor/acsDoorList")


def test_ssl_verification_is_enabled_by_default():
    session = FakeSession()

    make_api(session=session)

    assert session.verify is True


def test_context_manager_closes_session():
    session = FakeSession()

    with make_api(session=session):
        pass

    assert session.closed is True
