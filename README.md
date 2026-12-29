# J&G Mesa de Ayuda TI · Backend · Práctica U2-P2

Proyecto base de la práctica U2-P2.

## Requisitos

- Docker y Docker Compose

## Instalación

Descomprimir `inicio-U2P2.zip` y abrir una terminal en la carpeta que contiene `docker-compose.yml`:

```bash
cp .env.example .env
```

Completar en `.env`: `POSTGRES_PASSWORD`, `SUPERVISOR_EMAIL`, `SUPERVISOR_PASSWORD`, `DEMO_USERS_PASSWORD`.

Las contraseñas de las cuentas deben tener al menos 10 caracteres y no ser comunes ni solo números.

```bash
docker compose up --build -d
```

Si el puerto 5432 u 8000 está ocupado, cambiar `POSTGRES_PORT` o `API_PORT` en `.env`.

## GitHub Codespaces

Si la computadora no puede ejecutar Docker Desktop:

1. Descomprimir `inicio-U2P2.zip`.
2. Crear en GitHub un repositorio propio, privado y vacío.
3. Subir el contenido descomprimido, no el archivo ZIP. En una terminal, dentro de la carpeta que contiene `docker-compose.yml`:

```bash
git init -b main
git add .
git commit -m "Proyecto base U2-P2"
git remote add origin <url-del-repositorio-propio>
git push -u origin main
```

4. En ese repositorio, **Code → Codespaces → Create codespace on main**, y seguir allí los pasos de instalación desde `cp .env.example .env`.

## Entorno virtual

Requiere Python 3.13. PostgreSQL sigue en Docker; Django se ejecuta en la computadora. Completar también `DJANGO_SECRET_KEY` en `.env` con un texto aleatorio de al menos 50 caracteres.

En Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Get-Content .env | Where-Object { $_ -match '^[A-Z_]+=' } | ForEach-Object { $k, $v = $_ -split '=', 2; Set-Item "env:$k" $v }
docker compose up -d db
```

En Linux o macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
set -a; source .env; set +a
docker compose up -d db
```

