# Sistema de Gestión Digital de Estacionamientos

**Proyecto de Título — Ingeniería en Informática**
**Instituto Profesional IACC**

| | |
|---|---|
| **Autor** | Luis Rivero |
| **Carrera** | Ingeniería en Informática |
| **Institución** | Instituto Profesional IACC |
| **Año** | 2026 |
| **Tecnologías** | Python 3.12 · Flask · SQLAlchemy · Jinja2 · CSS responsivo · SQL Server · Docker |

---

## 1. Resumen

Este proyecto es una aplicación web para administrar estacionamientos de pago en Chile sin tickets de papel ni personal en la entrada. El conductor usa su celular para registrar el ingreso y pagar la salida. Para ello escanea un **código QR** en el recinto y escribe la **placa patente** de su vehículo.

El sistema registra la hora de entrada y de salida en el servidor, con la hora oficial de Chile (`America/Santiago`). Calcula el cobro según los minutos de permanencia, con una tarifa de **$30 CLP por minuto** que se puede cambiar. El conductor paga con **MercadoPago, Flow, Webpay (Transbank) o transferencia electrónica**. Un panel web permite al operador ver la ocupación y la recaudación en tiempo real.

Por ahora la aplicación funciona en un **entorno local**. Usa **SQL Server** en un contenedor Docker como base de datos persistente, y también funciona con SQLite (para pruebas) o PostgreSQL cambiando sólo la cadena de conexión.

## 2. Problema y objetivos

**Problema.** Muchos estacionamientos pequeños y medianos todavía usan tickets impresos y cobro manual. Esto genera:
- filas en la entrada y en la salida,
- errores al calcular el monto,
- pérdida de tickets,
- poca trazabilidad de lo recaudado.

**Objetivo general.** Desarrollar una aplicación web para celulares que digitalice el ciclo completo de una estadía (ingreso, cálculo del cobro, pago y cierre) usando la placa patente como identificador y códigos QR como punto de acceso.

**Objetivos específicos.**
1. Registrar el ingreso validando la patente chilena y el RUT del dueño (con su dígito verificador).
2. Calcular el cobro por minuto de forma exacta y transparente.
3. Ofrecer varios medios de pago mediante una arquitectura de adaptadores que se pueda ampliar.
4. Dar al operador un panel con ocupación y recaudación en tiempo real, y con los QR listos para imprimir.
5. Usar una base de datos persistente e intercambiable (SQL Server, PostgreSQL o SQLite) sin cambiar el código.

## 3. Funcionalidades

### 3.1 Check-in por QR (`/checkin`)
1. El conductor escanea el **QR de INGRESO** y se abre un formulario pensado para celular.
2. Ingresa:
   - **Placa patente.** Se pasa a mayúsculas y se le quitan espacios y guiones. Se aceptan los formatos chilenos:
     | Vehículo | Formatos | Ejemplos |
     |---|---|---|
     | Auto | moderno / antiguo | `BBCD12` / `AB1234` |
     | Moto | modernos / antiguo | `BBB12`, `BBB012` / `AB123` |
   - **RUT del dueño.** Se formatea mientras se escribe y se valida el dígito verificador con el algoritmo módulo 11. Acepta `K`.
3. El servidor guarda la **hora de llegada** y rechaza el ingreso si la patente ya tiene una **estadía abierta**. Esta regla también la impone la base de datos con un índice único parcial.
4. Se muestra un **comprobante digital** con la patente, la hora de ingreso, la tarifa y un recordatorio de usar el QR de salida.

### 3.2 Checkout y cobro por QR (`/checkout`)
1. El conductor escanea el **QR de SALIDA** e ingresa su patente.
2. El sistema busca la estadía abierta más reciente de esa patente y registra la **hora de salida**.
3. Calcula el cobro así:

   ```
   minutos = máx(1, ⌈(salida − ingreso) en segundos / 60⌉)
   total   = minutos × RATE_PER_MINUTE        (por defecto $30 CLP)
   ```
   - Una fracción de minuto se cobra como minuto completo, con un mínimo de 1 minuto.
   - Ejemplo: 10 min 5 s → 11 min → **$330**.
4. Muestra el detalle: hora de ingreso, hora de salida, minutos, tarifa y **total a pagar** en pesos chilenos.
5. El monto calculado se mantiene por 15 minutos para que el conductor alcance a pagar. Si pasa ese tiempo, se vuelve a calcular.

