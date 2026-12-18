# Guía de estudio de Aforo

Esta guía es para entender el proyecto a fondo y poder explicarlo en una entrevista. Trae:

- el mapa del código y el recorrido de una petición;
- los cinco retos, cada uno con el fragmento clave y la prueba que lo demuestra;
- 30 preguntas de entrevista con su respuesta;
- un orden de lectura recomendado.

## 1. Mapa del código

```
backend/
  app/main.py                 crea la app: middlewares, rutas, dispatcher, límites
  app/core/                   infraestructura compartida
    db.py                     Database y UnitOfWork: una transacción, tenant fijado con set_config
    tenancy.py                Principal (usuario, estudio, rol) a partir del token
    idempotency.py            Idempotency-Key: INSERT … ON CONFLICT + respuesta guardada
    outbox.py                 dispatcher: reclama eventos con SKIP LOCKED, reintentos con backoff
    security.py               Argon2, JWT de acceso, rotación de refresh tokens
    errors.py                 códigos de error → respuestas RFC 9457
    rate_limit.py             ventana deslizante por IP y bloqueo de login
  app/modules/<módulo>/       identity, studios, catalog, credits, bookings, waitlist,
                              attendance, reports, notifications, audit, jobs, demo
    domain.py                 reglas puras, sin I/O (cobertura 100 %)
    repository.py             SQL de las tablas del módulo
    service.py                casos de uso; abre la unidad de trabajo
    schemas.py / api.py       modelos y rutas HTTP
  migrations/versions/        0001 esquema, 0002 RLS, roles y funciones SECURITY DEFINER
  scripts/                    start (migra y arranca), seed_demo, admin (verify-ledger), smoke
  tests/                      unit, integration, property, isolation, concurrency
  load/locustfile.py          prueba de carga
frontend/
  src/app/                    rutas: landing, /e/[slug], (cliente), /estudio, /bandeja
  src/lib/api.ts              cliente HTTP: token en memoria, refresh single-flight, Idempotency-Key
  src/components/             calendario, diálogo de reserva, shell, estados de carga y error
  e2e/                        Playwright contra el stack real
docs/                         arquitectura, ADR, API, carga y esta guía
```

### Recorrido de una petición

Así viaja una reserva desde el navegador hasta la base de datos:

1. El navegador llama `POST /api/v1/bookings` a su **mismo origen**. Next.js reescribe la ruta
   hacia la API ([ADR 0007](adr/0007-next-proxy-first-party-cookies.md)).
2. FastAPI valida el token y construye el `Principal` (usuario, estudio, rol).
3. `idempotency.run_idempotent` abre una transacción y ejecuta
   `set_config('app.studio_id', …, true)`. Desde ese momento RLS solo deja ver filas de ese
   estudio.
4. Reclama la llave con `ON CONFLICT`. Si ya existía, devuelve la respuesta guardada.
5. `bookings.service` toma el cupo (UPDATE condicional) y consume el crédito del lote que vence
   primero. Luego escribe la reserva, el libro, la auditoría y el evento del outbox.
6. Se guarda la respuesta junto con la llave y se hace `COMMIT`; todo o nada.
7. El commit despierta al dispatcher, que procesa el evento y deja la notificación en la bandeja.

## 2. Los cinco retos

### Reto 1: sin sobrecupo bajo concurrencia

**Problema:** 50 personas piden los últimos 3 cupos en el mismo segundo. Si el código hace
"leer, comparar, escribir", dos transacciones pueden leer 11 de 12 y ambas reservar.

**Solución:** una sola sentencia condicional en `backend/app/modules/catalog/repository.py`.

```sql
UPDATE class_sessions SET booked_count = booked_count + 1
WHERE id = :id AND status = 'scheduled' AND booked_count < capacity
RETURNING booked_count
```

PostgreSQL bloquea la fila. Si otra transacción la modificó, al confirmarse esa otra **vuelve a
evaluar el `WHERE`** con el valor nuevo. Solo `capacity` incrementos pasan; los demás no devuelven
fila y la API responde `409 SESSION_FULL`. El `CHECK (booked_count <= capacity)` es la red de
seguridad.

**Prueba:** `backend/tests/concurrency/test_races.py`.

