from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import (Attendance, Department, Enrollment, Mark, Student, Subject,
                     Teacher)

PW = "Str0ng-pass-91"


class CrudBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cse = Department.objects.create(name="Computer Science", code="CSE")
        cls.ece = Department.objects.create(name="Electronics", code="ECE")
        cls.empty_dept = Department.objects.create(name="Civil", code="CIV")
        cls.t_user = User.objects.create_user("tina", password=PW, first_name="Tina", last_name="Teach")
        cls.teacher = Teacher.objects.create(user=cls.t_user, employee_id="E1", department=cls.cse)
        cls.s_user = User.objects.create_user("sam", password=PW, first_name="Sam", last_name="Stud")
        cls.student = Student.objects.create(user=cls.s_user, roll_no="R1", student_name="Sam Stud",
                                             email="sam@x.edu", department=cls.cse, semester=3)
        cls.student2 = Student.objects.create(roll_no="R2", student_name="Zed Two", department=cls.cse,
                                              semester=3)
        cls.subject = Subject.objects.create(code="CS1", name="DBMS", semester=3, department=cls.cse,
                                             teacher=cls.teacher)
        cls.enr = Enrollment.objects.create(student=cls.student, subject=cls.subject)
        User.objects.create_superuser("boss", password=PW)

    def as_admin(self):
        self.assertTrue(self.client.login(username="boss", password=PW))


class AccessTests(CrudBase):
    KINDS = ["departments", "teachers", "students", "subjects", "enrollments", "marks", "attendance"]
    URLS = ([reverse("manage_list", args=[k]) for k in KINDS]
            + [reverse("manage_add", args=[k]) for k in KINDS])

    def test_anonymous_goes_to_login(self):
        for url in self.URLS:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 302, url)
            self.assertIn("/login/", r["Location"])

    def test_teacher_and_student_are_refused(self):
        for user in ("tina", "sam"):
            self.client.login(username=user, password=PW)
            for url in self.URLS:
                r = self.client.get(url)
                self.assertEqual(r.status_code, 302, f"{user} {url}")
                self.assertNotIn("/login/", r["Location"])
            # POSTing is refused too
            r = self.client.post(reverse("manage_delete", args=["students", self.student2.pk]))
            self.assertEqual(r.status_code, 302)
            self.assertTrue(Student.objects.filter(pk=self.student2.pk).exists())

    def test_admin_can_open_every_page(self):
        self.as_admin()
        for url in self.URLS:
            self.assertEqual(self.client.get(url).status_code, 200, url)


class DepartmentCrud(CrudBase):
    def test_full_cycle(self):
        self.as_admin()
        r = self.client.post(reverse("manage_add", args=["departments"]), {"name": " Physics ", "code": "phy"}, follow=True)
        self.assertContains(r, "was added")
        d = Department.objects.get(code="PHY")
        self.assertEqual(d.name, "Physics")
        self.assertContains(self.client.get(reverse("manage_detail", args=["departments", d.pk])), "Physics")
        r = self.client.post(reverse("manage_edit", args=["departments", d.pk]), {"name": "Applied Physics", "code": "PHY"}, follow=True)
        self.assertContains(r, "was updated")
        d.refresh_from_db(); self.assertEqual(d.name, "Applied Physics")
        r = self.client.post(reverse("manage_delete", args=["departments", d.pk]), follow=True)
        self.assertContains(r, "was deleted")
        self.assertFalse(Department.objects.filter(pk=d.pk).exists())

    def test_duplicate_code_rejected(self):
        self.as_admin()
        r = self.client.post(reverse("manage_add", args=["departments"]), {"name": "Other", "code": "cse"})
        self.assertContains(r, "already exists")
        self.assertContains(r, "Nothing was saved")

    def test_delete_blocked_when_in_use(self):
        self.as_admin()
        r = self.client.get(reverse("manage_delete", args=["departments", self.cse.pk]))
        self.assertContains(r, "cannot be deleted while it still has")
        r = self.client.post(reverse("manage_delete", args=["departments", self.cse.pk]), follow=True)
        self.assertContains(r, "cannot be deleted")
        self.assertTrue(Department.objects.filter(pk=self.cse.pk).exists())


