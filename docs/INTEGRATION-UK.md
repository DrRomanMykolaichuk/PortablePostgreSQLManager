# Інтеграція Portable PostgreSQL Manager 0.1.0

## 1. Підключити залежність

У VS Code виберіть Git: Clone для https://github.com/DrRomanMykolaichuk/PortablePostgreSQLManager.git і розмістіть репозиторій поруч із вашим проєктом. У середовищі Python 3.12 цільового проєкту виконайте з його кореня

```bash
python -m pip install "../PortablePostgreSQLManager[bundled]"
```

Для командної роботи додайте в requirements.txt такий рядок, замінивши COMMIT_SHA на повний SHA перевіреного коміту з GitHub. Потрібні Git і доступ до репозиторію.

```text
portable-postgresql-manager[bundled] @ git+https://github.com/DrRomanMykolaichuk/PortablePostgreSQLManager.git@COMMIT_SHA
```

Власний wheel містить код Python. Для встановлення з wheel також вибирайте додаток bundled або вкажіть bin_dir із перевіреним комплектом програм PostgreSQL 17. Пакет менеджера не потребує публікації на PyPI.

## 2. Окремий кластер проєкту

Додайте .portable-pg/ і *.dump у .gitignore до першого запуску. Оберіть приватний каталог поза синхронізацією. Приклад для файлу db.py у корені проєкту

```python
from pathlib import Path
from portable_pg import Manager

pg = Manager(Path(__file__).resolve().parent / ".portable-pg", port=0)

if __name__ == "__main__":
    pg.start().create("experiments")
    with pg.connect("experiments") as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS runs (id bigint PRIMARY KEY)")
        conn.execute("INSERT INTO runs VALUES (1) ON CONFLICT DO NOTHING")
    with pg.connect("experiments", "reader") as conn:
        print(conn.execute("SELECT count(*) FROM runs").fetchone())
```

Запустіть python db.py. У новій базі очікуйте (1,). Сервер залишається запущеним. У Jupyter з кореня проєкту імпортуйте `from db import pg` та виконайте блок читання. Для psycopg можна передати `**pg.parameters("experiments", "reader")`. Не друкуйте словник із паролем. Давайте агенту окреме підключення reader, обмежуйте запити на рівні застосунку.

Порт 0 означає автоматичний вибір під час створення. Для фіксованого порту задайте, наприклад, 55439 при першому запуску. Якщо порт зайнято, перевірте власника процесу. Для незалежної роботи виберіть інший каталог і вільний порт. Усі клієнти одного проєкту мають використовувати той самий шлях. Запуском і зупинкою керує один процес поза обробниками HTTP.

## 3. FastAPI

У корені PortablePostgreSQLManager із встановленим пакетом виконайте

```bash
python -m pip install fastapi uvicorn
portable-pg start
python -m examples.research
python -m uvicorn examples.fastapi_app:app --host 127.0.0.1
```

Відкрийте [результат](http://127.0.0.1:8000/scores). Для нового кластера очікуйте дві групи A і B зі значеннями 22.0 і 7.8. Завершіть Uvicorn через Ctrl+C, потім виконайте portable-pg stop. У власному API імпортуйте pg із db.py і замініть приклад запиту.

| Проєкт | Де використовувати |
|---|---|
| ContentCreator | Серверна частина для каталогу матеріалів. Статичні GitHub Pages не запускають Python. |
| KG_Project | Зберігати вузли та зв’язки під app, робити аналітичні вибірки під reader. |
| AI-Balance-Lab | Окремий каталог для кожної незалежної лабораторії. |
| RL / SDNS | Зберігати параметри запуску, seed і метрики. Для паралельних експериментів запускайте сервер один раз до старту воркерів. |

## 4. PostgresMCP зі збереженням навчальних ролей

[Перевірена редакція PostgresMCP](https://github.com/DrRomanMykolaichuk/PostgresMCP/tree/1d8ee66852719b2226957207952908fdb5dab79c). Спочатку перевірте на тимчасовому каталозі. Перед зміною робочого середовища зробіть резервну копію штатними засобами PostgreSQL і зупиніть навчальний сервер.

1. Встановіть залежність у середовищі самого PostgresMCP. Скопіюйте [postgresmcp_runtime.py](../examples/postgresmcp_runtime.py) поруч із manage.py.
2. Додайте `from postgresmcp_runtime import start_local, stop_local`. У локальній гілці start(cfg) замініть ініціалізацію і запуск процесу на `start_local(cfg, HOME)`. Збережіть наступний виклик `bootstrap(cfg)` один раз для створення ролей і баз.
3. У локальній гілці зупинки викликайте `stop_local(cfg, HOME)`. Залиште чинні configure, db.json, перевірки прав, Docker і зовнішні профілі. Для власних бінарних файлів використовуйте PGMCP_BIN. Не застосовуйте Manager до каталогу наявного PostgresMCP, оскільки він має власний формат паролів і ролей.
4. Перевірте чотири ролі після повторного запуску. Вебсервер запускається окремо. Адаптер не змінює права на зовнішніх серверах.

Для перевірки без редагування PostgresMCP у PowerShell з кореня менеджера, коли обидва репозиторії лежать поруч і залежності обох доступні в активному середовищі, виконайте

```powershell
$env:PYTHONPATH = "$PWD;$PWD\..\PostgresMCP"
python tests/check_postgresmcp.py
```

У Linux використовуйте `PYTHONPATH="$PWD:$PWD/../PostgresMCP" python tests/check_postgresmcp.py`. Скрипт створює тимчасовий PGMCP_HOME, перевіряє запуск із bootstrap та незмінність db.json після перезапуску і прибирає тестовий каталог.

## 5. Резервна копія та контроль відновлення

Після прикладу db.py виконайте в корені цільового проєкту

```bash
portable-pg backup experiments experiments-v1.dump
portable-pg restore experiments_copy experiments-v1.dump
portable-pg status
```

У прикладі читання замініть experiments на experiments_copy і звірте кількість рядків. Зупиніть кластер командою `portable-pg stop`. Використовуйте нові назви архіву та бази для кожної перевірки. Відновлюйте лише довірені архіви. Архів однієї бази не замінює копію всіх ролей і налаштувань сервера. Зберігайте його поза Git із обмеженим доступом.