```python
people = await clients(client, app, studio, 50)
responses = await asyncio.gather(*(helpers.book(client, p, sid) for p in people))
codes = Counter(r.status_code for r in responses)
assert codes == {201: 3, 409: 47}
booked, capacity, confirmed = await session_state(db, studio, sid)
assert booked == confirmed == capacity == 3
```

En la prueba de carga hubo 6 000 intentos para 84 cupos: terminaron 84 reservas y ninguna clase
sobrevendida.

### Reto 2: créditos que siempre cuadran

**Problema:** los paquetes se solapan y vencen en fechas distintas. Cada caso trata el crédito
distinto: la cancelación a tiempo lo devuelve, la tardía no, la inasistencia lo quema y la
cancelación del estudio lo devuelve a todos.

**Solución:**

- **Lotes:** cada compra crea un lote (`granted`, `remaining`, `expires_at`).
- **Consumo:** sale del lote que vence primero, bloqueado (`credits/repository.py`):

  ```sql
  UPDATE credit_lots SET remaining = remaining - 1
  WHERE id = (SELECT id FROM credit_lots
              WHERE client_id = :cid AND remaining > 0 AND expires_at > :now
              ORDER BY expires_at, created_at LIMIT 1 FOR UPDATE)
  RETURNING id
  ```

- **Devolución:** vuelve **al mismo lote**. Si ese lote ya venció, se registra
  `refund_skipped_expired` y se explica al cliente.
- **Libro:** cada movimiento es una fila **inmutable** en `credit_ledger`, con su razón.
- **Invariante:** el `remaining` de cada lote es igual a la suma de sus movimientos.
  `python -m scripts.admin verify-ledger` lo revisa en todos los estudios.

**Pruebas:**

- `tests/property/test_credit_model.py`: una máquina de estados de Hypothesis que compra, reserva,
  cancela, deja pasar el tiempo y vence lotes, más secuencias aleatorias contra la API real.
- `test_one_credit_ten_sessions`: un solo crédito no alcanza para dos clases, aunque las pida en
  paralelo.

### Reto 3: reintentos seguros (idempotencia)

**Problema:** el Wi-Fi del gimnasio se cae y el celular reintenta. No se puede reservar ni cobrar
dos veces, y el cliente debe recibir la misma respuesta.

**Solución:** `backend/app/core/idempotency.py`.

```python
inserted = await uow.first(
    "INSERT INTO idempotency_keys (studio_id, user_id, key, request_hash) "
    "VALUES (:sid, :uid, :key, :hash) ON CONFLICT (studio_id, user_id, key) DO NOTHING RETURNING id",
    ...)
if inserted is not None:
    async with uow.conn.begin_nested():      # savepoint
        result = await handler(uow)          # el caso de uso
    ...guardar status y cuerpo en la misma fila...
```

Cómo funciona:

- **Misma transacción:** la llave, el efecto y la respuesta se confirman juntos.
- **Duplicado concurrente:** espera en el índice único y luego lee la respuesta guardada.
- **Errores de negocio** (por ejemplo `SESSION_FULL`): se guardan también. El savepoint deshace el
  efecto pero conserva la llave, así que un reintento recibe el mismo 409.
- **Llave reutilizada** con otro cuerpo: `422 IDEMPOTENCY_KEY_REUSED`.
- **En el frontend:** una llave por intención, que se conserva en los reintentos de esa intención.

**Pruebas:**

- `test_same_idempotency_key_twenty_times`: 20 peticiones idénticas en paralelo producen una sola
  reserva y 20 respuestas iguales.
- `test_idempotency_*` en `tests/integration/test_bookings.py`.
- Un test de componente que fija un bug real que encontró el E2E: el diálogo renovaba la llave
  antes de enviar la petición.

### Reto 4: lista de espera confiable con outbox

**Problema:** cuando alguien cancela, el primero en espera debe recibir la oferta y el correo
**exactamente una vez**, y nunca por un cambio que luego se deshizo.

**Solución:**

- La cancelación, la oferta y el evento en `outbox_events` se escriben en la **misma transacción**.
  El cupo queda reservado para la oferta.
