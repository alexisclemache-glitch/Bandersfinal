# 🏛️ Auditoría de Arquitectura de Software, Seguridad y Testing con Copilot Agent

**Proyecto:** Plataforma Web Integral — Consorcio Jurídico Contable Banders  
**Stack Tecnológico:** Python / Django (Patrón MVC / MTV) · Bootstrap 5 · JavaScript · PostgreSQL · Nginx / Gunicorn  
**Rol:** Arquitecto de Software Senior & Auditor DevSecOps  

---

## 1. Arquitectura Modelo - Vista - Controlador (MVC / MTV en Django)

En Python/Django, el patrón **MVC** se implementa bajo la arquitectura **MTV (Modelo - Template - Vista)**, desacoplando cada responsabilidad en módulos independientes (`usuarios`, `clientes`, `expedientes`, `audiencias`, `pagos`, `dashboard`, `asistente_ia`):

* **Modelo (`models.py`):** Representa la capa de datos, integridad referencial, validaciones y reglas de negocio. *Buena práctica:* Usar el ORM parametrizado de Django para evitar inyección SQL y definir políticas `on_delete=models.PROTECT` en registros financieros y expedientes legales.
* **Vista / Controlador (`views.py` y `urls.py`):** Cumple la función del **Controlador** MVC. Recibe peticiones HTTP, valida autenticación, MFA y roles, ejecuta la lógica y devuelve HTML o JSON. *Buena práctica:* Mantener vistas limpias (*Thin Views*) y delegar lógica compleja a servicios o métodos de modelo.
* **Template / Vista (`templates/*.html`):** Capa de presentación visual desacoplada de la lógica de negocio, estructurada mediante herencia (`base.html`).

---

## 2. Revisión de Frontend: HTML Responsivo, CSS y JavaScript Funcional

### 2.1. HTML Semántico y Responsive (Bootstrap 5)
* **Meta Viewport:** Todo archivo base debe incluir `<meta name="viewport" content="width=device-width, initial-scale=1">` para garantizar adaptación fluida en móvil, tablet y escritorio.
* **Sistema de Rejillas (Grid) y Tablas:** Uso consistente de `container-fluid`, `row` y columnas adaptables (`col-12 col-md-6 col-lg-4`). En listados de expedientes, clientes y pagos, envolver las tablas en `<div class="table-responsive">` para evitar desbordamientos en pantallas pequeñas.
* **Seguridad en Formularios:** Todo formulario con `method="post"` debe incluir `{% csrf_token %}` inmediatamente después de abrir la etiqueta `<form>`.

### 2.2. CSS Funcional y Optimizado
* **Separación de Estilos:** Evitar estilos en línea (`style="..."`) y centralizar personalizaciones en `proyectoBanders/static/css/` apoyándose en las variables nativas de Bootstrap 5.
* **Despliegue de Estáticos:** Ejecutar `python manage.py collectstatic --noinput` hacia `STATIC_ROOT` (`staticfiles_production`) gestionado por `WhiteNoise` para evitar recursos rotos (`404`) en producción.

### 2.3. JavaScript Funcional y Peticiones Asíncronas (`fetch`)
* **Inicialización Segura:** Ejecutar manipulaciones del DOM dentro de `document.addEventListener('DOMContentLoaded', ...)` para prevenir errores sobre nodos inexistentes.
* **Integración CSRF en AJAX/Fetch:** Toda llamada `POST`, `PUT` o `DELETE` desde JS debe incluir el encabezado `'X-CSRFToken': getCookie('csrftoken')` y `'Content-Type': 'application/json'`.
* **Control de Errores en UI:** Envolver las llamadas `fetch` en bloques `try { ... } catch (err) { ... }` mostrando alertas visuales Bootstrap (Toasts/Alerts) en caso de fallo de red o validación.

---

## 3. APIs y Prevención de Errores 404 / 500

Para evitar rutas rotas o caídas en integraciones externas (**Google AI Studio / Gemini**, **Google Calendar**) y endpoints internos:

1. **Enrutamiento con Namespaces (`urls.py`):**
   * Definir `app_name` en cada módulo y referenciar rutas dinámicamente mediante `{% url 'expedientes:detalle' expediente.id %}` en plantillas y `reverse('dashboard:index')` en Python, eliminando URLs escritas a mano que provocan errores `404 Not Found`.