class TeacherCrud(CrudBase):
    def data(self, **kw):
        d = {"first_name": "Nora", "last_name": "Nair", "username": "nora.nair", "email": "nora@x.edu",
             "employee_id": "E9", "department": self.ece.pk, "password": PW}
        d.update(kw); return d

    def test_create_makes_login_that_works(self):
        self.as_admin()
        r = self.client.post(reverse("manage_add", args=["teachers"]), self.data(), follow=True)
        self.assertContains(r, "was added")
        t = Teacher.objects.get(employee_id="E9")
        self.assertEqual(t.user.get_full_name(), "Nora Nair")
        self.assertFalse(t.user.is_staff)
        self.client.logout()
        self.assertTrue(self.client.login(username="nora.nair", password=PW))
        self.assertEqual(self.client.get(reverse("teacher_dashboard")).status_code, 200)

    def test_validation(self):
        self.as_admin()
        r = self.client.post(reverse("manage_add", args=["teachers"]), self.data(username="tina"))
        self.assertContains(r, "already taken")
        r = self.client.post(reverse("manage_add", args=["teachers"]), self.data(password=""))
        self.assertContains(r, "Set a password")
        r = self.client.post(reverse("manage_add", args=["teachers"]), self.data(password="123"))
        self.assertContains(r, "too short")
        r = self.client.post(reverse("manage_add", args=["teachers"]), self.data(employee_id="E1"))
        self.assertContains(r, "already exists")
        self.assertEqual(Teacher.objects.count(), 1)

    def test_update_keeps_password_when_blank(self):
        self.as_admin()
        r = self.client.post(reverse("manage_edit", args=["teachers", self.teacher.pk]), {
            "first_name": "Tina", "last_name": "Renamed", "username": "tina", "email": "",
            "employee_id": "E1", "department": self.cse.pk, "password": ""}, follow=True)
        self.assertContains(r, "was updated")
        self.t_user.refresh_from_db()
        self.assertEqual(self.t_user.last_name, "Renamed")
        self.assertTrue(self.t_user.check_password(PW))
        self.client.post(reverse("manage_edit", args=["teachers", self.teacher.pk]), {
            "first_name": "Tina", "last_name": "Renamed", "username": "tina", "email": "",
            "employee_id": "E1", "department": self.cse.pk, "password": "Another-pass-44"})
        self.t_user.refresh_from_db()
        self.assertTrue(self.t_user.check_password("Another-pass-44"))

    def test_delete_removes_login_and_unassigns_subjects(self):
        self.as_admin()
        self.assertContains(self.client.get(reverse("manage_delete", args=["teachers", self.teacher.pk])), "unassigned")
        self.client.post(reverse("manage_delete", args=["teachers", self.teacher.pk]))
        self.assertFalse(Teacher.objects.filter(pk=self.teacher.pk).exists())
        self.assertFalse(User.objects.filter(username="tina").exists())
        self.subject.refresh_from_db()
        self.assertIsNone(self.subject.teacher)