- Después, el dispatcher (`core/outbox.py`) reclama eventos con una función `SECURITY DEFINER`:

  ```sql
  SELECT … FROM outbox_events e
  WHERE e.processed_at IS NULL AND e.failed_at IS NULL AND (e.attempts = 0 OR e.available_at <= p_now)
  ORDER BY e.available_at, e.created_at
  LIMIT p_limit
  FOR UPDATE SKIP LOCKED
  ```

- `SKIP LOCKED` hace que dos dispatchers nunca tomen el mismo evento. Cada evento se procesa bajo
  el RLS de su estudio, dentro de un savepoint.
- Si falla, se reintenta con backoff exponencial y, al agotar los intentos, se marca como fallido.

**Pruebas:**

- `test_two_dispatchers_process_each_event_once`;
- `test_cancel_and_book_race_with_waitlist`;
- `test_outbox_retries_with_backoff_then_fails`;
- en el navegador, `frontend/e2e/flows.spec.ts`: A cancela, B ve el correo en su bandeja, acepta
  y queda confirmada.

### Reto 5: aislamiento entre estudios con RLS

**Problema:** muchos estudios comparten la base de datos. Un `WHERE studio_id` olvidado filtraría
clientes de otro estudio.

**Solución:** `migrations/versions/0002_rls_roles_functions.py`.

- **RLS forzado:** cada tabla de tenant tiene `ENABLE` y `FORCE ROW LEVEL SECURITY`, con la política
  `studio_id = app_current_studio()`, que lee `current_setting('app.studio_id', true)`.
- **Rol de la API:** se conecta como `aforo_app`, que no es dueño de nada y no tiene `BYPASSRLS`.
- **Sin contexto no hay filas:** sin tenant no se ve nada y las escrituras fallan el `WITH CHECK`.
- **Valor local a la transacción:** `set_config(…, true)` evita que una conexión del pool arrastre
  el tenant de otra petición.
- **Cruces legítimos:** pasan por funciones `SECURITY DEFINER` pequeñas con `search_path` fijo:
  login por slug, refresh token, reclamo del outbox, barridos y purga de la demo.

**Pruebas** (`tests/isolation/test_tenant_isolation.py`):

- cada tabla oculta las filas del otro estudio;
- sin tenant no se ve nada;
- las escrituras cruzadas fallan;
- **todas las rutas** llamadas con ids de otro estudio responden 404 o 403;
- el rol de la app no puede saltarse RLS.

En el navegador, un cliente de otro estudio nunca ve el horario de Pulso.

## 3. Preguntas de entrevista

**Arquitectura**

1. **¿Por qué un monolito modular y no microservicios?**
   Una reserva toca cupo, crédito, libro, outbox e idempotencia, y debe ser una sola transacción
   ACID. Con microservicios sería una saga distribuida. Además, el plan gratuito permite un solo
   proceso. Los módulos tienen forma fija y reglas de importación, así que extraer uno después es
   posible ([ADR 0001](adr/0001-modular-monolith.md)).

2. **¿Qué va en `domain.py` y por qué tiene cobertura del 100 %?**
   Las reglas puras: ventanas de reserva, plazos de cancelación, a qué lote se devuelve un
   crédito, cuándo se bloquea a un cliente. No tienen I/O, así que se prueban exhaustivamente y
   rápido. CI exige al menos 95 % en cada `domain.py`.

3. **¿Por qué SQL a mano y no un ORM?**
   Las garantías dependen de sentencias exactas (`UPDATE … WHERE … RETURNING`, `ON CONFLICT`,
   `FOR UPDATE SKIP LOCKED`). Con SQLAlchemy Core y SQL explícito se ve exactamente qué ejecuta
   PostgreSQL.

4. **¿Cómo se comunica el frontend con la API sin problemas de cookies de terceros?**
   Next.js reescribe `/api/*` hacia la API. El navegador solo habla con su origen, así que la
   cookie de refresh es de primera parte, `HttpOnly`, y su path es `/api/v1/auth`
   ([ADR 0007](adr/0007-next-proxy-first-party-cookies.md)).

5. **¿Qué pasa cuando Render duerme la instancia?**
   La primera petición tarda hasta un minuto. El frontend mide `/api/health`: si pasan más de
   3 s muestra "Despertando el servidor…", reintenta y al volver refresca los datos. Los barridos
   de GitHub Actions también la despiertan, con reintentos largos.

**Concurrencia y datos**