### 3.3 Pasarelas de pago
El conductor elige entre **MercadoPago**, **Flow**, **Webpay (Transbank)** o **Transferencia electrónica**.

Cada medio de pago es un **adaptador** que implementa la misma interfaz (`PaymentProvider`):
- `create_payment` inicia el pago,
- `handle_return` procesa el regreso del usuario desde la pasarela,
- `handle_webhook` recibe la notificación de la pasarela.

Así se puede agregar o reemplazar un proveedor sin tocar la lógica del negocio.

| Modo (`PAYMENT_MODE`) | Comportamiento |
|---|---|
| `simulated` (por defecto) | Una pasarela simulada permite **aprobar o rechazar** el pago. Al aprobarlo, la estadía se cierra. |
| `live` | Usa las integraciones reales. Las credenciales se configuran con variables de entorno y el código marca dónde integrar cada SDK. |

- La confirmación de un pago se puede recibir más de una vez sin efectos duplicados, lo que importa porque las pasarelas suelen reenviar sus notificaciones.
- Las transferencias quedan pendientes hasta que el operador las confirma en el panel.

### 3.4 Panel de operación (`/admin`)
- Acceso protegido con contraseña (`ADMIN_PASSWORD`).
- **Estadías activas en tiempo real**, con minutos transcurridos y monto acumulado. Se actualizan cada 15 segundos sin recargar la página.
- **Historial del día** (estadías pagadas y anuladas) y **total recaudado**.
- Cobro manual en caja, anulación de estadías y confirmación de transferencias.
- **Códigos QR** de ingreso y salida para descargar en PNG o SVG y una vista de **carteles imprimibles**. Apuntan a `BASE_URL`; si no está definida, se usa la dirección desde la que se abre el panel.

## 4. Arquitectura

```
                ┌──────────────┐   QR    ┌─────────────────────────────────────────┐
  Conductor ───▶│   Celular    │────────▶│  Servidor local                         │
                └──────────────┘  HTTP   │  Flask (create_app)                     │
                                         │   ├─ Blueprints: public · payments · admin
  Operador ────▶ Panel /admin ──────────▶│   ├─ Servicios: parking · pricing · qr  │
                                         │   └─ Adaptadores de pago                │
                                         └───────────────┬─────────────────────────┘
                                                         │ SQLAlchemy (DATABASE_URL)
                                     ┌───────────────────┴───────────────────┐
                                     │ SQL Server (contenedor Docker local)  │
                                     │ PostgreSQL · SQLite (pruebas)         │
                                     └───────────────────────────────────────┘
   Pasarelas: MercadoPago · Flow · Webpay ──webhooks──▶ /pagar/webhooks/<proveedor>
```

**Capas**
- **Presentación.** Plantillas Jinja2 con CSS propio adaptado primero a celulares (incluye modo oscuro y estilos de impresión) y JavaScript liviano para formatear el RUT y la patente.
- **Controladores.** Blueprints de Flask (`public`, `payments`, `admin`) que sólo coordinan las peticiones.
- **Dominio.** `services/parking.py` contiene todas las reglas del negocio: ingreso, cálculo del cobro, aprobación y rechazo de pagos, y cierre de estadías.
- **Integración.** `services/payments/` contiene los adaptadores de las pasarelas, registrados en un catálogo común.
- **Persistencia.** Flask-SQLAlchemy permite cambiar de motor de base de datos sólo modificando `DATABASE_URL`.

**Decisiones de diseño**
- Las fechas se guardan en **UTC** y se muestran en hora de Chile. Así se evitan errores por los cambios de horario de verano.
- Los montos se guardan como **enteros en CLP**.
- La tarifa vigente queda guardada en cada estadía. Así, un cambio de tarifa no altera los cobros históricos.
- Las URL públicas usan **tokens aleatorios** en vez de identificadores secuenciales.
- Todos los formularios tienen protección **CSRF**.

### Modelo de datos

| Entidad | Campos principales |
|---|---|
| **Stay** (estadía) | `plate`, `vehicle_type`, `owner_rut`, `checkin_at`, `checkout_at`, `minutes`, `rate_per_minute`, `amount`, `status` (`ACTIVE` → `PENDING_PAYMENT` → `PAID` / `CANCELLED`), `is_open`, `public_token` |
| **Payment** (pago) | `stay_id`, `provider`, `amount`, `status` (`PENDING` / `APPROVED` / `REJECTED`), `external_id`, `raw_response`, `confirmed_at` |

