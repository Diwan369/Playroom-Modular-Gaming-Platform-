# Database setup

PLAYROOM supports SQLite and MySQL. It connects to **one database at a time**;
SQLite is the default, and MySQL is an opt-in alternative. Switching the
configured backend does not copy or synchronize data between databases.

## SQLite (default)

From the project directory, install the unified dependencies and apply
migrations:

```powershell
VirtualENV\Scripts\python.exe -m pip install -r requirements.txt
VirtualENV\Scripts\python.exe manage.py migrate
VirtualENV\Scripts\python.exe manage.py runserver
```

When no `DJANGO_DATABASE_ENGINE` is set, Django uses `db.sqlite3` in the
project directory. Django creates the database when migrations are applied.
Back up this file before making changes to a database or switching backends.

## Optional MySQL

Use MySQL 8.4 or later (or MariaDB 10.11 or later). Create a database and a
dedicated application user, then grant that user access only to the project
database. For example:

```sql
CREATE DATABASE playroom CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'playroom_app'@'127.0.0.1' IDENTIFIED BY 'set-a-private-password';
GRANT ALL PRIVILEGES ON playroom.* TO 'playroom_app'@'127.0.0.1';
```

Copy `.env.example` to `.env` if you have not already, then set the MySQL
settings in `.env`:

```dotenv
DJANGO_DATABASE_ENGINE=mysql
DJANGO_DATABASE_NAME=playroom
DJANGO_DATABASE_USER=playroom_app
DJANGO_DATABASE_PASSWORD=your-private-database-password
DJANGO_DATABASE_HOST=127.0.0.1
DJANGO_DATABASE_PORT=3306
```

The unified `requirements.txt` includes the MySQL driver. Apply migrations and
start the app:

```powershell
VirtualENV\Scripts\python.exe manage.py check
VirtualENV\Scripts\python.exe manage.py migrate
VirtualENV\Scripts\python.exe manage.py runserver
```

To return to SQLite, set `DJANGO_DATABASE_ENGINE=sqlite3` or remove that
setting from `.env`, then run migrations against SQLite if needed. The SQLite
and MySQL databases have separate data; Django does not transfer it when you
switch.

## Production

Set `DJANGO_DEBUG=False`, a private `DJANGO_SECRET_KEY`, and
`DJANGO_ALLOWED_HOSTS` for the deployment. Configure email and HTTPS settings
as needed. Keep `.env`, database files, and backups out of source control.
