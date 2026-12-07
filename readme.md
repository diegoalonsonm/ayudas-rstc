<p align="right"><a href="#english">English</a> · <a href="#español">Español</a></p>

# Ayudas RSTC

<a id="english"></a>

## English

A web system for the **Pastoral Social of the Diocese of Cartago (Costa Rica)** to register and follow up on social-assistance requests. Each person is registered only once across the whole diocese, and the system detects when someone already has an active process for the same need in another parish.

It digitizes the parish's paper intake form (applicant, household, housing, requested aid) and adds user accounts with roles and territorial scope, informed-consent documents, aid plans and deliveries, and an audit trail.

**Live demo:** https://ayudas-rstc.vercel.app

> <!-- TODO(Diego): add 2-3 screenshots of the deployed app (e.g. login, request wizard, case file). Save them under docs/img/ and link them here. Don't use the photo of the paper form in misc/. -->

### Architecture

```mermaid
flowchart LR
    B["Browser"] -- HTTPS --> E["Edge<br/>Caddy (dev) / Vercel (prod)"]
    E --> F["Next.js 15 · BFF<br/>server components, server actions,<br/>/api/proxy, httpOnly session cookies"]
    F -- "server-to-server<br/>URL_API_BACKEND" --> N["NestJS 10 REST API<br/>clean architecture"]
    N -- "Supabase Auth JWT,<br/>forwarded to Postgres" --> S["Supabase<br/>Postgres schema ayudas_rstc,<br/>Auth, private Storage bucket"]
```

The backend has no CORS enabled, so the browser never calls NestJS directly. Every request goes through Next.js, and the Supabase access and refresh tokens live in `httpOnly`, `SameSite=Lax` cookies that client-side JavaScript can't read.

### Stack

| Layer | Technology |
| --- | --- |
| Frontend / BFF | Next.js 15 (App Router, standalone output), React 19, TypeScript, Tailwind CSS 4, Radix UI, TanStack Query, React Hook Form, Zod |
| Backend | NestJS 10, TypeScript, `class-validator`, `jose` (JWT verification), bundled with esbuild for Vercel |
| Data | Supabase: PostgreSQL (dedicated `ayudas_rstc` schema), Supabase Auth, Storage |
| Dev infrastructure | Docker Compose (multi-stage images, non-root users, health checks), Caddy 2 (TLS, gzip/zstd), self-hosted Linux server |
| CI/CD | GitHub Actions, Supabase CLI, Tailscale (ephemeral CI nodes), rsync over SSH |
| Production | Vercel (frontend and backend as Vercel Services) + Supabase Cloud |

### Engineering highlights

**Clean architecture in the backend.** `domain` (entities, rules, repository contracts; no Nest or Supabase), `application` (use cases and ports), `infrastructure` (Supabase repositories, JWT, encryption, storage) and `presentation` (controllers, guards, HTTP filters). The API is versioned under `/api/v1`.

**Database-first data model.** The domain lives in its own Postgres schema, `ayudas_rstc`, and is defined in [MODELO_DATOS.md](MODELO_DATOS.md).
- **12 versioned SQL migrations** on `main` cover extensions and types, common functions, tables, keys and indexes, triggers and rules, RLS and privileges, initial catalogs, the consent-document bucket, hierarchical organization codes, and later RLS fixes.
- Every operational record uses **soft delete** (`eliminado_en` + `motivo_eliminacion`). `DELETE` is not granted to `anon` or `authenticated`.
- A database rule (transactional lock + function) stops two active processes from covering the same aid type for the same person.
- `eventos_auditoria` and `historial_estados_solicitud` are **append-only**.

**Sensitive-data protection.**
- The national ID number is encrypted with **AES-256-GCM** (random IV per value, authenticated tag). The key comes from `DATOS_SENSIBLES_CLAVE` (32 bytes).
- Duplicate detection uses a separate **SHA-256 hash** of the normalized document, with a partial unique index on active records.
- Signed consent documents go to a **private** Storage bucket (PDF/JPEG/PNG, 10 MB limit). The database stores the object key, never a public URL, and access uses short-lived signed URLs (60 s).

