# HikCentral API

Cliente Python para consumir HikCentral Professional OpenAPI mediante el gateway
Artemis. El paquete genera la firma HMAC-SHA256 requerida por HikCentral y ofrece
solicitudes GET/POST, validación de respuestas y métodos comunes de control de
acceso.

## Instalación

```bash
pip install .
```

Para desarrollo y pruebas:

```bash
pip install -e ".[dev]"
```

## Uso básico

```python
from Hikcentral import HikCentralAPI, HikCentralError

try:
    with HikCentralAPI(
        host="https://192.168.1.100",
        port=443,
        Ak="TU_APP_KEY",
        SK="TU_SECRET_KEY",
    ) as api:
        print(api.get_version())
except HikCentralError as error:
    print(error)
```

El host puede contener el puerto si coincide con `port`:

```python
HikCentralAPI("https://192.168.1.100:443", 443, "AK", "SK")
```

Los endpoints pueden proporcionarse con o sin `/` inicial. El cliente los
normaliza antes de construir la URL y antes de calcular la firma.

## SSL

La verificación SSL está activa de manera predeterminada. Si HikCentral utiliza
una autoridad certificadora privada, pase la ruta del certificado:

```python
HikCentralAPI(host, 443, app_key, secret_key, verify_ssl="ca-hikcentral.pem")
```

Use `verify_ssl=False` solamente en entornos controlados de desarrollo.

## Métodos incluidos

- `get_version()`
- `get_access_events_by_person_name(...)`
- `get_access_devices(...)`
- `get_doors(...)`
- `get(endpoint)` y `post(endpoint, body)` para otros endpoints Artemis.

## Pruebas

```bash
pytest
```

## Creacion de libreria.

```python
python -m pip install build
python -m build
```