Después, ejecutar los comandos de [Migraciones con entorno virtual](#con-entorno-virtual) e iniciar el servidor:

```bash
python manage.py runserver
```

El contenedor `api` usa el mismo puerto 8000: si está encendido, detenerlo con `docker compose stop api`.

## Verificación

```bash
curl http://localhost:8000/api/health/
```

## Iniciar sesión

```bash
curl -X POST http://localhost:8000/api/auth/login/ -H "Content-Type: application/json" -d "{\"email\":\"<SUPERVISOR_EMAIL>\",\"password\":\"<SUPERVISOR_PASSWORD>\"}"
```

## Datos de la práctica

Con el servidor encendido, ejecutar:

```bash
docker compose exec api python manage.py seed_ticket_data
```

Con entorno virtual: `python manage.py seed_ticket_data`.

Crea estas cuentas, con la contraseña de `DEMO_USERS_PASSWORD`:

| Correo | Rol |
|---|---|
| usuario1@soporteti.test | Usuario |
| usuario2@soporteti.test | Usuario |
| tecnico1@soporteti.test | Técnico |
| tecnico2@soporteti.test | Técnico |

Si los modelos de tickets todavía no existen, carga solo las cuentas y lo avisa. Después de crearlos, reconstruir el contenedor y repetir el comando para cargar 8 tickets con comentarios.

Al repetirlo, las cuatro cuentas y los tickets vuelven a su estado inicial. **Se borran todos los demás tickets y comentarios.**

Para cargar los tickets, la app debe llamarse `tickets` y tener estos modelos y campos:

| Modelo | Campos |
|---|---|
| Ticket | title, description, category, status, requester, assigned_to, resolved_at, closed_at |
| Comment | ticket, author, body |

Códigos de `status`: `open`, `in_progress`, `resolved`, `closed`. Cualquier otro campo obligatorio necesita un valor por defecto.

## Colección de peticiones

La carpeta `postman` tiene dos archivos: la colección y el entorno con sus variables.

1. En Postman, **Import** y elegir los dos archivos.
2. Seleccionar el entorno «SoporteTI local».
3. Completar en el entorno, con los valores de `.env`:

| Variable | Valor de `.env` |
|---|---|
| supervisor_email | SUPERVISOR_EMAIL |
| supervisor_password | SUPERVISOR_PASSWORD |
| demo_password | DEMO_USERS_PASSWORD |

4. Si se cambió `API_PORT`, cambiar también el puerto en `base_url`.
5. Cargar los [datos de la práctica](#datos-de-la-práctica) y enviar las peticiones de inicio de sesión. Cada una guarda su token en el entorno.

El token vence a los 15 minutos: volver a iniciar sesión. El servidor admite 5 inicios de sesión por minuto.

Antes de entregar la colección, comprobar que no tenga contraseñas ni tokens. No entregar el entorno con los valores completos.

### Con Thunder Client

Importar los mismos archivos desde el menú de **Collections** y activar el entorno en **Env** con **Set Active**. El plan gratis no ejecuta scripts, así que hay que copiar a mano estos valores de cada respuesta a su variable del entorno:

| Petición | Valor | Variable |
|---|---|---|
| Iniciar sesión | access | token_ y el nombre de la cuenta, por ejemplo `token_usuario1` |
| Iniciar sesión: supervisor | refresh | refresh_supervisor |
| Renovar token | access y refresh | token_supervisor y refresh_supervisor |
| Crear categoría | id | category_id |
| Crear usuario | id | user_id |

## Rutas

| Método | Ruta |
|---|---|
| POST | /api/auth/login/ |
| POST | /api/auth/refresh/ |
| POST | /api/auth/logout/ |
| GET | /api/auth/me/ |
| POST | /api/auth/change-password/ |
| GET | /api/menu/ |
| GET, POST | /api/categories/ |
| GET, PUT, PATCH, DELETE | /api/categories/{id}/ |
| GET, POST | /api/users/ |
| GET, PUT, PATCH, DELETE | /api/users/{id}/ |
| GET | /api/brand/ |
| GET | /api/health/ |
| GET | /static/brand/ |

## Roles

Los roles son grupos de Django. La API los identifica con el código del campo `role`.

| Código en la API | Grupo de Django |
|---|---|
| user | Usuario |
| technician | Técnico |
| supervisor | Supervisor |

Si una cuenta está en varios grupos, se aplica el rol de mayor jerarquía. Sin ninguno de estos grupos, no tiene acceso a los módulos.

## Migraciones

Las migraciones no se guardan en Git: se generan en cada instalación.

### Con Docker

Al arrancar, el contenedor ejecuta `makemigrations` y `migrate` para todas las apps. Los archivos generados se conservan en el volumen `app_migrations`.

### Al agregar una app

1. Crear la app dentro de `apps/` con su archivo `migrations/__init__.py`. Sin ese archivo, Django no genera sus tablas.
2. En su `apps.py`, definir `name = "apps.<nombre>"`.
3. Agregar `"apps.<nombre>"` a `INSTALLED_APPS` en `config/settings.py`.
4. Reconstruir:

```bash
docker compose up --build -d
```

`entrypoint.sh` y `docker-compose.yml` no se modifican. Al agregar a una tabla con datos un campo obligatorio, definir `default` o `null=True`; de lo contrario, el contenedor no arranca.

### Con entorno virtual

`entrypoint.sh` no se ejecuta. Con las variables de `.env` definidas en la terminal y PostgreSQL disponible, ejecutar tras instalar el proyecto y después de cada cambio en los modelos:

```bash
python manage.py makemigrations
python manage.py migrate
```

La primera vez, ejecutar también:

```bash
python manage.py createcachetable
python manage.py seed_initial_data
```

## Pruebas

```bash
docker compose exec api python manage.py test
```

## Registros

```bash
docker compose logs -f api
```

## Detener

```bash
docker compose down
```

## Reiniciar desde cero

```bash
docker compose down -v
docker compose up --build -d
```