**Layered authorization with 5 roles**: `PERSONAL_PASTORAL`, `COORDINADOR_PARROQUIAL`, `COORDINADOR_VICARIAL`, `COORDINADOR_DIOCESANO`, `ADMINISTRADOR`. Each user gets a role plus a territorial scope (diocese, vicariate or parish) through time-bound assignments.
1. **Navigation**: the sidebar only shows what the role can access.
2. **UI**: `<Puede>` hides what the role shouldn't see, and `<AccionProtegida>` disables a button and explains why in a tooltip.
3. **Server Actions**: each action checks the permission again before calling the backend.
4. **API**: the backend verifies the Supabase JWT, loads the user and current assignment, and applies territorial scope. Role guards protect catalog and organization writes and the audit log.
5. **Database**: queries run with the user's JWT so that **row-level security** enforces the same territorial rules.

**Request lifecycle.** Requests move through a state machine (`BORRADOR → PRESENTADA → EN_REVISION → APROBADA / RECHAZADA → ACTIVA → FINALIZADA`, with `CANCELADA`), and every change is recorded in an immutable history. The intake wizard has five steps: applicant, interview, address, household, and housing and aid.

**Audit trail.** `eventos_auditoria` records the actor, effective role, scope, action, before/after values, result, IP, user agent and a correlation ID. Sensitive fields in the JSON payloads are redacted. Only the diocesan coordinator and the administrator can read the log.

### Environments and CI/CD

| | Development | Production |
| --- | --- | --- |
| App | Docker Compose on a self-hosted Linux server: `backend`, `frontend`, `caddy` | Vercel (two services, frontend and backend) |
| Database | Self-hosted Supabase on the same server (private network / Tailscale) | Supabase Cloud |
| Entry point | Caddy on 80/443 with automatic TLS; only Caddy is exposed | Vercel edge; the backend is reached through an internal service binding |

**Database migrations** ([`.github/workflows/supabase-migrations.yml`](.github/workflows/supabase-migrations.yml)):
- Every PR that touches `supabase/` starts a local Postgres and applies all migrations to validate the SQL.
- When a PR into `dev` is merged, the job joins the private network as an **ephemeral Tailscale node** (OAuth client, `tag:ci`). It then runs `supabase db push --dry-run` followed by `db push` against the development Postgres. The node is removed when the job ends.
- A push to `main` links the cloud project and applies pending migrations to production.
- Applied migrations are never edited. Every change is a new timestamped file.

**App deployment to development** ([`.github/workflows/deploy-dev.yml`](.github/workflows/deploy-dev.yml)): on push to `dev` (frontend, backend or deploy changes), the runner joins Tailscale, copies the code with `rsync` over SSH (excluding `.env`) and runs `docker compose up -d --build` on the server. The server's `.env` never leaves the host and is never stored in GitHub.

**Production on Vercel** ([`vercel.json`](vercel.json)): the frontend and backend are deployed as separate Vercel Services. The frontend receives the backend's URL through a service binding (`URL_SERVICIO_BACKEND`). To make the NestJS function independent of runtime `node_modules`, the build bundles the server into a single CommonJS file with esbuild.

### Repository layout

```
backend/     NestJS API (clean architecture), unit tests, endpoint docs and test results
frontend/    Next.js app and BFF, authorization matrix, server actions
supabase/    Versioned SQL migrations, local seed, Supabase config
deploy/      Docker Compose + Caddyfile for the self-hosted dev environment
.github/     Migration and dev-deploy workflows
MODELO_DATOS.md  Data model, business rules, roles and scope, audit
misc/        Photo of the original paper intake form
```

### Getting started (local)

