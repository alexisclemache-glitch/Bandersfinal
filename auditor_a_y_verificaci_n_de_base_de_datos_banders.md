# 🗄️ Auditoría y Verificación de Base de Datos (PostgreSQL + Django ORM)

**Proyecto:** Plataforma Web Integral — Consorcio Jurídico Contable Banders  
**Motor de Base de Datos:** PostgreSQL (Producción en VPS Contabo)  
**ORM / Capa de Datos:** Django Models (`proyectoBanders.*`)  
**Rol:** Arquitecto de Datos & DBA Senior  

---

## 1. Construcción, Normalización y Modelo Entidad-Relación (ER)

Para garantizar integridad y evitar duplicidad de información en las sedes de **Riobamba, Quito y Guayaquil**, la base de datos debe cumplir al menos hasta la **Tercera Forma Normal (3FN)**:

### 1.1. Estructura de Entidades Principales y Relaciones
* **`UsuarioCustom` (`usuarios`):** Entidad central de autenticación y roles (Administrador, Abogado, Contadora, Asistente, Psicóloga).
* **`Cliente` (`clientes`):** Ficha única del cliente (cédula/RUC único, nombres, teléfono, correo, ciudad/sede). *Regla:* Un cliente no se duplica aunque tenga múltiples procesos legales.
* **`Expediente` (`expedientes`):** Relación `N:1` con `Cliente` y `N:1` con `UsuarioCustom` (abogado responsable). Contiene estado del caso, materia (migratorio, laboral, penal, tránsito, niñez, estafas), juzgado/trámite y observaciones.
* **`DocumentoExpediente` (`expedientes`):** Relación `N:1` con `Expediente`. Almacena la ruta segura del archivo PDF, fecha de carga y usuario que lo subió.
* **`Audiencia` (`audiencias`):** Relación `N:1` con `Expediente` y `UsuarioCustom`. Registra fecha/hora, enlace de Google Meet / ID de Google Calendar y estado de notificación.
* **`Pago` / `Abono` (`pagos`):** Relación `N:1` con `Expediente` (o acuerdo de honorarios). Registra monto, método de pago, fecha, saldo pendiente y número de recibo PDF.
* **Tablas de Auditoría (`simple_history`):** Tablas `Historical*` que registran quién creó, modificó o cambió estados de expedientes y pagos, cumpliendo con la **Ley Orgánica de Protección de Datos Personales (Ecuador)**.

### 1.2. Checklist de Verificación del Diseño Relacional
- [ ] **Sin grupos repetitivos (1FN):** No existen columnas como `documento_1`, `documento_2` o `abono_1`, `abono_2` dentro de `Expediente`; cada uno vive en su propia tabla hija.
- [ ] **Dependencia funcional completa (2FN y 3FN):** Los datos personales del cliente (teléfono, dirección, cédula) residen únicamente en `Cliente` y no se repiten en `Expediente` ni en `Pago`.
- [ ] **Tipos de datos estrictos:**
  - Dinero y honorarios siempre con `DecimalField(max_digits=10, decimal_places=2)` (en PostgreSQL `NUMERIC`), **nunca** `FloatField` para evitar errores de redondeo financiero.
  - Fechas y horas con `DateTimeField` y `USE_TZ = True` (`America/Guayaquil`).
  - Estados y categorías con `choices` definidos en el modelo para evitar valores inconsistentes.

---

## 2. Claves Primarias (PK), Claves Foráneas (FK) e Integridad Referencial

### 2.1. Claves Primarias (Primary Keys)
* **Identificador Interno:** Uso de `BigAutoField` (`BIGSERIAL` en PostgreSQL) como clave primaria autoincremental (`id`) para uniones (`JOIN`) rápidas y eficientes.
* **Identificadores Públicos / Negocio:** Para números de expediente, cédulas de identidad o códigos de recibo expuestos en URLs, usar campos con restricción `unique=True` (o `UUIDField` secundario) para evitar enumeración secuencial de registros.

### 2.2. Claves Foráneas y Políticas `on_delete` (Crítico en Sistemas Legales)
Toda relación `ForeignKey` debe tener explícita su política de borrado para evitar pérdida accidental de historial jurídico o contable:

