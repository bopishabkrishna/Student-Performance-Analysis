from django.conf import settings
from django.db import models
from django.db.models import Q, F
from django.utils import timezone

class Department(models.Model):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=10, unique=True)
    def __str__(self): return self.name

class Teacher(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    employee_id = models.CharField(max_length=20, unique=True)
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    def __str__(self): return self.user.get_full_name() or self.user.username

class Student(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "Active"; INACTIVE = "Inactive"; GRADUATED = "Graduated"
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    roll_no = models.CharField(max_length=20, unique=True)
    student_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True , null=True, blank=True)
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    semester = models.PositiveSmallIntegerField(default=1,db_default=1)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_default="Active")
    admission_date = models.DateField(default=timezone.localdate)
    subjects = models.ManyToManyField("Subject", through="Enrollment")
    class Meta:
        constraints = [models.CheckConstraint(
            condition=Q(semester__gte=1, semester__lte=8), name="chk_student_semester")]
    def __str__(self): return f"{self.roll_no} - {self.student_name}"

class Subject(models.Model):
    code = models.CharField(max_length=15, unique=True)
    name = models.CharField(max_length=100)
    credits = models.PositiveSmallIntegerField(default=3,db_default=3)
    semester = models.PositiveSmallIntegerField()
    department = models.ForeignKey(Department, on_delete=models.PROTECT)
    teacher = models.ForeignKey(Teacher, on_delete=models.SET_NULL, null=True, blank=True)
    class Meta:
        constraints = [models.CheckConstraint(
            condition=Q(credits__gte=1, credits__lte=6), name="chk_subject_credits")]
    def __str__(self): return f"{self.code} - {self.name}"

class Enrollment(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    academic_year = models.CharField(max_length=9, default="2026-27")
    class Meta:
        constraints = [models.UniqueConstraint(
            fields=["student", "subject", "academic_year"], name="uq_enrollment")]

class Mark(models.Model):
    class Exam(models.TextChoices):
        INTERNAL = "Internal"; MIDTERM = "Midterm"; FINAL = "Final"
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE)
    exam_type = models.CharField(max_length=10, choices=Exam.choices)
    marks_obtained = models.DecimalField(max_digits=5, decimal_places=2)
    max_marks = models.DecimalField(max_digits=5, decimal_places=2, default=100, db_default=100)
    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["enrollment", "exam_type"], name="uq_mark_exam"),
            models.CheckConstraint(
                condition=Q(marks_obtained__gte=0) & Q(marks_obtained__lte=F("max_marks")),
                name="chk_marks_range"),
        ]

class Attendance(models.Model):
    class State(models.TextChoices):
        PRESENT = "P"; ABSENT = "A"; LATE = "L"
    enrollment = models.ForeignKey(Enrollment, on_delete=models.CASCADE)
    date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=1, choices=State.choices, default=State.PRESENT)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["enrollment", "date"], name="uq_attendance_day")]