Requirements: Node.js 20+, Docker, [Supabase CLI](https://supabase.com/docs/guides/local-development).

```bash
# 1. Local database
supabase start            # from the repo root; note the keys printed by `supabase status`

# 2. Backend
cd backend
cp .env.example .env      # SUPABASE_URL, ANON/SERVICE_ROLE keys, JWT secret, DATOS_SENSIBLES_CLAVE
npm install
npm run start:dev         # http://localhost:3000/api/v1  (health: GET /salud)

# 3. First administrator
ADMIN_CORREO=admin@local.test ADMIN_CONTRASENA=Cambiar1234 ADMIN_NOMBRE="Administrador" \
  npm run bootstrap:administrador

# 4. Frontend
cd ../frontend
cp .env.example .env      # URL_API_BACKEND=http://localhost:3000/api/v1
npm install
npm run dev               # http://localhost:3100
```

### Testing and verification

- **Backend unit tests** (Jest): `cd backend && npm test`. They cover use cases, guards, territorial scope, encryption, user-creation rules and the request state machine.
- **Frontend checks**: `cd frontend && npm run typecheck && npm run lint && npm run build`.
- **Documented API flows**: [`backend/docs/endpoint-test`](backend/docs/endpoint-test) describes each flow. The run recorded in [`results/_summary.md`](backend/docs/endpoint-test/results/_summary.md) on 2026-09-10 shows **75 succeeded, 0 failed**.

### Documentation

- [Data model and business rules](MODELO_DATOS.md)
- [Backend README](backend/README.md): setup, authentication, architecture
- [Frontend README](frontend/README.md): BFF design and permission layers
- [Database and migration pipeline](supabase/README.md)
- [Self-hosted development environment](deploy/README.md)
- [API endpoints](backend/docs/endpoints) · [Domain models](backend/docs/models)

### Known limitations

Tracked in [`frontend/docs/pendientes-backend.md`](frontend/docs/pendientes-backend.md):
- Some sensitive operations check the role only in the frontend (UI and Server Actions). The backend validates territorial scope but not the role for those operations.
- The encrypted ID number and phone are write-only through the API. The UI shows "Documento registrado" and finds people by document through the hash-based search.
- List endpoints don't paginate on the server yet.

### License

<!-- TODO(Diego): add a LICENSE file or state the terms. As a system built for a diocese, decide with them whether the code can be open source. -->

---

<a id="español"></a>

## Español

Sistema web para la **Pastoral Social de la Diócesis de Cartago (Costa Rica)** que registra y da seguimiento a solicitudes de ayuda social. Cada persona se registra una sola vez en toda la diócesis, y el sistema detecta si ya tiene un proceso vigente por la misma necesidad en otra parroquia.

Digitaliza la ficha de registro en papel de la parroquia (solicitante, grupo familiar, vivienda, ayuda solicitada). Además agrega usuarios con roles y alcance territorial, documentos de consentimiento informado, planes y entregas de ayuda, y una bitácora de auditoría.

**Demo en vivo:** https://ayudas-rstc.vercel.app

> <!-- TODO(Diego): agrega 2 o 3 capturas de la app desplegada (por ejemplo ingreso, asistente de solicitud, expediente). Guárdalas en docs/img/ y enlázalas aquí. No uses la foto del formulario en papel de misc/. -->

### Arquitectura

```mermaid
flowchart LR
    B["Navegador"] -- HTTPS --> E["Borde<br/>Caddy (dev) / Vercel (prod)"]
    E --> F["Next.js 15 · BFF<br/>server components, server actions,<br/>/api/proxy, cookies de sesión httpOnly"]
    F -- "servidor a servidor<br/>URL_API_BACKEND" --> N["API REST NestJS 10<br/>arquitectura limpia"]
    N -- "JWT de Supabase Auth,<br/>reenviado a Postgres" --> S["Supabase<br/>schema Postgres ayudas_rstc,<br/>Auth, bucket privado de Storage"]
```

El backend no tiene CORS habilitado, así que el navegador nunca llama a NestJS directamente. Todo pasa por Next.js, y los tokens de acceso y renovación de Supabase viven en cookies `httpOnly` con `SameSite=Lax`, fuera del alcance del JavaScript del cliente.

### Stack

| Capa | Tecnología |
| --- | --- |
| Frontend / BFF | Next.js 15 (App Router, salida standalone), React 19, TypeScript, Tailwind CSS 4, Radix UI, TanStack Query, React Hook Form, Zod |
| Backend | NestJS 10, TypeScript, `class-validator`, `jose` (verificación de JWT), empaquetado con esbuild para Vercel |
| Datos | Supabase: PostgreSQL (schema dedicado `ayudas_rstc`), Supabase Auth, Storage |
| Infraestructura de desarrollo | Docker Compose (imágenes multi-stage, usuarios sin privilegios, health checks), Caddy 2 (TLS, gzip/zstd), servidor Linux propio |
| CI/CD | GitHub Actions, Supabase CLI, Tailscale (nodos efímeros de CI), rsync sobre SSH |
| Producción | Vercel (frontend y backend como Vercel Services) + Supabase Cloud |

### Decisiones técnicas destacadas

**Arquitectura limpia en el backend.** `domain` (entidades, reglas, contratos de repositorio; sin Nest ni Supabase), `application` (casos de uso y puertos), `infrastructure` (repositorios Supabase, JWT, cifrado, almacenamiento) y `presentation` (controllers, guards, filtros HTTP). La API está versionada bajo `/api/v1`.

**Modelo de datos primero en la base.** El dominio vive en su propio schema de Postgres, `ayudas_rstc`, y está definido en [MODELO_DATOS.md](MODELO_DATOS.md).
- **12 migraciones SQL versionadas** en `main`: extensiones y tipos, funciones comunes, tablas, llaves e índices, triggers y reglas, RLS y privilegios, catálogos iniciales, bucket de consentimientos, códigos jerárquicos de organización y ajustes posteriores de RLS.
- Todo registro operativo usa **borrado lógico** (`eliminado_en` + `motivo_eliminacion`). Ni `anon` ni `authenticated` tienen permiso de `DELETE`.
- Una regla en la base (bloqueo transaccional + función) impide que dos procesos vigentes cubran el mismo tipo de ayuda para la misma persona.
- `eventos_auditoria` e `historial_estados_solicitud` son **de solo inserción**.

**Protección de datos sensibles.**
- La cédula se cifra con **AES-256-GCM** (IV aleatorio por valor, tag de autenticación). La clave viene de `DATOS_SENSIBLES_CLAVE` (32 bytes).
- La detección de duplicados usa un **hash SHA-256** aparte del documento normalizado, con un índice único parcial sobre los registros activos.
- Los consentimientos firmados van a un bucket de Storage **privado** (PDF/JPEG/PNG, límite de 10 MB). La base guarda la clave del objeto, nunca una URL pública, y el acceso usa URLs firmadas de corta duración (60 s).

**Autorización por capas con 5 roles**: `PERSONAL_PASTORAL`, `COORDINADOR_PARROQUIAL`, `COORDINADOR_VICARIAL`, `COORDINADOR_DIOCESANO`, `ADMINISTRADOR`. Cada usuario recibe un rol y un alcance territorial (diócesis, vicaría o parroquia) mediante asignaciones con vigencia.
1. **Navegación**: la barra lateral solo muestra lo que el rol puede usar.
2. **Interfaz**: `<Puede>` oculta lo que el rol no debe ver, y `<AccionProtegida>` deshabilita el botón y explica el motivo en un tooltip.
3. **Server Actions**: cada acción vuelve a validar el permiso antes de llamar al backend.
4. **API**: el backend verifica el JWT de Supabase, carga el usuario y su asignación vigente, y aplica el alcance territorial. Hay guards de rol en las escrituras de catálogos y organización y en la auditoría.
5. **Base de datos**: las consultas usan el JWT del usuario para que la **seguridad por fila (RLS)** aplique las mismas reglas territoriales.

**Ciclo de vida de la solicitud.** Las solicitudes avanzan por una máquina de estados (`BORRADOR → PRESENTADA → EN_REVISION → APROBADA / RECHAZADA → ACTIVA → FINALIZADA`, con `CANCELADA`), y cada cambio queda en un historial inmutable. El asistente de registro tiene cinco pasos: solicitante, entrevista, dirección, grupo familiar, y vivienda y ayuda.

**Auditoría.** `eventos_auditoria` registra actor, rol efectivo, alcance, acción, valores anteriores y nuevos, resultado, IP, agente de usuario e identificador de correlación. Los campos sensibles de los JSON van redactados. Solo el coordinador diocesano y el administrador pueden leer la bitácora.

### Ambientes y CI/CD

| | Desarrollo | Producción |
| --- | --- | --- |
| Aplicación | Docker Compose en un servidor Linux propio: `backend`, `frontend`, `caddy` | Vercel (dos servicios, frontend y backend) |
| Base de datos | Supabase self-hosted en el mismo servidor (red privada / Tailscale) | Supabase Cloud |
| Entrada | Caddy en 80/443 con TLS automático; solo Caddy queda expuesto | Borde de Vercel; el backend se alcanza por un binding interno de servicio |

**Migraciones de base de datos** ([`.github/workflows/supabase-migrations.yml`](.github/workflows/supabase-migrations.yml)):
- Cada PR que toca `supabase/` levanta un Postgres local y aplica todas las migraciones para validar el SQL.
- Cuando se mergea un PR a `dev`, el job entra a la red privada como **nodo efímero de Tailscale** (OAuth client, `tag:ci`). Luego corre `supabase db push --dry-run` y después `db push` contra el Postgres de desarrollo. Al terminar, el nodo se elimina.
- Un push a `main` enlaza el proyecto cloud y aplica las migraciones pendientes en producción.
- Una migración ya aplicada nunca se edita. Cada cambio va en un archivo nuevo con timestamp.

**Despliegue de la app a desarrollo** ([`.github/workflows/deploy-dev.yml`](.github/workflows/deploy-dev.yml)): con un push a `dev` (cambios en frontend, backend o deploy), el runner se une a Tailscale, copia el código con `rsync` sobre SSH (sin `.env`) y ejecuta `docker compose up -d --build` en el servidor. El `.env` del servidor nunca sale del host ni se guarda en GitHub.

**Producción en Vercel** ([`vercel.json`](vercel.json)): el frontend y el backend se despliegan como Vercel Services separados. El frontend recibe la URL del backend por un binding de servicio (`URL_SERVICIO_BACKEND`). Para que la función de NestJS no dependa de `node_modules` en runtime, el build empaqueta el servidor en un solo archivo CommonJS con esbuild.

### Estructura del repositorio

```
backend/     API NestJS (arquitectura limpia), tests unitarios, documentación y resultados de endpoints
frontend/    App Next.js y BFF, matriz de autorización, server actions
supabase/    Migraciones SQL versionadas, seed local, configuración de Supabase
deploy/      Docker Compose + Caddyfile para el ambiente de desarrollo propio
.github/     Workflows de migraciones y de despliegue a desarrollo
MODELO_DATOS.md  Modelo de datos, reglas de negocio, roles y alcance, auditoría
misc/        Foto de la ficha de registro en papel original
```

### Puesta en marcha (local)

Requisitos: Node.js 20+, Docker, [CLI de Supabase](https://supabase.com/docs/guides/local-development).

```bash
# 1. Base de datos local
supabase start            # desde la raíz del repo; anota las claves que imprime `supabase status`

# 2. Backend
cd backend
cp .env.example .env      # SUPABASE_URL, claves ANON/SERVICE_ROLE, secreto JWT, DATOS_SENSIBLES_CLAVE
npm install
npm run start:dev         # http://localhost:3000/api/v1  (salud: GET /salud)

# 3. Primer administrador
ADMIN_CORREO=admin@local.test ADMIN_CONTRASENA=Cambiar1234 ADMIN_NOMBRE="Administrador" \
  npm run bootstrap:administrador

# 4. Frontend
cd ../frontend
cp .env.example .env      # URL_API_BACKEND=http://localhost:3000/api/v1
npm install
npm run dev               # http://localhost:3100
```

### Pruebas y verificación

- **Tests unitarios del backend** (Jest): `cd backend && npm test`. Cubren casos de uso, guards, alcance territorial, cifrado, reglas de creación de usuarios y la máquina de estados de solicitudes.
- **Verificación del frontend**: `cd frontend && npm run typecheck && npm run lint && npm run build`.
- **Flujos de API documentados**: [`backend/docs/endpoint-test`](backend/docs/endpoint-test) describe cada flujo. La corrida registrada en [`results/_summary.md`](backend/docs/endpoint-test/results/_summary.md) el 2026-09-10 muestra **75 exitosos, 0 fallidos**.

### Documentación

- [Modelo de datos y reglas de negocio](MODELO_DATOS.md)
- [README del backend](backend/README.md): arranque, autenticación, arquitectura
- [README del frontend](frontend/README.md): diseño del BFF y capas de permisos
- [Base de datos y pipeline de migraciones](supabase/README.md)
- [Ambiente de desarrollo en el servidor](deploy/README.md)
- [Endpoints de la API](backend/docs/endpoints) · [Modelos de dominio](backend/docs/models)

### Limitaciones conocidas

Registradas en [`frontend/docs/pendientes-backend.md`](frontend/docs/pendientes-backend.md):
- Algunas operaciones sensibles validan el rol solo en el frontend (interfaz y Server Actions). En esas operaciones el backend valida el alcance territorial, pero no el rol.
- La cédula y el teléfono cifrados son de solo escritura desde la API. La interfaz muestra "Documento registrado" y busca personas por documento con la búsqueda basada en hash.
- Los listados todavía no paginan en el servidor.

### Licencia

<!-- TODO(Diego): agrega un archivo LICENSE o indica los términos. Como es un sistema hecho para una diócesis, define con ellos si el código puede ser open source. -->
