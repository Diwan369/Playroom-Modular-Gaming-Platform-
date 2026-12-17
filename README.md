# Playroom

Playroom is a Django gaming platform for familiar classics and Nepali games.
Choose an avatar, play, and keep track of your matches, stats, and PlayCoins.

**Python 3.12+ · Django 6.1.4 · SQLite by default · MySQL optional**

## Games

- Tic-Tac-Toe
- Rock Paper Scissors
- Math Battle
- Sudoku
- Bagh-Chal
- Dandibiyo
- Bhurunge

The site also includes player profiles, match history, leaderboards, and
tournaments.

## Run locally

You’ll need Python 3.12 or newer. In Windows PowerShell, run these commands
from the project folder:

```powershell
py -m venv VirtualENV
.\VirtualENV\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env` and replace the example `DJANGO_SECRET_KEY` with a private value.
SQLite is used by default, so no database settings are needed for local
development. Create the database tables and start the server:

```powershell
python manage.py migrate
python manage.py runserver
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) in your browser.

## Admin access

Admin access is optional. To create an administrator account:

```powershell
python manage.py createsuperuser
```

Sign in at [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/).
As a superuser, you can add another admin by creating or editing a user,
enabling **Staff status**, and assigning only the permissions they need.
Reserve **Superuser status** for trusted full administrators.

## Databases

Playroom uses one database at a time. SQLite is the default and is created as
`db.sqlite3` in the project folder when you run migrations. MySQL is available
as an alternative. Both use the unified `requirements.txt`.

### Configure MySQL

Use MySQL 8.4 or newer, or MariaDB 10.11 or newer. Create a database and a
dedicated user on your database server. For example:

```sql
CREATE DATABASE playroom CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'playroom_app'@'127.0.0.1' IDENTIFIED BY 'set-a-private-password';
GRANT ALL PRIVILEGES ON playroom.* TO 'playroom_app'@'127.0.0.1';
```

Add your connection details to `.env`:

```dotenv
DJANGO_DATABASE_ENGINE=mysql
DJANGO_DATABASE_NAME=playroom
DJANGO_DATABASE_USER=playroom_app
DJANGO_DATABASE_PASSWORD=your-private-database-password
DJANGO_DATABASE_HOST=127.0.0.1
DJANGO_DATABASE_PORT=3306
```

Then run `python manage.py migrate`. To return to SQLite, remove
`DJANGO_DATABASE_ENGINE` or set it to `sqlite3`. Switching databases does not
copy data between them. See [Database setup](DATABASE_SETUP.md) for more
details.

## Useful commands

Check the project configuration and run the test suite:

```powershell
python manage.py check
python manage.py test
```

After changing a model, create and apply its migration:

```powershell
python manage.py makemigrations
python manage.py migrate
```

Check for model changes that still need a migration:

```powershell
python manage.py makemigrations --check --dry-run
```

## Project folders

- `accounts/` - registration, profiles, avatars, dashboard, and match history
- `games/` - game catalog, gameplay, match records, and tournaments
- `leaderboard/` - player rankings
- `wallet/` - PlayCoins and transactions
- `config/` - Django settings and project URLs
- `templates/` - HTML templates
- `static/` - CSS, JavaScript, and images
- `media/` - user uploads during local development

## Before deploying

- Set `DJANGO_DEBUG=False`, a private `DJANGO_SECRET_KEY`, and
  `DJANGO_ALLOWED_HOSTS`.
- Configure HTTPS and SMTP if the site needs to send password-reset emails.
  SMTP settings are listed in `.env.example`.
- Keep `.env` and database passwords out of source control.
- Back up the database and uploaded media if you need to keep them.

Local environment files, databases, the virtual environment, and uploaded
media are excluded from Git.