2. **Manejo Semántico de Recursos:**
   * En vistas HTML, usar `get_object_or_404(Modelo, pk=id)`.
   * En endpoints de API (JSON), capturar `ObjectDoesNotExist` y responder explícitamente con `JsonResponse({'error': 'Recurso no encontrado'}, status=404)` en lugar de dejar caer una excepción no controlada (`500`).
3. **Tolerancia a Fallos en APIs Externas:**
   * Definir `timeout` en llamadas a Gemini / Google APIs y capturar excepciones de red o límites de cuota (*Rate Limits*), devolviendo un mensaje controlado al usuario.
   * Habilitar vistas personalizadas `templates/404.html` y `templates/500.html` cuando `DEBUG = False`.

---

## 4. Base de Datos y Conexiones de Datos (PostgreSQL)

* **Optimización de Consultas ORM:** Emplear `.select_related('cliente', 'abogado')` en relaciones `ForeignKey` y `.prefetch_related('documentos', 'pagos')` en relaciones inversas/M2M para evitar el problema de consultas $N+1$.
* **Transacciones Atómicas:** En operaciones críticas (ej. registrar un abono y actualizar el saldo del caso), envolver la ejecución en `with transaction.atomic():` garantizando atomicidad (ACID).
* **Conexión Segura:** Leer credenciales (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`) desde `.env` mediante `os.getenv()`, nunca quemadas en `settings.py`.

---

## 5. Seguridad, Hashing de Claves, Roles y Flujo Login / Admin

### 5.1. Cifrado (Hashing) de Contraseñas
* **Almacenamiento Criptográfico:** Django aplica hashing unidireccional con *salt* aleatorio (**PBKDF2-SHA256** o **Argon2**).
* **Buenas Prácticas:** Nunca guardar ni comparar contraseñas en texto plano; usar siempre `user.set_password(raw_password)`, `authenticate()` y `check_password()`.

### 5.2. Control de Acceso Basado en Roles (RBAC)
En cumplimiento con la **Ley Orgánica de Protección de Datos Personales (Ecuador)** para las sedes de Riobamba, Quito y Guayaquil:
* **Administrador / Socio:** Acceso global a auditoría (`simple_history`), reportes financieros y gestión de usuarios.
* **Colaborador aprobado:** Según la regla funcional confirmada para Banders, los abogados pueden consultar todos los clientes y expedientes. Se debe conservar quién creó cada registro (`creado_por`) para trazabilidad; no se debe restringir la consulta a expedientes propios si el negocio requiere visibilidad compartida.
* **Contadora / Asistente:** Acceso restringido a módulos de pagos, recibos y agenda, sin permisos de borrado estructural.
* **Todas las operaciones:** La visibilidad compartida no equivale a acceso anónimo. Exigir sesión autenticada, MFA y aprobación; restringir por rol las operaciones sensibles (por ejemplo, eliminar pagos o gestionar usuarios).

### 5.3. Flujo de Login y Salida Controlada de `/admin/` ("Que no quede atrapado en admin")
Para garantizar que los usuarios operativos no entren por `/admin/` ni queden bloqueados allí tras autenticarse:

1. **Punto de Entrada Único y MFA:**
   * Todo el personal inicia sesión por `/accounts/login/` con validación de segundo factor TOTP (`ProtegerMFAMiddleware`).
   * El middleware debe exigir MFA y aprobación también a superusuarios. No se debe confiar en que ocultar un enlace o conocer el código de Google Calendar proteja las vistas de Django.
   * Si el panel Django `/admin/` no debe usarse, retirarlo de las rutas públicas y administrar usuarios mediante un back office propio protegido; si se conserva, limitarlo en el servidor a superusuarios autorizados.
2. **Redirección Post-Login Explícita (`settings.py` y `adapter.py`):**
   ```python
   LOGIN_REDIRECT_URL = 'dashboard:index'
   LOGOUT_REDIRECT_URL = 'account_login'
   MFA_LOGIN_REDIRECT_URL = 'dashboard:index'
   MFA_TOTP_ACTIVATION_REDIRECT_URL = 'dashboard:index'
   ```
   * En el adaptador de autenticación (`get_login_redirect_url`), ignorar parámetros `?next=/admin/` si el usuario no es superusuario, redirigiéndolo siempre a `reverse('dashboard:index')`.

---

## 6. Seguridad en Carga de Documentos (Expedientes PDF)

* **Validación de Extensión y Tipo MIME Real:** Verificar tanto la extensión (`.pdf`, `.jpg`, `.png`) como la firma binaria (*magic bytes*, ej. `%PDF-`) del archivo subido para impedir la carga de scripts ejecutables (`.php`, `.sh`, `.exe`) renombrados.
* **Límite de Tamaño:** Validar el tamaño máximo permitido (ej. `10 MB`) en el `Clean` del formulario Django y en Nginx (`client_max_body_size 10M;`).
* **Antivirus y cuarentena:** Mantener los archivos fuera de acceso hasta completar un análisis antimalware (por ejemplo, ClamAV). Para imágenes, considerar decodificar y volver a codificar para descartar contenido adicional y metadatos. La extensión y el MIME declarados por el navegador no son prueba suficiente de que un archivo sea seguro.
* **Renombrado Seguro y Descarga Protegida:** Almacenar con nombres aleatorios (`uuid.uuid4().hex`), fuera de la raíz pública del servidor, sin permisos de ejecución. Servir únicamente tras comprobar sesión, aprobación/MFA y la política de acceso del registro. Validar que la ruta canónica permanezca dentro de `MEDIA_ROOT`; usar descarga como adjunto y `X-Content-Type-Options: nosniff`.
* **Rutas privadas:** `MEDIA_ROOT` es el directorio físico de almacenamiento; por sí solo no controla permisos. No publicar `MEDIA_URL` directamente para documentos confidenciales ni configurar Nginx para exponer esa carpeta sin autorización.

---

## 7. Protección de Secretos: `.env` y `.gitignore` (Cero Claves en GitHub)

* **Archivo `.env` (Exclusivo en Local y VPS — Prohibido en Git):**
  ```env
  DEBUG=False
  SECRET_KEY=clave_secreta_aleatoria_segura
  GEMINI_API_KEY=clave_api_google_ai_studio
  DB_NAME=config
  DB_USER=postgres
  DB_PASSWORD=password_seguro_postgresql
  DB_HOST=localhost
  DB_PORT=5432
  EMAIL_HOST_PASSWORD=clave_aplicacion_gmail
  ```
* **Archivo `.gitignore` Obligatorio:**
  ```gitignore
  venv/
  env/
  __pycache__/
  *.py[cod]
  .env
  .env.*
  !.env.example
  *.sqlite3
  media/
  staticfiles_production/
  .vscode/
  .idea/
  .DS_Store
  ```

---

## 8. Revisión y Pasos de Testing con GitHub Copilot Agent

El uso de **GitHub Copilot Agent** (en VS Code / PyCharm) permite automatizar la auditoría estática, generar suites de pruebas unitarias/integración (`pytest` / `django.test`) y verificar regresiones antes de hacer `git push` al servidor VPS.

### Paso 1: Preparar el Entorno de Testing en el Proyecto
1. Asegúrate de tener instalado el entorno de pruebas en tu entorno virtual local:
   ```bash
   pip install pytest pytest-django coverage bandit
   ```
2. Crea un archivo `pytest.ini` en la raíz del proyecto (`Bandersfinal/`):
   ```ini
   [pytest]
   DJANGO_SETTINGS_MODULE = proyectoBanders.config.settings
   python_files = tests.py test_*.py *_tests.py
   ```
3. Abre el panel de **GitHub Copilot Chat** en modo **Agent (`@workspace` / Agent Mode)** para darle contexto completo de `proyectoBanders/` y `templates/`.

### Paso 2: Auditoría Guiada por Capas con Prompts para Copilot Agent
Ejecuta estos prompts secuenciales en **Copilot Agent** para revisar y corregir cada capa antes de desplegar:

* **2.1. Auditoría de Seguridad, Secretos y `.gitignore`:**
  > *"Revisa todo el workspace buscando contraseñas, API keys o credenciales quemadas en el código fuente (incluyendo `settings.py`, `views.py` y scripts JS). Verifica que `.env` esté excluido en `.gitignore` y que todas las variables sensibles usen `os.getenv()`."*
* **2.2. Revisión de Frontend Responsive (Bootstrap 5) y JS:**
  > *"Analiza todos los archivos HTML en `templates/` y verifica: 1) uso correcto de clases responsivas Bootstrap 5 y `table-responsive`, 2) presencia de `{% csrf_token %}` en todos los formularios `POST`, y 3) manejo de errores `try/catch` y envío de `X-CSRFToken` en las peticiones `fetch` de JavaScript."*
* **2.3. Verificación de APIs y Prevención de Errores 404/500:**
  > *"Audita todos los archivos `urls.py` y `views.py` del proyecto. Detecta enlaces hardcodeados en templates que puedan generar error 404, verifica que se use `get_object_or_404` o respuestas JSON 404 controladas, y comprueba que las llamadas a la API de Gemini tengan `timeout` y manejo de excepciones."*
* **2.4. Auditoría de Roles, Login, MFA y Redirección de `/admin/`:**
  > *"Revisa el flujo de autenticación en `usuarios/adapter.py`, `usuarios/middleware.py` y las vistas. Verifica que las vistas operativas exijan sesión, MFA y aprobación; que los superusuarios también cumplan MFA; que `LOGIN_REDIRECT_URL` envíe al dashboard; y que el acceso a `/admin/` siga la política administrativa aprobada. Los abogados aprobados pueden consultar todos los clientes y expedientes, pero no deben poder ejecutar acciones administrativas fuera de sus permisos."*
* **2.5. Verificación de Carga Segura de Documentos:**
  > *"Revisa las cargas de documentos en `expedientes/`, `clientes/`, `abogados/` y `asistente_ia/`. Verifica límites de tamaño y tipos permitidos, cuarentena/antivirus, almacenamiento privado y permisos de descarga; no consideres la extensión ni el MIME declarado por el navegador como prueba suficiente."*

### Paso 3: Generación y Ejecución de Tests Automatizados con Copilot Agent
Pide al agente que genere los archivos `test_seguridad.py`, `test_roles_login.py`, `test_apis_404.py` y `test_documentos.py`:

> *"En modo Agente, crea una suite de pruebas automatizadas usando `django.test.TestCase` y `Client` que pruebe:
> 1. Hashing de contraseñas (`check_password`) y bloqueo de login con credenciales inválidas.
> 2. Login exitoso de un colaborador aprobado verificando que redirige al dashboard y que no se concede acceso operativo antes de completar MFA/aprobación.
> 3. Acceso autorizado: un abogado aprobado puede consultar clientes y expedientes creados por otro abogado; un visitante anónimo no puede consultar esos datos ni modificar pagos o audiencias. Las acciones administrativas quedan restringidas al superusuario.
> 4. Rutas y APIs: verificar que consultar un ID inexistente devuelva 404 controlado y no 500.
> 5. Carga de documentos: verificar que se rechacen tipos no permitidos y archivos sobre el límite, y que un archivo en cuarentena no pueda descargarse antes de completar el análisis."*

Luego, ejecuta la batería de pruebas y el análisis de cobertura y seguridad desde la terminal:

```bash
# 1. Ejecutar todos los tests automatizados con cobertura
coverage run -m pytest -v
coverage report -m

# 2. Ejecutar análisis estático de seguridad en Python (Bandit)
bandit -r proyectoBanders/ -ll

# 3. Verificar antes de subir a GitHub que .env no esté rastreado
git status
```

### Paso 4: Criterio de Aprobación Pre-Despliegue (Quality Gate)
Solo realizar `git push origin main` y `git pull` en el servidor VPS Contabo cuando:
* El **100% de los tests** de login, MFA/aprobación, permisos del back office y acceso no autorizado a `/admin/`, roles, APIs 404 y cargas pasen en verde (`PASSED`).
* `bandit` reporte **0 vulnerabilidades de severidad alta o media**.
* `git status` confirme que **ningún archivo `.env`, `media/` o `db.sqlite3`** está incluido en el commit.

---

## 9. Hallazgos de revisión y estado local (26 de noviembre de 2026)

Esta sección contrasta las recomendaciones con el código local actual. Las correcciones descritas aún deben desplegarse y las migraciones deben aplicarse en el servidor. Las rutas de código son relativas a `proyectoBanders/`.

| Prioridad | Hallazgo observado | Riesgo y recomendación |
|---|---|---|
| Corregido en código local | `config/settings.py`: `DEBUG` ahora es falso por defecto, `ALLOWED_HOSTS` se configura por entorno y no acepta `*`; la clave Django es obligatoria y las credenciales de PostgreSQL se leen del entorno. | Antes de desplegar, configurar las variables del servidor indicadas al final de este informe. No se inspeccionó ni se debe subir `.env`. Se quitó también el servicio público de `MEDIA_URL` en modo debug para evitar saltarse la protección de archivos. |
| Corregido en código local | `pagos/views.py`: los listados y detalles requieren inicio de sesión; las acciones de creación, abonos y borrado son solo `POST`. | El middleware exige MFA y aprobación antes de acceder al sistema. Falta definir si eliminar pagos/abonos debe quedar limitado a ciertos roles; actualmente cualquier colaborador aprobado puede usar esas acciones. |
| Corregido en código local | `audiencias/views.py`: calendario y acciones requieren inicio de sesión; crear, editar, eliminar y cambiar estado son acciones `POST`. | El enlace de Google abre una plantilla de evento para añadir manualmente; no es sincronización OAuth ni notificación externa. Confirmar si todos los colaboradores aprobados pueden modificar audiencias. |
| Corregido en código local | `busqueda/views.py`: la búsqueda requiere inicio de sesión. | Las vistas operativas pasan además por el middleware MFA/aprobación. |
| Corregido en código local | `abogados/views.py` y `usuarios/middleware.py`: se eliminó el bypass TOTP fijo; se exige MFA también al superusuario y la aprobación a los demás colaboradores. | No se ha añadido todavía limitación de intentos de MFA; conviene incluirla antes de exposición pública. |
| Corregido en código local | `media_protegido` exige MFA/aprobación, confina la ruta canónica a `MEDIA_ROOT`, rechaza archivos inexistentes y añade `nosniff`. El enlace de documentos de expedientes ya usa esta ruta protegida. | Los colaboradores activos/aprobados con MFA comparten acceso de lectura según el requisito confirmado. La configuración de Nginx/servidor también debe evitar publicar directamente el directorio de media. |
| Corregido en código local | El directorio filtra perfiles aprobados/activos; las vistas de documentos pasan por MFA/aprobación. | Las operaciones de gestión de usuarios se reservan al Back Office del superusuario. |
| Parcialmente corregido en código local | Los puntos activos de carga de documentos en `expedientes/`, `clientes/`, `abogados/` y Gemini ahora limitan a 10 MB y verifican extensión/formato; imágenes permitidas también se validan como imágenes. | Esto rechaza formatos no permitidos y archivos con firma/contenido incorrectos, pero **no detecta todo malware**. Para ese requisito falta análisis antimalware en servidor (por ejemplo, ClamAV), cuarentena y bloqueo de entrega hasta obtener resultado limpio. |
| Pendiente | `usuarios/adapter.py` permite el registro, aunque las cuentas nuevas quedan pendientes de aprobación. | La aprobación manual está aplicada; quedan controles contra registros automatizados. |
| Corregido en código local | Se retiró la ruta de Django Admin `/admin/` y se creó `/backoffice/`, con comprobación de superusuario. La gestión está integrada en Banders. | Se pueden aprobar/suspender cuentas, ajustar rol/ciudad, enviar enlace de restablecimiento y restablecer MFA/cerrar sesiones. Se prefiere desactivar antes que borrar. Falta una bitácora administrativa con actor/fecha. |
| Informativa | `clientes/views.py` y `expedientes/views.py` permiten a usuarios autenticados consultar listas compartidas, mientras el dashboard conserva filtros propios. | La visibilidad compartida de clientes y expedientes es una decisión funcional confirmada, no un fallo por sí sola. Unificar la regla entre pantallas y conservar `creado_por` para auditoría; aplicar permisos distintos a lectura, edición y borrado. |
| Informativa | En `audiencias/models.py` y `audiencias/templates/audiencias/pages-calendar.html`, el botón de Google genera una URL `calendar/render?action=TEMPLATE`. El contexto de notificaciones lista las audiencias próximas, pero no filtra por usuarios asignados; no se encontró envío por correo ni tarea programada. | Esto ofrece agregar un evento manualmente a Google Calendar, no sincronización automática ni notificación externa. Definir si la agenda se ve por todos y si los avisos son solo para abogados asignados; para correo/notificaciones programadas, implementar un mecanismo explícito y protegido. |
| Corregido en código local | Una foto de perfil referenciaba `perfiles/fotos/favicon.ico`, pero no existía bajo `MEDIA_ROOT`, y el fallback tenía un nombre incorrecto. Además, el flujo de login apuntaba a un nombre de ruta de dashboard inexistente. | Se usa el avatar estático existente, se corrigieron las redirecciones de login y se añadieron pruebas focalizadas para fallback y acceso protegido. |

### Recomendación para el back office de superusuario

El módulo está implementado dentro del mismo proyecto y la ruta `/admin/` ya no está montada. El Back Office está protegido por comprobación de superusuario y el middleware MFA. Las bajas se hacen desactivando la cuenta para conservar los registros. Aún falta guardar una bitácora de quién hizo los cambios y cuándo, y definir si se requiere reautenticación para cambios sensibles. La bóveda se mantiene visible para colaboradores activos/aprobados con MFA.

El directorio queda para consultar perfiles aprobados; roles, ciudades, accesos, aprobación y recuperación de MFA/contraseña se gestionan en el Back Office.

Separar permisos del sistema (por ejemplo, abogado/contador/superusuario) de áreas de negocio (inmobiliaria/migración/ventas) y sedes/ciudades. No tratar las áreas de negocio como privilegios administrativos. Si el back office reemplaza las funciones que se necesitan, retirar `path('admin/', admin.site.urls)` para que `/admin/` no esté montado; cambiar la URL por una secreta no sustituye los permisos.

### Gestión de credenciales de Gemini

Cada abogado puede guardar/reemplazar su propia clave desde la sección de configuración de Gemini. Se cifra en la base de datos y la interfaz no la vuelve a mostrar. `GEMINI_CREDENTIAL_ENCRYPTION_KEY` debe configurarse de forma segura fuera del repositorio y de la base de datos; perder o cambiar esa clave impediría descifrar credenciales guardadas. No se implementó rotación de claves para eludir cuotas.

La clave por usuario tiene prioridad; se conserva `GEMINI_API_KEY` global como compatibilidad temporal si un usuario aún no ha guardado la suya. El límite de 10 MB está aplicado solo a los archivos enviados a Gemini; no equivale a protección antimalware.

### Configuración necesaria antes de desplegar

Configurar en el entorno del servidor, sin poner valores secretos en Git:

* `SECRET_KEY` (obligatoria), `DEBUG=False` y `ALLOWED_HOSTS` con los dominios reales separados por coma. La sesión y cookie CSRF requieren HTTPS cuando `DEBUG=False`.
* `DB_NAME`, `DB_USER`, `DB_PASSWORD` (o `POSTGRES_PASSWORD`), `DB_HOST` y `DB_PORT`.
* `GEMINI_CREDENTIAL_ENCRYPTION_KEY` con una clave Fernet generada una vez y respaldada de forma segura.
* Los valores SMTP y `GEMINI_API_KEY` solo si se usa la clave global de respaldo.

No abrir ni subir `.env`. La clave Fernet debe conservarse fuera de la base de datos; no regenerarla tras guardar claves de usuarios.

### Pendientes antes de producción

1. Aplicar y verificar migraciones: ciudad/roles y modelo de credenciales Gemini.
2. Completar límite de 10 MB y validación de cargas en todos los formularios; decidir/configurar análisis antimalware.
3. Definir permisos por rol para borrar pagos/abonos y editar/eliminar audiencias; añadir límite de intentos MFA y bitácora del Back Office.
4. Confirmar configuración del proxy para que no publique `MEDIA_ROOT` y probar la carga responsive de las pantallas.
5. Se rediseñaron login, MFA y recuperación/cambio de contraseña; Back Office e IA también tienen ajustes responsive. No se ha certificado aún el diseño responsive de todos los módulos.