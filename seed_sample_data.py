"""Fills db.sqlite3 with fictional sample data (run once, from the project folder):
    python seed_sample_data.py
Skips itself if departments already exist. Sample login password: Test@1234
"""
import sqlite3, random, hashlib, base64, os, datetime as dt

random.seed(42)
con = sqlite3.connect("db.sqlite3")
con.execute("PRAGMA foreign_keys = ON")
cur = con.cursor()
if cur.execute("select count(*) from performance_department").fetchone()[0]:
    raise SystemExit("Data already present - nothing to do.")

def pw(p="Test@1234", it=1000000):
    salt = base64.b64encode(os.urandom(9)).decode()[:12]
    h = base64.b64encode(hashlib.pbkdf2_hmac("sha256", p.encode(), salt.encode(), it)).decode()
    return f"pbkdf2_sha256${it}${salt}${h}"

now = dt.datetime(2026, 11, 26, 9, 0).strftime("%Y-%m-%d %H:%M:%S")
def user(username, first, last, email):
    cur.execute("insert into auth_user(password,is_superuser,username,last_name,email,is_staff,is_active,date_joined,first_name)"
                " values(?,?,?,?,?,?,?,?,?)", (pw(), 0, username, last, email, 0, 1, now, first))
    return cur.lastrowid

depts = [("Computer Science", "CSE"), ("Electronics and Communication", "ECE"), ("Mechanical Engineering", "MECH")]
dept_id = {}
for n, c in depts:
    cur.execute("insert into performance_department(name,code) values(?,?)", (n, c)); dept_id[c] = cur.lastrowid

teachers = {  # code: [(first,last), ...]
    "CSE": [("Ananya", "Rao"), ("Rohit", "Menon")],
    "ECE": [("Kavita", "Nair"), ("Suresh", "Iyer")],
    "MECH": [("Vikram", "Shetty"), ("Meera", "Kulkarni")],
}
teacher_id = {}
n = 1
for c, lst in teachers.items():
    for f, l in lst:
        u = user(f"{f.lower()}.{l.lower()}", f, l, f"{f.lower()}.{l.lower()}@sample-college.edu")
        cur.execute("insert into performance_teacher(user_id,employee_id,department_id) values(?,?,?)",
                    (u, f"EMP{n:03d}", dept_id[c]))
        teacher_id[(c, f)] = cur.lastrowid; n += 1

subjects = {
    "CSE": [("CS301", "Data Structures", 4), ("CS302", "Database Management Systems", 4),
            ("CS303", "Operating Systems", 3), ("CS304", "Web Development with Django", 3)],
    "ECE": [("EC301", "Digital Electronics", 4), ("EC302", "Signals and Systems", 4),
            ("EC303", "Analog Circuits", 3), ("EC304", "Microprocessors", 3)],
    "MECH": [("ME301", "Thermodynamics", 4), ("ME302", "Fluid Mechanics", 4),
             ("ME303", "Strength of Materials", 3), ("ME304", "Manufacturing Processes", 3)],
}
subj_ids = {c: [] for c in subjects}
for c, lst in subjects.items():
    tl = [teacher_id[(c, f)] for f, _ in teachers[c]]
    for i, (code, name, cr) in enumerate(lst):
        cur.execute("insert into performance_subject(code,name,credits,semester,department_id,teacher_id) values(?,?,?,?,?,?)",
                    (code, name, cr, 3, dept_id[c], tl[i % 2]))
        subj_ids[c].append(cur.lastrowid)

students = {
    "CSE": ["Aarav Sharma", "Diya Patel", "Ishaan Gupta", "Sneha Reddy", "Karan Mehta"],
    "ECE": ["Priya Nambiar", "Arjun Verma", "Neha Joshi", "Rahul Bhat", "Tanvi Desai"],
    "MECH": ["Aditya Kumar", "Pooja Singh", "Manish Yadav", "Divya Pillai", "Harsh Agarwal"],
}
dates, d = [], dt.date(2026, 10, 1)
while len(dates) < 12:
    if d.weekday() < 5: dates.append(d)
    d += dt.timedelta(days=1)

counts = dict(student=0, enrollment=0, mark=0, attendance=0)
for c, names in students.items():
    for i, full in enumerate(names, 1):
        f, l = full.split()
        roll = f"{c}2024{i:03d}"
        email = f"{f.lower()}.{l.lower()}@sample-college.edu"
        u = user(roll.lower(), f, l, email)
        cur.execute("insert into performance_student(user_id,roll_no,student_name,email,department_id,semester,status,admission_date)"
                    " values(?,?,?,?,?,?,?,?)", (u, roll, full, email, dept_id[c], 3, "Active", "2024-08-01"))
        sid = cur.lastrowid; counts["student"] += 1
        ability = random.uniform(55, 92)
        for sub in subj_ids[c]:
            cur.execute("insert into performance_enrollment(student_id,subject_id,academic_year) values(?,?,?)", (sid, sub, "2026-27"))
            eid = cur.lastrowid; counts["enrollment"] += 1
            for ex in ("Internal", "Midterm", "Final"):
                m = round(min(100, max(30, random.gauss(ability, 8))), 2)
                cur.execute("insert into performance_mark(enrollment_id,exam_type,marks_obtained,max_marks) values(?,?,?,?)", (eid, ex, m, 100))
                counts["mark"] += 1
            p_present = random.uniform(0.7, 0.97)
            for day in dates:
                r = random.random()
                st = "P" if r < p_present else ("L" if r < p_present + 0.04 else "A")
                cur.execute("insert into performance_attendance(enrollment_id,date,status) values(?,?,?)", (eid, day.isoformat(), st))
                counts["attendance"] += 1
con.commit()
print("Done:", counts, "| FK violations:", cur.execute("pragma foreign_key_check").fetchall())
