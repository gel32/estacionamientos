# CLAUDE.md

Sistema de estacionamiento digital (Chile) en Flask: check-in/checkout por placa patente vía QR, cobro por minuto en CLP, pasarelas de pago desacopladas y panel de operación. Se despliega en Google Cloud Run desde GitHub.

## Comandos

```bash
python -m venv .venv
.venv/Scripts/activate            # Windows (Linux/mac: source .venv/bin/activate)
pip install -r requirements-dev.txt
cp .env.example .env              # ajustar ADMIN_PASSWORD, SECRET_KEY

flask --app wsgi run --debug      # http://127.0.0.1:5000  (admin: /admin)
pytest -q                         # tests
flask --app wsgi init-db          # crea tablas (también ocurre al iniciar si AUTO_CREATE_DB=1)

docker build -t estacionamientos .
docker run --rm -p 8080:8080 --env-file .env estacionamientos
```

## Arquitectura

- `app/__init__.py` — `create_app()` (factory usada por gunicorn: `app:create_app()`). Carga `.env`, aplica `ProxyFix` (Cloud Run), registra blueprints, filtros Jinja (`clp`, `local_dt`, `local_time`, `rut`, `mask_rut`) y `db.create_all()`.
- `app/config.py` — toda la configuración sale de variables de entorno (`load_config()`).
- `app/models.py` — `Stay` (estadía) y `Payment`. Estados de `Stay`: `ACTIVE → PENDING_PAYMENT → PAID | CANCELLED`; `is_open` es `True` hasta PAID/CANCELLED.
- `app/services/parking.py` — **toda la lógica de negocio** (check-in, cotización, aprobación/rechazo de pagos, cierre manual, listados). Los blueprints sólo orquestan.
- `app/services/pricing.py` — `billable_minutes` (ceil, mínimo 1) y `compute_amount`.
- `app/services/payments/` — adaptadores de pago: `base.PaymentProvider` + registro en `__init__.py`. MercadoPago/Flow/Webpay tienen TODOs con la integración real; Transferencia muestra datos bancarios.
- `app/blueprints/` — `public` (`/`, `/checkin`, `/comprobante/<token>`, `/checkout`, `/checkout/<token>`, `/healthz`), `payments` (`/pagar/<provider>/<token>`, `/pagar/simular/<token>`, `/pagar/resultado/<token>`, `/pagar/retorno/<provider>`, `/pagar/webhooks/<provider>`), `admin` (`/admin`, login, API JSON de activas, QR PNG/SVG, impresión, cierre manual, confirmación de transferencias).
- `app/utils/` — `rut.py` (módulo 11, acepta K), `plate.py` (formatos chilenos auto/moto), `timeutil.py`, `money.py`, `urls.public_url()` (usa `BASE_URL` o el host de la petición).
- Front: plantillas Jinja + `static/css/app.css` (CSS propio mobile-first, sin build) + `static/js/forms.js` (formato RUT/patente) y `static/js/admin.js` (polling cada 15 s).

## Convenciones / invariantes

- **Fechas en BD siempre UTC naive** (`timeutil.now_utc()`); convertir a `America/Santiago` sólo al mostrar (`to_local`/`fmt_local`/filtros Jinja). No usar `datetime.now()` directo.
- **Montos en CLP como enteros.** La tarifa se copia a `Stay.rate_per_minute` en el check-in (cambiar `RATE_PER_MINUTE` no altera estadías ya abiertas).
- **Una estadía abierta por patente**: chequeo en `parking.check_in` + índice único parcial `uq_stays_open_plate` (`WHERE is_open`). No eliminar el índice.
- Patente se guarda normalizada (`BBCD12`), RUT limpio (`12345678K`).
- Las URLs públicas usan `public_token`, nunca el `id`.
- `approve_payment`/`reject_payment` son idempotentes: los webhooks pueden repetirse.
- La cotización de checkout vale 15 min (`QUOTE_TTL`); después se recalcula.
- Todos los POST de formularios llevan CSRF (`Flask-WTF`); sólo retorno/webhooks de pasarelas están exentos.

## Agregar/activar una pasarela

1. Crear clase en `app/services/payments/<nombre>.py` heredando `PaymentProvider` (`name`, `label`, `is_configured`, `create_payment`, opcional `handle_return`/`handle_webhook` → `PaymentResult`).
2. Registrar en `app/services/payments/__init__.py`.
3. Agregar credenciales en `config.py` y `.env.example`; agregar SDK a `requirements.txt`.
4. Con `PAYMENT_MODE=live` se usan las integraciones reales; con `simulated` todas pasan por `/pagar/simular/<token>`.

## Despliegue en Cloud Run (desde GitHub)

1. Cloud Run → *Create service* → *Continuously deploy from a repository* → conectar el repo de GitHub, rama `main`, build type **Dockerfile**.
2. Variables: `SECRET_KEY`, `ADMIN_PASSWORD` (mejor desde Secret Manager), `RATE_PER_MINUTE`, `PAYMENT_MODE`, `DATABASE_URL`, opcional `BASE_URL`.
3. **Base de datos**: SQLite dentro del contenedor es efímero (se pierde al reiniciar/escalar). Usar Cloud SQL:
   - PostgreSQL: agregar la conexión Cloud SQL al servicio y `DATABASE_URL=postgresql+psycopg://USER:PASS@/DB?host=/cloudsql/PROYECTO:REGION:INSTANCIA`
   - SQL Server: `DATABASE_URL=mssql+pymssql://USER:PASS@HOST:1433/DB`
4. Si no se define `BASE_URL`, los QR apuntan al host `*.run.app` detectado; con dominio propio definir `BASE_URL=https://midominio.cl` y volver a imprimir los QR.

## Pendiente / mejoras sugeridas

- Migraciones con Flask-Migrate/Alembic en vez de `create_all` cuando el esquema evolucione.
- Integración real de MercadoPago, Flow y Webpay (ver TODOs en cada adaptador) y validación de firmas en webhooks.
- Rate limiting en `/checkin` y `/checkout` (p. ej. Flask-Limiter con backend Redis/Memorystore).