class StudentCrud(CrudBase):
    def data(self, **kw):
        d = {"student_name": "Ravi Kumar", "roll_no": "r77", "email": "ravi@x.edu",
             "department": self.cse.pk, "semester": 2, "status": "Active",
             "admission_date": "2025-08-01", "username": "", "password": ""}
        d.update(kw); return d

    def test_create_without_login(self):
        self.as_admin()
        r = self.client.post(reverse("manage_add", args=["students"]), self.data(), follow=True)
        self.assertContains(r, "was added")
        s = Student.objects.get(roll_no="R77")
        self.assertIsNone(s.user)
        self.assertContains(r, "No login")

    def test_create_with_login(self):
        self.as_admin()
        self.client.post(reverse("manage_add", args=["students"]), self.data(username="ravi", password=PW))
        s = Student.objects.get(roll_no="R77")
        self.assertEqual(s.user.username, "ravi")
        self.assertEqual((s.user.first_name, s.user.last_name), ("Ravi", "Kumar"))
        self.client.logout()
        self.assertTrue(self.client.login(username="ravi", password=PW))
        self.assertEqual(self.client.get(reverse("student_dashboard")).status_code, 200)

    def test_validation(self):
        self.as_admin()
        for bad, text in (({"semester": 9}, "between 1 and 8"), ({"roll_no": "R1"}, "already exists"),
                          ({"email": "sam@x.edu"}, "already exists"), ({"username": "ravi"}, "Set a password"),
                          ({"password": PW}, "Enter a username"), ({"username": "tina", "password": PW}, "already taken"),
                          ({"admission_date": ""}, "required")):
            r = self.client.post(reverse("manage_add", args=["students"]), self.data(**bad))
            self.assertContains(r, text, msg_prefix=str(bad))
        self.assertEqual(Student.objects.count(), 2)

    def test_update_and_status_change(self):
        self.as_admin()
        r = self.client.post(reverse("manage_edit", args=["students", self.student.pk]), self.data(
            student_name="Samuel Stud", roll_no="R1", email="sam@x.edu", username="sam", status="Graduated"),
            follow=True)
        self.assertContains(r, "was updated")
        self.student.refresh_from_db(); self.s_user.refresh_from_db()
        self.assertEqual(self.student.status, "Graduated")
        self.assertEqual(self.s_user.first_name, "Samuel")
        self.assertTrue(self.s_user.check_password(PW))

    def test_detail_and_delete_cascade(self):
        Mark.objects.create(enrollment=self.enr, exam_type="Final", marks_obtained=70, max_marks=100)
        Attendance.objects.create(enrollment=self.enr, date=date.today(), status="P")
        self.as_admin()
        self.assertContains(self.client.get(reverse("manage_detail", args=["students", self.student.pk])), "CS1")
        page = self.client.get(reverse("manage_delete", args=["students", self.student.pk]))
        self.assertContains(page, "1 enrollment(s), 1 mark record(s) and 1 attendance")
        self.client.post(reverse("manage_delete", args=["students", self.student.pk]))
        self.assertFalse(Student.objects.filter(pk=self.student.pk).exists())
        self.assertEqual((Enrollment.objects.count(), Mark.objects.count(), Attendance.objects.count()), (0, 0, 0))
        self.assertFalse(User.objects.filter(username="sam").exists())

    def test_list_search_filter_and_bad_filter_value(self):
        self.as_admin()
        r = self.client.get(reverse("manage_list", args=["students"]), {"department": self.ece.pk})
        self.assertNotContains(r, "Sam Stud")
        r = self.client.get(reverse("manage_list", args=["students"]), {"department": "abc", "semester": "x"})
        self.assertEqual(r.status_code, 200)
        r = self.client.get(reverse("manage_list", args=["students"]), {"q": "zed"})
        self.assertContains(r, "Zed Two")
        self.assertNotContains(r, "Sam Stud")


class SubjectCrud(CrudBase):
    def data(self, **kw):
        d = {"code": "cs2", "name": "Operating Systems", "credits": 3, "semester": 4,
             "department": self.cse.pk, "teacher": self.teacher.pk}
        d.update(kw); return d

    def test_cycle(self):
        self.as_admin()
        r = self.client.post(reverse("manage_add", args=["subjects"]), self.data(), follow=True)
        self.assertContains(r, "was added")
        s = Subject.objects.get(code="CS2")
        r = self.client.post(reverse("manage_edit", args=["subjects", s.pk]), self.data(name="OS Concepts", teacher=""), follow=True)
        s.refresh_from_db()
        self.assertEqual((s.name, s.teacher), ("OS Concepts", None))
        self.assertContains(self.client.get(reverse("manage_detail", args=["subjects", s.pk])), "Unassigned")
        self.client.post(reverse("manage_delete", args=["subjects", s.pk]))
        self.assertFalse(Subject.objects.filter(pk=s.pk).exists())

    def test_validation(self):
        self.as_admin()
        for bad, text in (({"credits": 9}, "between 1 and 6"), ({"semester": 0}, "between 1 and 8"),
                          ({"code": "CS1"}, "already exists"), ({"department": self.ece.pk}, "belongs to")):
            self.assertContains(self.client.post(reverse("manage_add", args=["subjects"]), self.data(**bad)), text, msg_prefix=str(bad))
        self.assertEqual(Subject.objects.count(), 1)

    def test_delete_warns_about_cascade(self):
        self.as_admin()
        self.assertContains(self.client.get(reverse("manage_delete", args=["subjects", self.subject.pk])), "1 enrollment(s)")
        self.client.post(reverse("manage_delete", args=["subjects", self.subject.pk]))
        self.assertEqual(Enrollment.objects.count(), 0)


