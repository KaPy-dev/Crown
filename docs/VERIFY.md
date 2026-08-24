# Как проверить проект

Всё проверяется без ключей API, без GPU и без установки Python локально.
Нужны только Docker и Docker Compose.

Ориентировочное время: первая сборка 3–8 минут, дальше всё за пару минут.

---

## 0. Предварительно

```bash
docker --version          # 24+
docker compose version    # v2+
```

Если порты `8000`, `55432` или `56379` заняты — переопределите их:

```bash
API_PORT=8080 POSTGRES_PORT_HOST=55433 REDIS_PORT_HOST=56380 docker compose up -d --build
```

---

## 1. Поднять стек

```bash
docker compose up -d --build
```

Поднимаются четыре контейнера: `postgres` (pgvector), `redis`, `api`, `worker`.
Миграции Alembic применяются автоматически при старте `api`.

Первая сборка долгая: ставится torch (CPU) и в образ кладётся модель эмбеддингов,
чтобы дальше сервис работал офлайн.

Дождаться готовности:

```bash
docker compose ps
```

Ожидаемо: `api` — `healthy`, `postgres` — `healthy`, `redis` — `healthy`, `worker` — `running`.

---

## 2. Проверить готовность зависимостей

```bash
curl -s http://localhost:8000/health/ready | python3 -m json.tool
```

Ожидаемо `"ready": true` и четыре компонента: `postgres`, `pgvector`, `redis`, `llm:stub`.

Это отдельная от `/health` ручка: она реально ходит в БД, проверяет наличие расширения
`vector`, пингует Redis и опрашивает LLM-провайдер.

---

## 3. Загрузить документ

```bash
make seed
```

или вручную:

```bash
curl -X POST http://localhost:8000/documents \
  -F "file=@data/samples/procurement_regulation.md;type=text/markdown" \
  -F "title=Регламент закупочной деятельности"
```

Ответ `202`:

```json
{"document_id":"...","job_id":"...","status":"pending","duplicate":false,"chunk_count":0}
```

Индексация идёт в фоне. Через несколько секунд:

```bash
curl -s http://localhost:8000/documents | python3 -m json.tool
```

Ожидаемо `"status": "indexed"` и `"chunk_count": 23`.

Статус конкретной задачи:

```bash
curl -s http://localhost:8000/jobs/<job_id> | python3 -m json.tool
```

---

## 4. Посмотреть, как нарезан документ

```bash
curl -s "http://localhost:8000/documents/<document_id>?with_chunks=true" \
  | python3 -c "
import json,sys
d=json.load(sys.stdin)
for c in d['chunks'][:6]:
    print(f\"#{c['ord']:>2} {len(c['text']):>4} симв. | {c['heading_path']}\")
"
```

Главное, что здесь видно: `heading_path` у каждого фрагмента — полный путь
`Регламент → Раздел 5. Ответственность → 5.1. Пеня за просрочку`, а не просто «кусок №7».
Именно это отличает структурный чанкинг от нарезки по 500 символов.

---

## 5. Сравнить три режима поиска

Ручка `/search` возвращает найденное **без вызова LLM** — видно, что реально нашлось.

```bash
for m in vector fts hybrid; do
  echo "=== $m ==="
  curl -s -X POST http://localhost:8000/search \
    -H 'Content-Type: application/json' \
    -d "{\"question\":\"Какая пеня начисляется за просрочку исполнения обязательства?\",\"top_k\":3,\"mode\":\"$m\"}" \
    | python3 -c "
import json,sys
d=json.load(sys.stdin)
print('top_sim', round(d['top_similarity'],4), '| vec', d['vector_candidates'], 'fts', d['fts_candidates'], '|', d['elapsed_ms'], 'ms')
for h in d['hits']:
    print('  ', h['heading_path'][-60:])
"
done
```

Ожидаемо: во всех режимах первым идёт пункт 5.1; в `hybrid` у первого фрагмента заполнены
**оба** сигнала (`similarity` и `fts_score`) и оба ранга.

---

## 6. Получить ответ с цитатами

```bash
curl -s -X POST http://localhost:8000/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"Какая пеня начисляется за просрочку исполнения обязательства?"}' \
  | python3 -m json.tool
```

Ожидаемо:

- `"refused": false`;
- в `answer` — «…0,1 процента… не более 10 процентов…» и ссылка `[1]`;
- в `citations` — фрагмент с `heading_path`, ведущим на пункт 5.1;
- заполнены `retrieval_ms`, `generation_ms`, `total_ms`.

---

## 7. Проверить отказ вместо галлюцинации

Это ключевая проверка проекта.

```bash
curl -s -X POST http://localhost:8000/query \
  -H 'Content-Type: application/json' \
  -d '{"question":"Какая марка кофемашины закуплена для офиса компании?"}' \
  | python3 -m json.tool
```

Ожидаемо:

```json
{
  "answer": "В базе знаний нет ответа на этот вопрос.",
  "refused": true,
  "refusal_reason": "below_similarity_threshold",
  "citations": []
}
```

Обратите внимание: `generation_ms: 0` — LLM **не вызывалась вообще**, отсечка произошла
на пороге релевантности до обращения к модели.

---

## 8. Прогнать метрики

```bash
docker compose exec -T api python eval/run_eval.py --base-url http://localhost:8000 --skip-upload
```

(`--skip-upload` — если документ уже загружен на шаге 3; без флага скрипт загрузит его сам
и дождётся индексации.)

Ожидаемый результат:

```
| mode   | hit@1 | hit@3 | hit@5 | MRR  |
| vector | 1.0   | 1.0   | 1.0   | 1.0  |
| fts    | 0.8   | 1.0   | 1.0   | 0.9  |
| hybrid | 1.0   | 1.0   | 1.0   | 1.0  |

| answer rate (answerable)          | 1.0 |
| grounded rate (with citations)    | 1.0 |
| false answer rate (unanswerable)  | 0.0 |
```

Набор — 20 вопросов с ответом и 5 посторонних, `eval/questions.yaml`.
Честное чтение этих цифр — в README, раздел «Измеренное качество».

---

## 9. Проверить служебные сценарии

**Дедупликация** — повторная загрузка того же файла:

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8000/documents \
  -F "file=@data/samples/procurement_regulation.md;type=text/markdown"
```

Ожидаемо `200` (не `202`) и `"duplicate": true` в теле — второй документ не создаётся,
индексация не перезапускается.

**Неподдерживаемый формат:**

```bash
echo test > /tmp/f.xyz
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost:8000/documents -F "file=@/tmp/f.xyz"
```

Ожидаемо `415`.

**Каскадное удаление:**

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X DELETE http://localhost:8000/documents/<document_id>
```

Ожидаемо `204`; фрагменты и файл на диске удаляются вместе с документом.

---

## 10. Заглянуть в базу

```bash
make psql
```

```sql
\d chunks

SELECT count(*) FROM chunks;

SELECT ord, left(heading_path, 60) AS path, length(text) AS chars
FROM chunks ORDER BY ord LIMIT 5;

SELECT question, refused, refusal_reason, round(top_similarity::numeric, 4) AS sim,
       retrieval_ms, generation_ms
FROM query_log ORDER BY created_at DESC LIMIT 10;
```

В `\d chunks` видно то, о чём написано в документации: `embedding vector(384)`,
генерируемая колонка `tsv`, индексы `hnsw` и `gin`.

Таблица `query_log` показывает историю запросов вместе с причинами отказов — по ней видно,
на каком именно барьере остановился каждый вопрос.

---

## 11. Линтеры, типы и тесты

```bash
make check
```

Цель поднимает одноразовый контейнер из того же образа, ставит в него dev-инструменты
и прогоняет `ruff`, `black --check`, `mypy` и unit-тесты по смонтированному репозиторию.
Рабочий стек при этом не трогается.

Ожидаемо: `ruff` и `black` без замечаний, `mypy` — `Success: no issues found in 54 source files`,
`pytest` — `19 passed`.

То же самое выполняет GitHub Actions на каждый push, плюс отдельной job'ой собирает
Docker-образ.

---

## 12. Опционально: настоящая LLM вместо заглушки

По умолчанию `LLM_PROVIDER=stub` — экстрактивная заглушка, чтобы сервис проверялся без ключей
и без 5 ГБ весов. Ретривал при этом полностью настоящий.

Локальная модель через Ollama:

```bash
make llm-up      # поднять контейнер ollama (профиль llm)
make llm-pull    # скачать qwen2.5:7b-instruct (~4.7 ГБ)
LLM_PROVIDER=ollama docker compose up -d api
```

Через OpenAI:

```bash
OPENAI_API_KEY=sk-... LLM_PROVIDER=openai LLM_MODEL=gpt-4o-mini docker compose up -d api
```

После переключения повторите шаги 6 и 7 — формат ответа и логика отказа те же,
меняется только качество формулировок.

---

## 13. Убрать за собой

```bash
make clean      # docker compose down -v — контейнеры и все volume
```

---

## Если что-то пошло не так

| симптом | причина и что делать |
|---|---|
| `port is already allocated` | занят `8000`/`55432`/`56379` — задайте `API_PORT`, `POSTGRES_PORT_HOST`, `REDIS_PORT_HOST` |
| документ навсегда в `pending` | не поднялся `worker`: `docker compose logs worker`; как обходной путь — `INGEST_MODE=sync` |
| `status: failed` у документа | причина в поле `error` и в `GET /jobs/{id}`; для PDF чаще всего — скан без текстового слоя |
| `Permission denied: /data/raw/...` | SELinux не перемаркировал volume; в compose для этого стоит `:z` на `raw_storage` |
| первый запрос ~9 секунд | прогрев модели не отработал; проверьте `docker compose logs api` на `app.startup` |