6. **¿Por qué el UPDATE condicional evita el sobrecupo?**
   PostgreSQL toma el bloqueo de fila. Con READ COMMITTED, si la fila cambió mientras esperaba,
   vuelve a evaluar el `WHERE` con el valor confirmado. Solo pasan `capacity` incrementos y no hay
   ventana entre leer y escribir.

7. **¿Por qué no `SELECT … FOR UPDATE` y luego validar?**
   También es correcto, pero son dos viajes a la base y el bloqueo dura mientras corre la lógica
   de la aplicación. El UPDATE condicional hace todo en una sentencia.

8. **¿Por qué no SERIALIZABLE?**
   Cada conflicto se convierte en un error de serialización que hay que reintentar. Para un
   contador con un límite, el UPDATE condicional es más simple y no falla.

9. **¿Cómo te aseguras de que un crédito no pague dos clases?**
   El consumo es un UPDATE sobre el lote elegido con `FOR UPDATE` y `remaining > 0`. Dos
   reservas simultáneas se serializan sobre esa fila y la segunda ve `remaining = 0`. Lo prueba
   `test_one_credit_ten_sessions`.

10. **¿Por qué lotes además del libro?**
    El saldo solo no puede vencer créditos por paquete, y el libro solo obligaría a recalcular
    todo el historial. Los lotes guardan el estado vigente; el libro, la historia explicable.

11. **¿Qué es el invariante del libro y cómo se verifica?**
    El `remaining` de cada lote es igual a la suma de sus deltas, y el saldo es la suma de los
    lotes vigentes. Lo revisan `verify-ledger` (en CI, en E2E y tras la carga) y las pruebas de
    propiedades.

12. **¿Qué pasa si cancelo a tiempo pero el paquete de ese crédito ya venció?**
    No se devuelve: un crédito vencido no puede revivir. Se registra `refund_skipped_expired` y el
    cliente ve el motivo.

13. **¿Por qué la columna `seq` en el libro, la auditoría y las notificaciones?**
    Varias filas pueden tener el mismo `created_at` dentro de una transacción. `seq` (identity) da
    un orden total y determinista. Fue un bug real que encontraron las pruebas.

**Idempotencia**

14. **¿Por qué guardar la llave en la misma transacción que el efecto?**
    Si se guardara aparte, un fallo entre ambas escrituras dejaría el efecto sin llave (doble
    reserva al reintentar) o la llave sin efecto (reintento bloqueado). Juntas son atómicas.

15. **¿Qué pasa con dos peticiones simultáneas con la misma llave?**
    La segunda espera en el índice único hasta que la primera confirma; `ON CONFLICT DO NOTHING`
    no inserta, y luego lee y devuelve la respuesta guardada.

16. **¿Por qué se guardan también los errores de negocio?**
    Si la primera respuesta fue "clase llena", el reintento debe decir lo mismo y no reservar un
    cupo que se liberó después. El savepoint deshace el efecto y conserva la llave con el 409.

17. **¿Por qué la llave tiene estudio y usuario?**
    Para que la tabla tenga RLS como las demás y la llave de un usuario no choque con la de otro.
    Fue otro bug real: al principio la tabla no tenía `studio_id`.

**Outbox y jobs**

18. **¿Qué resuelve el patrón outbox?**
    El problema de la doble escritura: no se puede confirmar en la base y enviar a un sistema
    externo de forma atómica. El evento se escribe en la misma transacción y se entrega después,
    con reintentos.

19. **¿Qué hace `SKIP LOCKED`?**
    Las filas bloqueadas por otro consumidor se saltan en vez de esperar. Así varios dispatchers
    reparten la cola sin pisarse.

20. **¿Por qué el dispatcher corre dentro del proceso de la API?**
    El plan gratuito no permite un worker separado. Se despierta justo después de cada commit que
    emitió eventos y además revisa cada 5 s. Con varias instancias funcionaría igual gracias a
    `SKIP LOCKED`.

21. **¿Qué pasa si nadie corre el barrido de ofertas vencidas a tiempo?**
    Las lecturas aplican el plazo: una oferta con `offer_expires_at` pasado no se puede aceptar y no
    se muestra como vigente. El barrido solo pasa la oferta al siguiente y libera el cupo
    ([ADR 0008](adr/0008-github-cron-sweeps.md)).