class EnrollmentMarkAttendanceCrud(CrudBase):
    def test_enrollment_create_update_delete(self):
        self.as_admin()
        sub2 = Subject.objects.create(code="CS2", name="OS", semester=3, department=self.cse)
        page = self.client.get(reverse("manage_add", args=["enrollments"]), {"student": self.student2.pk})
        self.assertContains(page, f'<option value="{self.student2.pk}" selected>')
        r = self.client.post(reverse("manage_add", args=["enrollments"]), {
            "student": self.student2.pk, "subject": sub2.pk, "academic_year": "2026-27"}, follow=True)
        self.assertContains(r, "was added")
        enr = Enrollment.objects.get(student=self.student2, subject=sub2)
        # duplicates and bad years are rejected
        r = self.client.post(reverse("manage_add", args=["enrollments"]), {
            "student": self.student2.pk, "subject": sub2.pk, "academic_year": "2026-27"})
        self.assertContains(r, "already enrolled")
        r = self.client.post(reverse("manage_add", args=["enrollments"]), {
            "student": self.student2.pk, "subject": sub2.pk, "academic_year": "2026-30"})
        self.assertContains(r, "two consecutive years")
        # update: student/subject are locked, year can change
        self.client.post(reverse("manage_edit", args=["enrollments", enr.pk]), {
            "student": self.student.pk, "subject": self.subject.pk, "academic_year": "2027-28"})
        enr.refresh_from_db()
        self.assertEqual((enr.student, enr.subject, enr.academic_year), (self.student2, sub2, "2027-28"))
        # delete works when empty, blocked when marks exist
        self.client.post(reverse("manage_delete", args=["enrollments", enr.pk]))
        self.assertFalse(Enrollment.objects.filter(pk=enr.pk).exists())
        Mark.objects.create(enrollment=self.enr, exam_type="Final", marks_obtained=50, max_marks=100)
        r = self.client.post(reverse("manage_delete", args=["enrollments", self.enr.pk]), follow=True)
        self.assertContains(r, "cannot be deleted")
        self.assertTrue(Enrollment.objects.filter(pk=self.enr.pk).exists())

    def test_marks_create_view_update(self):
        self.as_admin()
        url = reverse("manage_add", args=["marks"])
        r = self.client.post(url, {"enrollment": self.enr.pk, "exam_type": "Midterm",
                                   "marks_obtained": "42.5", "max_marks": "50"}, follow=True)
        self.assertContains(r, "was added")
        self.assertContains(r, "85.0%")
        m = Mark.objects.get()
        # validation
        self.assertContains(self.client.post(url, {"enrollment": self.enr.pk, "exam_type": "Midterm",
                            "marks_obtained": "1", "max_marks": "50"}), "already exist")
        self.assertContains(self.client.post(url, {"enrollment": self.enr.pk, "exam_type": "Final",
                            "marks_obtained": "60", "max_marks": "50"}), "Cannot be more than")
        self.assertContains(self.client.post(url, {"enrollment": self.enr.pk, "exam_type": "Final",
                            "marks_obtained": "-3", "max_marks": "50"}), "cannot be negative")
        # update: enrollment and exam stay fixed
        self.client.post(reverse("manage_edit", args=["marks", m.pk]), {
            "enrollment": "", "exam_type": "Final", "marks_obtained": "40", "max_marks": "50"})
        m.refresh_from_db()
        self.assertEqual((float(m.marks_obtained), m.exam_type, m.enrollment), (40.0, "Midterm", self.enr))
        self.assertEqual(Mark.objects.count(), 1)

    def test_attendance_create_view_update(self):
        self.as_admin()
        day = date.today() - timedelta(days=2)
        r = self.client.post(reverse("manage_add", args=["attendance"]), {
            "enrollment": self.enr.pk, "date": day.isoformat(), "status": "L"}, follow=True)
        self.assertContains(r, "was added")
        a = Attendance.objects.get()
        self.assertContains(self.client.post(reverse("manage_add", args=["attendance"]), {
            "enrollment": self.enr.pk, "date": day.isoformat(), "status": "P"}), "already recorded")
        self.assertContains(self.client.post(reverse("manage_add", args=["attendance"]), {
            "enrollment": self.enr.pk, "date": (date.today() + timedelta(days=2)).isoformat(),
            "status": "P"}), "future date")
        self.client.post(reverse("manage_edit", args=["attendance", a.pk]), {
            "enrollment": "", "date": day.isoformat(), "status": "A"})
        a.refresh_from_db()
        self.assertEqual((a.status, a.enrollment), ("A", self.enr))
        # list filters
        r = self.client.get(reverse("manage_list", args=["attendance"]), {"status": "A", "date": day.isoformat()})
        self.assertContains(r, "Absent")
        r = self.client.get(reverse("manage_list", args=["attendance"]), {"status": "P"})
        self.assertNotContains(r, "Absent</td>")
        self.assertEqual(self.client.get(reverse("manage_list", args=["attendance"]), {"date": "garbage"}).status_code, 200)

    def test_marks_and_attendance_cannot_be_deleted_on_the_website(self):
        self.as_admin()
        m = Mark.objects.create(enrollment=self.enr, exam_type="Final", marks_obtained=50, max_marks=100)
        a = Attendance.objects.create(enrollment=self.enr, date=date.today(), status="P")
        for kind, obj in (("marks", m), ("attendance", a)):
            r = self.client.post(reverse("manage_delete", args=[kind, obj.pk]), follow=True)
            self.assertContains(r, "cannot be deleted from the website")
            self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())
        # and the list pages offer no Delete link
        self.assertNotContains(self.client.get(reverse("manage_list", args=["marks"])), "/delete/")

    def test_unknown_kind_and_missing_record(self):
        self.as_admin()
        r = self.client.get(reverse("manage_list", args=["bogus"]), follow=True)
        self.assertContains(r, "Unknown section")
        self.assertEqual(self.client.get(reverse("manage_edit", args=["students", 9999])).status_code, 404)
        self.assertEqual(self.client.get(reverse("manage_detail", args=["students", 9999])).status_code, 404)