## 5. Estructura del proyecto

```
estacionamientos/
├─ app/
│  ├─ __init__.py          # create_app(): configuración, extensiones, blueprints
│  ├─ config.py            # configuración desde variables de entorno
│  ├─ models.py            # Stay, Payment
│  ├─ blueprints/          # public.py · payments.py · admin.py
│  ├─ services/            # parking.py · pricing.py · qr.py · payments/
│  ├─ utils/               # rut.py · plate.py · timeutil.py · money.py · urls.py
│  ├─ templates/           # vistas Jinja2 (públicas y panel)
│  └─ static/              # css/app.css · js/forms.js · js/admin.js
├─ tests/                  # pruebas automatizadas (pytest)
├─ Dockerfile · .dockerignore · requirements.txt · requirements-dev.txt
├─ .env.example · wsgi.py
```

## 6. Instalación y ejecución local

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env          # Linux/macOS: cp .env.example .env
flask --app wsgi run --debug
```

| URL | Descripción |
|---|---|
| http://127.0.0.1:5000/checkin | Registro de ingreso |
| http://127.0.0.1:5000/checkout | Salida y pago |
| http://127.0.0.1:5000/admin | Panel de operación (contraseña: `ADMIN_PASSWORD`) |

### Base de datos (SQL Server en Docker)

Sin `DATABASE_URL` la aplicación usa SQLite (`instance/estacionamientos.db`). Para usar SQL Server en macOS:

```bash
brew install colima docker
colima start --vm-type vz --vz-rosetta --cpu 2 --memory 4
docker run -d --name parkme-sqlserver --platform linux/amd64 --restart unless-stopped \
  -e ACCEPT_EULA=Y -e 'MSSQL_SA_PASSWORD=<clave>' -p 1433:1433 \
  -v parkme-mssql:/var/opt/mssql mcr.microsoft.com/mssql/server:2022-latest
```

Luego se crea la base `estacionamientos` (`CREATE DATABASE estacionamientos;`) y se define en `.env`:

```
DATABASE_URL=mssql+pymssql://sa:<clave>@localhost:1433/estacionamientos
```

Las tablas se crean solas al iniciar la aplicación. Después de reiniciar el equipo basta con `colima start`.

### Abrir desde el celular

```bash
flask --app wsgi run --debug --host 0.0.0.0 --port 5050
```

Desde un celular en la misma red Wi-Fi: `http://<IP-del-computador>:5050`. En macOS el puerto 5000 lo ocupa el Receptor AirPlay, por eso se usa otro.

### Pruebas

```bash
pytest -q
```

Las pruebas cubren:
- la validación del RUT y de las patentes,
- el cálculo de minutos y montos,
- el flujo completo: ingreso, rechazo de una patente duplicada, salida, pago simulado, cierre y nuevo ingreso,
- el pago rechazado y el pago por transferencia,
- el acceso al panel, la generación de QR y el uso de `BASE_URL`.

## 7. Configuración

Toda la configuración se lee de variables de entorno, definidas en el archivo `.env` (ver `.env.example`).

| Variable | Descripción |
|---|---|
| `SECRET_KEY` | Clave para firmar las sesiones |
| `ADMIN_PASSWORD` | Contraseña del panel |
| `RATE_PER_MINUTE` | Tarifa en CLP por minuto (por defecto `30`) |
| `PAYMENT_MODE` | `simulated` o `live` |
| `DATABASE_URL` | Conexión a la base de datos; vacía = SQLite local |
| `BASE_URL` | Opcional: dirección a la que apuntan los QR |

## 8. Trabajo futuro

- Despliegue en un servidor o servicio en la nube, con HTTPS y una base de datos administrada.
- Integración en producción con los SDK de MercadoPago, Flow y Transbank, incluida la validación de firmas en los webhooks.
- Migraciones de esquema con Alembic (Flask-Migrate).
- Límite de peticiones por usuario y auditoría de las acciones del operador.
- Reportes mensuales y exportación a Excel o PDF.
- Lectura automática de patentes por cámara (ANPR/OCR).

---

*Proyecto de Título para optar al título de Ingeniero(a) en Informática — Instituto Profesional IACC.*