22. **¿Por qué el cierre de la clase depende de si se tomó asistencia?**
    Para no castigar a los clientes cuando el coach olvida pasar lista. Si se tomó asistencia, los
    no marcados son inasistencias; si no, quedan como asistidos
    ([ADR 0009](adr/0009-closing-classes-by-attendance.md)).

**Seguridad y multi-tenant**

23. **¿Por qué FORCE ROW LEVEL SECURITY?**
    Sin `FORCE`, el dueño de la tabla se salta las políticas. Con `FORCE`, la protección no
    depende de que la API use el rol correcto, y la API además usa un rol que no es dueño.

24. **¿Por qué `set_config(…, true)` y no `SET`?**
    El `true` lo hace local a la transacción. Con un pool, un `SET` de sesión podría quedar en la
    conexión y la siguiente petición vería otro estudio.

25. **¿Cómo inicia sesión alguien si sin tenant no se ve nada?**
    Con `app_find_studio_by_slug`, una función `SECURITY DEFINER` con `search_path` fijo que solo
    devuelve el id del estudio. Luego se fija el tenant y se busca al usuario bajo RLS.

26. **¿Cómo pruebas el aislamiento de forma exhaustiva?**
    Se arman dos mundos con datos en todas las tablas y se recorre **cada ruta** de la API usando
    los ids del otro estudio: todas deben responder 404 o 403. También se comprueba cada tabla sin
    tenant.

27. **¿Cómo manejas los tokens?**
    - **Acceso:** JWT de 15 minutos, solo en memoria.
    - **Refresh:** opaco, guardado como hash, rota en cada uso; reusar uno ya rotado revoca toda la
      familia.
    - **Renovación:** el frontend renueva un minuto antes del vencimiento y tras un 401, en single
      flight.
    - **Abuso:** límite de 10 por minuto por IP en login, registro y refresh, más bloqueo tras 5
      contraseñas fallidas.

**Pruebas y entrega**

28. **¿Por qué PostgreSQL real en las pruebas?**
    Las garantías viven en el motor: bloqueos, `ON CONFLICT`, `SKIP LOCKED`, RLS. SQLite o los
    mocks no las tienen. Las pruebas usan la misma versión mayor que producción (18) y el mismo rol
    sin privilegios ([ADR 0010](adr/0010-real-postgres-in-tests.md)).

29. **¿Qué encontraron las pruebas que no habrías visto a mano?**
    - Orden no determinista del libro (se agregó `seq`).
    - Eventos del outbox no reclamables por desfase de relojes.
    - Llaves de idempotencia sin RLS.
    - Un email pegado con espacios que se rechazaba.
    - El diálogo que perdía la `Idempotency-Key` al reservar de forma optimista.

    Cada uno tiene su prueba de regresión.

30. **¿Cómo publicas versiones y verificas producción?**
    - **Versiones:** Conventional Commits, y release-please arma el changelog y la versión
      (0.1.0 → 0.2.0 → 0.3.0 → 1.0.0).
    - **Despliegue:** cada push a `main` lo despliega Render.
    - **Verificación:** `smoke-prod` espera a que `/health` reporte el commit nuevo y luego prueba
      la API y la web en producción.

## 4. Orden de lectura recomendado

1. [README](../README.md): el problema y los cinco retos.
2. [docs/architecture.md](architecture.md): diagramas de secuencia y modelo de datos.
3. `backend/app/core/db.py`: `UnitOfWork` y `set_config`. Todo lo demás se apoya en esto.
4. `backend/app/modules/bookings/service.py` (`book` y `cancel`) junto con
   `catalog/repository.py` y `credits/repository.py`: los retos 1 y 2 en acción.
5. `backend/app/core/idempotency.py` y `backend/app/core/outbox.py`: los retos 3 y 4.
6. `backend/migrations/versions/0002_rls_roles_functions.py`: el reto 5.
7. `backend/tests/concurrency/test_races.py` y `tests/isolation/`: las pruebas que lo demuestran.
8. Los ADR, en orden ([índice](adr/README.md)).
9. `frontend/src/lib/api.ts` y `frontend/src/components/client/session-dialog.tsx`: tokens,
   reintentos y reserva optimista.
10. [docs/load-test.md](load-test.md): los números bajo carga y cómo leerlos.