class StudentSearchTests(CrudBase):
    URL = reverse("student_search_api")

    def test_anonymous_gets_401_json(self):
        r = self.client.get(self.URL, {"q": "sam"})
        self.assertEqual(r.status_code, 401)
        self.assertIn("error", r.json())

    def test_teacher_gets_403_json(self):
        self.client.login(username="tina", password=PW)
        self.assertEqual(self.client.get(self.URL, {"q": "sam"}).status_code, 403)

    def test_search_by_name_and_roll_no(self):
        self.as_admin()
        by_name = self.client.get(self.URL, {"q": "sam"}).json()
        self.assertEqual([s["roll_no"] for s in by_name["results"]], ["R1"])
        by_roll = self.client.get(self.URL, {"q": "r2"}).json()
        self.assertEqual([s["name"] for s in by_roll["results"]], ["Zed Two"])

    def test_empty_query_and_no_match(self):
        self.as_admin()
        self.assertEqual(self.client.get(self.URL, {"q": "  "}).json()["results"], [])
        data = self.client.get(self.URL, {"q": "nobody-here"}).json()
        self.assertEqual((data["count"], data["results"]), (0, []))

    def test_too_long_query_is_400(self):
        self.as_admin()
        self.assertEqual(self.client.get(self.URL, {"q": "x" * 101}).status_code, 400)

    def test_page_renders_for_admin(self):
        self.as_admin()
        self.assertContains(self.client.get(reverse("student_search")), "student-search-input")