| Relación Padre $\rightarrow$ Hijo | Política Recomendada (`on_delete`) | Justificación de Negocio |
| :--- | :--- | :--- |
| `Cliente` $\rightarrow$ `Expediente` | `models.PROTECT` | Impide borrar un cliente si tiene expedientes judiciales activos o históricos. |
| `Expediente` $\rightarrow$ `Pago` | `models.PROTECT` | Protege la trazabilidad contable y tributaria; no se puede eliminar un caso con pagos asociados. |
| `UsuarioCustom` $\rightarrow$ `Expediente` | `models.SET_NULL` (`null=True`) | Si un abogado deja el consorcio, sus expedientes no se borran; quedan disponibles para reasignación. |
| `Expediente` $\rightarrow$ `DocumentoExpediente` | `models.CASCADE` | Solo si se elimina un expediente borrador sin historial, se limpian sus adjuntos asociados. |

---

## 3. Estrategia de Índices y Restricciones (Constraints)

Un buen diseño de índices evita escaneos completos de tabla (*Sequential Scans*) cuando crecen los miles de expedientes y movimientos:

1. **Índices Automáticos:** PostgreSQL crea índices B-Tree automáticamente para `PRIMARY KEY` y campos `unique=True` (ej. `email` del usuario, `cedula` del cliente, `codigo_expediente`).
2. **Índices Explícitos (`db_index=True` o `Meta.indexes`):**
   * En columnas usadas frecuentemente en filtros (`WHERE`), búsquedas y ordenamientos (`ORDER BY`):
     - `Expediente`: `estado`, `materia`, `fecha_creacion`, `abogado_id`, `cliente_id`.
     - `Audiencia`: `fecha_hora` (crítico para alertas próximas y sincronización con Google Calendar).
     - `Pago`: `fecha_pago`, `estado_pago`.
3. **Índices Compuestos (`Meta.indexes`):**
   * Cuando el dashboard filtra por abogado y estado al mismo tiempo:
     ```python
     class Meta:
         indexes = [
             models.Index(fields=['abogado', 'estado'], name='idx_exp_abogado_estado'),
             models.Index(fields=['fecha_hora', 'estado'], name='idx_aud_fecha_estado'),
         ]
     ```
4. **Restricciones de Integridad (`CheckConstraint` / `UniqueConstraint`):**
   * Garantizar a nivel de motor PostgreSQL que ningún pago tenga monto negativo (`monto > 0`) y que no existan dos audiencias duplicadas exactamente en el mismo expediente, fecha y hora.

---

## 4. Optimización de Consultas (Django ORM y SQL)

### 4.1. Eliminación del Problema de Consultas $N+1$
* **Relaciones `ForeignKey` / `OneToOne`:** Usar `.select_related('cliente', 'abogado')` para resolver la consulta en un solo `INNER/LEFT JOIN` SQL.
* **Relaciones Inversas / `ManyToMany`:** Usar `.prefetch_related('documentos', 'pagos', 'audiencias')` para cargar colecciones hijas en 2 consultas optimizadas en lugar de ejecutar 1 consulta por cada fila de la tabla.

### 4.2. Buenas Prácticas en Consultas Agregadas y Paginación
* **Cálculos en Base de Datos (No en Python):** Para totales del Dashboard (ingresos del mes, casos activos por sede), usar `aggregate(Sum('monto'))` y `annotate(total_casos=Count('id'))` en lugar de traer todos los objetos a memoria con `for`.
* **Carga Parcial de Columnas:** En listados extensos, usar `.only('id', 'codigo', 'estado', 'cliente__nombres')` o `.defer('observaciones_largas')`.
* **Paginación Obligatoria:** Aplicar `Paginator` (ej. 20 o 25 registros por página) en listados de clientes, expedientes y auditoría.

### 4.3. Transacciones Atómicas (ACID)
Toda operación que modifique múltiples tablas (ej. registrar un abono, actualizar el saldo del expediente y emitir el recibo) debe ejecutarse dentro de un bloque atómico:
```python
from django.db import transaction

with transaction.atomic():
    pago = Pago.objects.create(...)
    expediente.saldo_pendiente -= pago.monto
    expediente.save(update_fields=['saldo_pendiente'])
```

---

## 5. Comandos de Verificación y Auditoría en Servidor (Django + PostgreSQL)

Ejecuta estas verificaciones periódicamente antes y después de desplegar cambios en el VPS:

