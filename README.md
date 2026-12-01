# Student Performance Analysis

A Django web application to manage students, teachers, subjects, marks and attendance, and to analyse academic performance. Built as a combined **DBMS + Full Stack Web Development** project.

> All data in this project is synthetic / fictional.

## Features

- Login / logout with **three roles**: Admin, Teacher, Student (server-side access control)
- **Admin**: full CRUD for departments, teachers, students, subjects, enrollments, marks and attendance; dashboard with department summary, top performers and students needing attention
- **Teacher**: view own subjects, enter marks (Internal / Midterm / Final) and daily attendance
- **Student**: view own marks, grade, pass/fail result and attendance (warning below 75%)
- **AJAX (Fetch API)**: live student search and live roll number / email availability check
- Validation with ModelForms, CSRF protection, flash messages, responsive layout

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python, Django 6.1 (views, templates, ModelForms, ORM) |
| Database | SQLite (`db.sqlite3`) |
| SQL practice | DB Browser for SQLite |
| Deployment support | WhiteNoise, Gunicorn |

## Database design

7 application tables: `Department`, `Teacher`, `Student`, `Subject`, `Enrollment`, `Mark`, `Attendance`.

- One-to-many: Department → Student / Teacher / Subject, Teacher → Subject, Enrollment → Mark / Attendance
- Many-to-many: Student ↔ Subject through the junction table `Enrollment`
- Constraints: PRIMARY KEY, FOREIGN KEY, UNIQUE, NOT NULL, DEFAULT, and CHECK (semester 1–8, credits 1–6, 0 ≤ marks ≤ max marks)

See the project report for the ER diagram, relational schema and normalization (1NF–3NF).

## Project structure

```
config/          Django settings and root URLs
performance/     App: models, forms, views, crud, utils, migrations, tests
templates/       HTML templates (admin_panel, teacher, student, accounts, includes)
static/          CSS and JavaScript
seed_sample_data.py   Optional script to load fictional sample data
db.sqlite3       SQLite database
manage.py
```

## Setup (Windows)

```powershell
git clone https://github.com/bopishabkrishna/Student-Performance-Analysis.git
cd Student-Performance-Analysis
python -m venv env_student
.\env_student\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000/

On macOS / Linux use `source env_student/bin/activate` instead of the activate script.

### Create an admin

```bash
python manage.py createsuperuser
```

### Optional: load sample data into an empty database

```bash
python seed_sample_data.py
```

## Sample logins

The included `db.sqlite3` already has sample users. Sample users created by the seed script use the password `Test@1234`.

| Role | Username example |
|---|---|
| Admin | the superuser you create (`createsuperuser`) |
| Teacher | `ananya.rao` |
| Student | `cse2024001` |

Change these passwords before any public deployment.

## Run tests

```bash
python manage.py test performance
```

## Deployment

Prepared for Gunicorn + WhiteNoise. Set environment variables:

```
DJANGO_SECRET_KEY=<strong-random-key>
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=<your-domain>
```

Then run `python manage.py collectstatic` and start with `gunicorn config.wsgi`.

Live demo: _add your deployed link here (if any)_

## Author

Bopisha B Krishna – 2648017 – Christ Deemed To Be University 
