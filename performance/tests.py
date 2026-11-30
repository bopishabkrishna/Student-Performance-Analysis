from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import (Attendance, Department, Enrollment, Mark, Student, Subject,
                     Teacher)


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.dept = Department.objects.create(name="Computer Science", code="CSE")
        cls.t_user = User.objects.create_user("teach", password="pw12345!", first_name="Tina", last_name="Teach")
        cls.teacher = Teacher.objects.create(user=cls.t_user, employee_id="E1", department=cls.dept)
        cls.o_user = User.objects.create_user("other", password="pw12345!")
        cls.other = Teacher.objects.create(user=cls.o_user, employee_id="E2", department=cls.dept)
        cls.s_user = User.objects.create_user("stud", password="pw12345!", first_name="Sam", last_name="Stud")
        cls.student = Student.objects.create(user=cls.s_user, roll_no="R1", student_name="Sam Stud",
                                             email="sam@x.edu", department=cls.dept, semester=3)
        cls.s2 = Student.objects.create(roll_no="R2", student_name="Zed Two", department=cls.dept, semester=3)
        cls.subject = Subject.objects.create(code="CS1", name="DBMS", semester=3, department=cls.dept, teacher=cls.teacher)
        cls.foreign = Subject.objects.create(code="CS2", name="OS", semester=3, department=cls.dept, teacher=cls.other)
        cls.enr = Enrollment.objects.create(student=cls.student, subject=cls.subject)
        cls.enr2 = Enrollment.objects.create(student=cls.s2, subject=cls.subject)
        cls.admin = User.objects.create_superuser("boss", password="pw12345!")

    def login(self, name):
        self.assertTrue(self.client.login(username=name, password="pw12345!"))

    # --- access control -------------------------------------------------
    def test_anonymous_redirected_to_login(self):
        for name in ("dashboard", "admin_dashboard", "teacher_dashboard", "student_dashboard"):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302)
            self.assertIn("/login/", r["Location"])

    def test_home_and_login_pages_render(self):
        self.assertEqual(self.client.get(reverse("home")).status_code, 200)
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)

    def test_login_redirects_by_role(self):
        for name, target in (("boss", "admin_dashboard"), ("teach", "teacher_dashboard"), ("stud", "student_dashboard")):
            self.client.logout()
            r = self.client.post(reverse("login"), {"username": name, "password": "pw12345!"}, follow=True)
            self.assertEqual(r.redirect_chain[-1][0], reverse(target))
            self.assertContains(r, "Welcome back")

    def test_bad_login_shows_error(self):
        r = self.client.post(reverse("login"), {"username": "teach", "password": "nope"})
        self.assertContains(r, "Sign-in failed")

    def test_roles_cannot_open_other_dashboards(self):
        self.login("stud")
        r = self.client.get(reverse("teacher_dashboard"), follow=True)
        self.assertContains(r, "do not have permission")
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 302)

    def test_teacher_cannot_open_someone_elses_subject(self):
        self.login("teach")
        for name in ("teacher_subject", "teacher_marks", "teacher_attendance"):
            self.assertEqual(self.client.get(reverse(name, args=[self.foreign.pk])).status_code, 404)

    def test_logout_requires_post(self):
        self.login("stud")
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        r = self.client.post(reverse("logout"), follow=True)
        self.assertContains(r, "signed out")

    # --- dashboards -------------------------------------------------------
    def test_admin_pages(self):
        self.login("boss")
        self.assertContains(self.client.get(reverse("admin_dashboard")), "Admin overview")
        for kind in ("departments", "teachers", "students", "subjects", "enrollments", "marks", "attendance"):
            self.assertEqual(self.client.get(reverse("manage_list", args=[kind])).status_code, 200, kind)
        r = self.client.get(reverse("manage_list", args=["students"]), {"q": "Zed"})
        self.assertContains(r, "Zed Two")
        self.assertNotContains(r, "Sam Stud</td>")
        self.assertEqual(self.client.get(reverse("manage_list", args=["bogus"])).status_code, 302)

    def test_teacher_pages_and_marks_flow(self):
        self.login("teach")
        r = self.client.get(reverse("teacher_dashboard"))
        self.assertContains(r, "DBMS")
        self.assertEqual(self.client.get(reverse("teacher_subject", args=[self.subject.pk])).status_code, 200)

        url = reverse("teacher_marks", args=[self.subject.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url, {"exam_type": "Internal", "max_marks": "50",
                                   f"marks_{self.enr.pk}": "42", f"marks_{self.enr2.pk}": ""}, follow=True)
        self.assertContains(r, "marks saved")
        mark = Mark.objects.get(enrollment=self.enr, exam_type="Internal")
        self.assertEqual((float(mark.marks_obtained), float(mark.max_marks)), (42.0, 50.0))
        self.assertFalse(Mark.objects.filter(enrollment=self.enr2).exists())
        # saving again updates, not duplicates
        self.client.post(url, {"exam_type": "Internal", "max_marks": "50", f"marks_{self.enr.pk}": "45"})
        self.assertEqual(Mark.objects.filter(enrollment=self.enr, exam_type="Internal").count(), 1)

    def test_marks_validation_errors(self):
        self.login("teach")
        url = reverse("teacher_marks", args=[self.subject.pk])
        r = self.client.post(url, {"exam_type": "Final", "max_marks": "100", f"marks_{self.enr.pk}": "150"})
        self.assertContains(r, "Cannot be more than")
        self.assertContains(r, "not saved")
        r = self.client.post(url, {"exam_type": "Final", "max_marks": "100"})
        self.assertContains(r, "at least one student")
        self.assertEqual(Mark.objects.count(), 0)

    def test_attendance_flow(self):
        self.login("teach")
        url = reverse("teacher_attendance", args=[self.subject.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        day = date.today() - timedelta(days=1)
        r = self.client.post(url, {"date": day.isoformat(), f"status_{self.enr.pk}": "P",
                                   f"status_{self.enr2.pk}": "A"}, follow=True)
        self.assertContains(r, "Attendance for")
        self.assertEqual(Attendance.objects.get(enrollment=self.enr2, date=day).status, "A")
        # update the same day
        self.client.post(url, {"date": day.isoformat(), f"status_{self.enr.pk}": "L", f"status_{self.enr2.pk}": "A"})
        self.assertEqual(Attendance.objects.filter(enrollment=self.enr, date=day).count(), 1)
        self.assertEqual(Attendance.objects.get(enrollment=self.enr, date=day).status, "L")
        # saved day is pre-filled when reopened
        r = self.client.get(url, {"date": day.isoformat()})
        self.assertRegex(r.content.decode(), r'name="status_%d" value="L"[^>]*checked' % self.enr.pk)

    def test_attendance_rejects_future_and_missing(self):
        self.login("teach")
        url = reverse("teacher_attendance", args=[self.subject.pk])
        future = date.today() + timedelta(days=3)
        r = self.client.post(url, {"date": future.isoformat(), f"status_{self.enr.pk}": "P", f"status_{self.enr2.pk}": "P"})
        self.assertContains(r, "future date")
        r = self.client.post(url, {"date": date.today().isoformat(), f"status_{self.enr.pk}": "P"})
        self.assertContains(r, "not saved")
        self.assertEqual(Attendance.objects.count(), 0)

    def test_student_dashboard_shows_own_data(self):
        Mark.objects.create(enrollment=self.enr, exam_type="Internal", marks_obtained=80, max_marks=100)
        Mark.objects.create(enrollment=self.enr, exam_type="Midterm", marks_obtained=70, max_marks=100)
        Mark.objects.create(enrollment=self.enr, exam_type="Final", marks_obtained=90, max_marks=100)
        Mark.objects.create(enrollment=self.enr2, exam_type="Final", marks_obtained=12, max_marks=100)
        Attendance.objects.create(enrollment=self.enr, date=date.today(), status="P")
        self.login("stud")
        r = self.client.get(reverse("student_dashboard"))
        self.assertContains(r, "Sam Stud")
        self.assertContains(r, "CS1")
        self.assertContains(r, "80.0%")          # (80+70+90)/300
        self.assertContains(r, "Pass")
        self.assertNotContains(r, "Zed Two")

    def test_password_change(self):
        self.login("stud")
        self.assertEqual(self.client.get(reverse("password_change")).status_code, 200)
        r = self.client.post(reverse("password_change"), {
            "old_password": "pw12345!", "new_password1": "Brand-new-77x", "new_password2": "Brand-new-77x"}, follow=True)
        self.assertContains(r, "password was changed")
        r = self.client.post(reverse("password_change"), {
            "old_password": "wrong", "new_password1": "a", "new_password2": "b"})
        self.assertContains(r, "not changed")
