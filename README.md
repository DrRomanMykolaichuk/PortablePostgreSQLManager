# Portable PostgreSQL Manager

Бібліотека Python і утиліта `portable-pg` запускають окремий PostgreSQL 17 для локального проєкту. Кластер слухає тільки IPv4 loopback. Кожен каталог має свої облікові дані, порт і файли. Для роботи достатньо Python 3.12 та доступу до пакетів під час встановлення. Docker, служба PostgreSQL, MCP і модель ШІ не потрібні.

[Інтеграція в інші проєкти](docs/INTEGRATION-UK.md) · [Приклад Python](examples/research.py) · [FastAPI](examples/fastapi_app.py) · [Адаптер PostgresMCP](examples/postgresmcp_runtime.py)

## Перший запуск у VS Code

Відкрийте корінь репозиторію. На Windows потрібен `py -3.12`, на Ubuntu — `python3.12` із venv. Запускайте від звичайного користувача. Вибирайте **Terminal → Run Task…**.

| Пункт | Результат |
|---|---|
| 01 Prepare | Створює .venv і встановлює пакет разом із PostgreSQL 17.11. Під час першого запуску решта завдань також виконує підготовку. |
| 02 Start | Ініціалізує або запускає кластер. Виводить порт і версію. |
| 03 Demo | Додає синтетичні оцінки A і B до research, читає їх під роллю reader. Якщо кластер був вимкнений, після прикладу зупиняє його. |
| 04 Status | Показує стан, порт та назви баз запущеного кластера. |
| 05 Stop | Зупиняє кластер зі збереженням даних. |
| 06 Test | Встановлює тестові залежності й перевіряє пакет у тимчасових каталогах. |

Для першої перевірки виконайте **02 → 03 → 04 → 05**. Очікувані синтетичні значення для нового проєкту — 22.0 і 7.8. У стані running перелік містить research. Після 05 стан stopped.

## Встановлення з вихідного коду

У віртуальному середовищі з кореня цього репозиторію виконайте

```bash
python -m pip install ".[bundled]"
portable-pg start
portable-pg create research
portable-pg status
portable-pg backup research research-v1.dump
portable-pg restore research_copy research-v1.dump
portable-pg stop
```

Альтернатива команді `portable-pg` — `python -m portable_pg`. Аргументи `--home` та `--port` ставте перед командою. Якщо пакет уже встановлений без додатка bundled, передайте каталог PostgreSQL 17 через `PORTABLE_PG_BIN` або `Manager(bin_dir=...)`. Сумісність готових бінарних файлів залежить від операційної системи та архітектури. Для Linux перевірте доступність libxml2.so.2.

## API

```python
from pathlib import Path
from portable_pg import Manager

pg = Manager(Path.cwd() / ".portable-pg")
pg.start()
try:
    pg.create("research")
    with pg.connect("research", "reader") as conn:
        print(conn.execute("SELECT current_database(), current_user").fetchone())
finally:
    pg.stop()
```

| Метод | Дія |
|---|---|
| `start()` | Повертає менеджер. Підбирає вільний порт під час першого запуску та запам’ятовує його. |
| `status()` | Повертає словник без паролів. Можливі стани uninitialized, running, stopped. |
| `create(name)` | Створює базу або оновлює права reader на наявній базі застосунку. |
| `connect(name, role)` | Відкриває з’єднання psycopg під app або reader. За замовчуванням app. |
| `parameters(name, role)` | Дає kwargs з паролем для драйвера. Не виводьте цей словник. |
| `backup(name, path)` | Створює архів pg_dump у форматі custom. Не замінює наявний файл. |
| `restore(path, name)` | Імпортує довірений архів у нову базу без старих власників і ACL. |
| `stop()` | Завершує активні з’єднання цього кластера через pg_ctl fast. Повертає False, якщо він уже зупинений. |

## Межі застосування

- Дані зберігаються у `.portable-pg/data`, журнал — у `.portable-pg/postgres.log`. Файл `cluster.json` містить локальні паролі відкритим текстом. Каталог має бути приватним. Не синхронізуйте його через Git чи хмарні диски.
- Один Manager відповідає одному довіреному проєкту. Усі бази одного кластера поділяють ролі app і reader. Для різних груп використовуйте окремі каталоги та облікові записи ОС. Процес має права поточного користувача ОС.
- Бібліотека працює з локальним сервером. Віддалений доступ, реплікація, автоматичне оновлення PostgreSQL і відновлення на момент часу поза межами цієї версії.
- Для перенесення між комп’ютерами використовуйте dump і restore. Не копіюйте запущений кластер. Перед вилученням середовища Python зупиніть сервер.
- Модуль виділено з [PostgresMCP](https://github.com/DrRomanMykolaichuk/PostgresMCP/tree/1d8ee66852719b2226957207952908fdb5dab79c). Повторно використано схему запуску initdb/pg_ctl та підготовку прав на Windows. Логіка MCP, навчальні дані й ролі pm_* залишаються в застосунку.