class ValidationRules(CrudBase):
    def post(self, kind, data):
        self.as_admin()
        return self.client.post(reverse("manage_add", args=[kind]), data)

    def student(self, **kw):
        d = {"student_name": "Ravi Kumar", "roll_no": "R77", "email": "ravi@x.edu",
             "department": self.cse.pk, "semester": 2, "status": "Active",
             "admission_date": "2025-08-01", "username": "", "password": ""}
        d.update(kw); return d

    def test_student_required_email_and_roll(self):
        for bad, text in (({"student_name": "   "}, "required"),
                          ({"roll_no": ""}, "required"),
                          ({"roll_no": "r1"}, "roll number already exists"),   # case-insensitive
                          ({"roll_no": "R 7"}, "no spaces"),
                          ({"email": "not-an-email"}, "valid email"),
                          ({"email": "SAM@x.edu"}, "email already exists"),
                          ({"semester": 0}, "between 1 and 8"),
                          ({"admission_date": "2999-01-01"}, "future")):
            r = self.post("students", self.student(**bad))
            self.assertContains(r, text, msg_prefix=str(bad))
            self.assertContains(r, "Nothing was saved")
        self.assertEqual(Student.objects.count(), 2)

    def test_blank_email_is_allowed_twice(self):
        self.post("students", self.student(email=""))
        self.post("students", self.student(roll_no="R78", email=""))
        self.assertEqual(Student.objects.filter(email__isnull=True).count(), 3)  # R2 + two new

    def test_subject_credit_and_semester_ranges(self):
        for bad, text in (({"credits": 0}, "between 1 and 6"), ({"credits": 7}, "between 1 and 6"),
                          ({"semester": 9}, "between 1 and 8")):
            d = {"code": "cs9", "name": "Networks", "credits": 3, "semester": 3,
                 "department": self.cse.pk, "teacher": ""}
            d.update(bad)
            self.assertContains(self.post("subjects", d), text)

    def test_mark_ranges(self):
        d = {"enrollment": self.enr.pk, "exam_type": "Final", "marks_obtained": 50, "max_marks": 100}
        for bad, text in (({"marks_obtained": -1}, "negative"), ({"marks_obtained": 101}, "more than"),
                          ({"max_marks": 0}, "above 0")):
            self.assertContains(self.post("marks", {**d, **bad}), text)

    def test_teacher_employee_id_and_email(self):
        d = {"first_name": "Nora", "last_name": "Nair", "username": "nora", "email": "bad",
             "employee_id": "e1", "department": self.ece.pk, "password": PW}
        r = self.post("teachers", d)
        self.assertContains(r, "valid email")
        self.assertContains(r, "employee ID already exists")

    def test_check_unique_endpoint(self):
        url = reverse("check_unique")
        self.assertEqual(self.client.get(url).status_code, 401)
        self.as_admin()
        q = {"kind": "students", "field": "roll_no"}
        self.assertFalse(self.client.get(url, {**q, "value": "r1"}).json()["available"])
        self.assertTrue(self.client.get(url, {**q, "value": "r1", "exclude": self.student.pk}).json()["available"])
        self.assertTrue(self.client.get(url, {**q, "value": "new"}).json()["available"])
        self.assertEqual(self.client.get(url, {"kind": "x", "field": "y"}).status_code, 400)
        self.client.logout(); self.client.login(username="tina", password=PW)
        self.assertEqual(self.client.get(url, {**q, "value": "x"}).status_code, 403)


class CsrfAndRoles(CrudBase):
    def test_post_without_csrf_token_is_rejected(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        c.force_login(User.objects.get(username="boss"))
        r = c.post(reverse("manage_delete", args=["students", self.student2.pk]))
        self.assertEqual(r.status_code, 403)
        self.assertContains(r, "expired", status_code=403)
        self.assertTrue(Student.objects.filter(pk=self.student2.pk).exists())

    def test_forms_contain_csrf_token(self):
        self.as_admin()
        self.assertContains(self.client.get(reverse("manage_add", args=["students"])), "csrfmiddlewaretoken")

    def test_every_protected_url_enforces_role(self):
        sid, eid = self.subject.pk, self.student.pk
        admin_urls = [reverse("admin_dashboard"), reverse("student_search"),
                      reverse("manage_detail", args=["students", eid]),
                      reverse("manage_edit", args=["students", eid])]
        teacher_urls = [reverse("teacher_dashboard"), reverse("teacher_subject", args=[sid]),
                        reverse("teacher_marks", args=[sid]), reverse("teacher_attendance", args=[sid])]
        student_urls = [reverse("student_dashboard")]
        matrix = {None: [], "boss": admin_urls, "tina": teacher_urls, "sam": student_urls}
        everything = admin_urls + teacher_urls + student_urls
        for user, allowed in matrix.items():
            self.client.logout()
            if user:
                self.client.login(username=user, password=PW)
            for url in everything:
                r = self.client.get(url)
                if url in allowed:
                    self.assertEqual(r.status_code, 200, f"{user} {url}")
                else:
                    self.assertEqual(r.status_code, 302, f"{user} {url}")

    def test_teacher_cannot_touch_another_teachers_subject(self):
        other = User.objects.create_user("olga", password=PW)
        Teacher.objects.create(user=other, employee_id="E2", department=self.cse)
        self.client.login(username="olga", password=PW)
        for name in ("teacher_subject", "teacher_marks", "teacher_attendance"):
            self.assertEqual(self.client.get(reverse(name, args=[self.subject.pk])).status_code, 404)

    def test_marks_sheet_rejects_out_of_range(self):
        self.client.login(username="tina", password=PW)
        r = self.client.post(reverse("teacher_marks", args=[self.subject.pk]), {
            "exam_type": "Final", "max_marks": 100, f"marks_{self.enr.pk}": 150})
        self.assertContains(r, "Cannot be more than")
        self.assertContains(r, "Marks were not saved")