### 5.1. Verificación desde Django (`manage.py`)
```bash
# 1. Verificar que no existan cambios en modelos sin migración generada
python manage.py makemigrations --check --dry-run

# 2. Verificar el estado de todas las migraciones aplicadas ([X]) vs pendientes ([ ])
python manage.py showmigrations

# 3. Revisar el SQL exacto que ejecutará una migración antes de aplicarla
python manage.py sqlmigrate expedientes 0001

# 4. Ejecutar chequeo integral de integridad del sistema y modelos
python manage.py check --deploy
```

### 5.2. Inspección Directa en PostgreSQL (`psql`)
Conéctate a PostgreSQL en el servidor (`sudo -u postgres psql -d config`) y ejecuta:

```sql
-- 1. Listar todas las tablas, su tamaño en disco e índices asociados
SELECT
    relname AS tabla,
    pg_size_pretty(pg_total_relation_size(relid)) AS tamano_total,
    n_live_tup AS filas_estimadas
FROM pg_stat_user_tables
ORDER BY pg_total_relation_size(relid) DESC;

-- 2. Verificar claves foráneas sin índice (posibles cuellos de botella en JOINs)
SELECT
    c.conrelid::regclass AS tabla,
    a.attname AS columna_fk,
    c.conname AS nombre_constraint
FROM pg_constraint c
JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
WHERE c.contype = 'f'
  AND NOT EXISTS (
      SELECT 1 FROM pg_index i
      WHERE i.indrelid = c.conrelid
        AND a.attnum = ANY(i.indkey)
  );

-- 3. Analizar el plan de ejecución de una consulta crítica (detectar Seq Scan vs Index Scan)
EXPLAIN ANALYZE
SELECT * FROM expedientes_expediente
WHERE abogado_id = 1 AND estado = 'EN_PROCESO';

-- 4. Verificar uso de índices vs escaneos secuenciales
SELECT
    relname AS tabla,
    seq_scan AS escaneos_completos,
    idx_scan AS escaneos_por_indice
FROM pg_stat_user_tables
ORDER BY seq_scan DESC;
```

---

## 6. Seguridad, Credenciales y Respaldos Automatizados (Backups)

1. **Credenciales fuera de `settings.py`:**
   * Migrar la contraseña y parámetros de `DATABASES` en `settings.py` para leerlos exclusivamente desde `.env` (`os.getenv('DB_PASSWORD')`), evitando contraseñas en texto plano en el repositorio.
2. **Principio de Mínimo Privilegio en PostgreSQL:**
   * Crear un usuario dedicado para la aplicación (`banders_app_user`) con permisos únicamente sobre la base de datos `config` (`SELECT, INSERT, UPDATE, DELETE`), reservando el superusuario `postgres` solo para administración del servidor.
3. **Respaldos Automatizados (`pg_dump`):**
   * Configurar una tarea programada (`crontab -e`) en el VPS Contabo para generar respaldos diarios comprimidos fuera de la carpeta pública web:
     ```bash
     # Backup diario a las 02:00 AM con retención de 15 días
     0 2 * * * pg_dump -U postgres -F c -b -v -f /var/backups/postgresql/banders_$(date +\%Y\%m\%d).backup config && find /var/backups/postgresql/ -type f -mtime +15 -delete
     ```

---

## 7. Prompt de Auditoría de Base de Datos para GitHub Copilot Agent

Copia y pega este prompt en **GitHub Copilot Chat (Modo Agente)** dentro de tu proyecto para auditar automáticamente todos tus modelos y consultas:

> *"Actúa como un DBA Senior de PostgreSQL y Arquitecto Django. Analiza todos los archivos `models.py` y `views.py` en `proyectoBanders/`. Verifica:
> 1. Que todas las relaciones `ForeignKey` tengan políticas `on_delete` seguras (`PROTECT` o `SET_NULL` en clientes, expedientes y pagos).
> 2. Que los campos monetarios usen `DecimalField` y no `FloatField`.
> 3. Que existan `db_index=True` o `Meta.indexes` en columnas filtradas frecuentemente (estado, fechas, abogado, cliente).
> 4. Que las vistas usen `select_related` y `prefetch_related` para evitar consultas N+1, y `transaction.atomic()` al registrar pagos o cambios críticos.
> 5. Que `DATABASES` en `settings.py` lea todas sus credenciales desde `.env` sin contraseñas quemadas.
> Entrégame un reporte con los hallazgos exactos por archivo y el código corregido."*