"""Forms: sign-in, the teacher marks/attendance sheets, and the ModelForms used by the
admin create / update pages."""
import re
from datetime import date

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.db import transaction
from django.urls import reverse

from .models import (Attendance, Department, Enrollment, Mark, Student, Subject,
                     Teacher)

User = get_user_model()


class LoginForm(AuthenticationForm):
    username = forms.CharField(label="Username", widget=forms.TextInput(attrs={
        "autofocus": True, "autocomplete": "username", "placeholder": "e.g. ananya.rao"}))
    password = forms.CharField(label="Password", strip=False, widget=forms.PasswordInput(attrs={
        "autocomplete": "current-password", "placeholder": "Your password"}))


# ==========================================================================
# Website CRUD (admin pages): ModelForms
# ==========================================================================
class SiteModelForm(forms.ModelForm):
    """Base form. The model's UniqueConstraint / CheckConstraint rules are checked in each
    form's clean() so users get a readable message instead of 'Constraint ... violated'."""

    def validate_constraints(self):
        pass

    def live_unique(self, field_name, kind):
        """Tell static/js/main.js to check this field's uniqueness while the user types."""
        attrs = self.fields[field_name].widget.attrs
        attrs["data-unique-url"] = reverse("check_unique")
        attrs["data-unique-kind"] = kind
        attrs["data-unique-field"] = field_name
        if self.instance.pk:
            attrs["data-unique-exclude"] = str(self.instance.pk)

    def not_blank(self, name, label, min_length=1):
        """Required text field: whitespace-only input counts as empty."""
        value = (self.cleaned_data.get(name) or "").strip()
        if not value:
            raise ValidationError(f"{label} is required.")
        if len(value) < min_length:
            raise ValidationError(f"{label} must be at least {min_length} characters.")
        return value


def _range_check(value, low, high, label):
    if value is not None and not (low <= value <= high):
        raise ValidationError(f"{label} must be between {low} and {high}.")
    return value


def _split_name(full_name):
    parts = full_name.strip().split(None, 1)
    return parts[0], (parts[1] if len(parts) > 1 else "")


class LoginAccountMixin:
    """Shared username / password rules for forms that also manage an auth.User."""

    def check_username(self, username, current_user=None):
        qs = User.objects.filter(username__iexact=username)
        if current_user is not None:
            qs = qs.exclude(pk=current_user.pk)
        if qs.exists():
            raise ValidationError("That username is already taken.")
        return username

    def check_password(self, password, user=None):
        if password:
            try:
                password_validation.validate_password(password, user=user)
            except ValidationError as exc:
                raise ValidationError(exc.messages)
        return password


# --------------------------------------------------------------------------
# Departments
# --------------------------------------------------------------------------
class DepartmentForm(SiteModelForm):
    class Meta:
        model = Department
        fields = ["name", "code"]
        help_texts = {"code": "Short unique code, e.g. CSE."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.live_unique("code", "departments")

    def clean_name(self):
        return self.not_blank("name", "Department name", 2)

    def clean_code(self):
        return self.not_blank("code", "Department code").upper()


# --------------------------------------------------------------------------
# Teachers (also creates / updates the login account)
# --------------------------------------------------------------------------
class TeacherForm(LoginAccountMixin, SiteModelForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    username = forms.CharField(max_length=150, validators=[User.username_validator],
                               help_text="Used to sign in. Letters, digits and @ . + - _ only.")
    email = forms.EmailField(required=False)
    password = forms.CharField(required=False, strip=False,
                               widget=forms.PasswordInput(render_value=False,
                                                          attrs={"autocomplete": "new-password"}))

    class Meta:
        model = Teacher
        fields = ["employee_id", "department"]

    field_order = ["first_name", "last_name", "username", "email", "employee_id",
                   "department", "password"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = self.instance.user if self.instance.pk else None
        self.live_unique("employee_id", "teachers")
        self.fields["email"].widget.attrs["placeholder"] = "name@example.com"
        if self.user:
            self.fields["first_name"].initial = self.user.first_name
            self.fields["last_name"].initial = self.user.last_name
            self.fields["username"].initial = self.user.username
            self.fields["email"].initial = self.user.email
            self.fields["password"].label = "New password"
            self.fields["password"].help_text = "Leave blank to keep the current password."
        else:
            self.fields["password"].help_text = "Required for a new teacher (minimum 8 characters)."

    def clean_first_name(self):
        return self.not_blank("first_name", "First name")

    def clean_last_name(self):
        return self.not_blank("last_name", "Last name")

    def clean_employee_id(self):
        emp = self.not_blank("employee_id", "Employee ID").upper()
        dup = Teacher.objects.filter(employee_id__iexact=emp)
        if self.instance.pk:
            dup = dup.exclude(pk=self.instance.pk)
        if dup.exists():
            raise ValidationError("A teacher with this employee ID already exists.")
        return emp

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if email:
            dup = User.objects.filter(email__iexact=email)
            if self.user:
                dup = dup.exclude(pk=self.user.pk)
            if dup.exists():
                raise ValidationError("That email address is already used by another account.")
        return email

    def clean_username(self):
        return self.check_username(self.cleaned_data["username"].strip(), self.user)

    def clean_password(self):
        password = self.cleaned_data.get("password")
        if not password and not self.user:
            raise ValidationError("Set a password for the new teacher.")
        return self.check_password(password, self.user)

    @transaction.atomic
    def save(self, commit=True):
        teacher = super().save(commit=False)
        user = self.user or User(is_staff=False, is_superuser=False)
        user.first_name = self.cleaned_data["first_name"].strip()
        user.last_name = self.cleaned_data["last_name"].strip()
        user.username = self.cleaned_data["username"]
        user.email = self.cleaned_data["email"]
        if self.cleaned_data.get("password"):
            user.set_password(self.cleaned_data["password"])
        user.save()
        teacher.user = user
        teacher.save()
        return teacher


# --------------------------------------------------------------------------
# Students (login account is optional)
# --------------------------------------------------------------------------
class StudentForm(LoginAccountMixin, SiteModelForm):
    username = forms.CharField(required=False, max_length=150, validators=[User.username_validator],
                               help_text="Optional. Fill in to give the student a login.")
    password = forms.CharField(required=False, strip=False,
                               widget=forms.PasswordInput(render_value=False,
                                                          attrs={"autocomplete": "new-password"}))

    class Meta:
        model = Student
        fields = ["student_name", "roll_no", "email", "department", "semester", "status",
                  "admission_date"]
        widgets = {
            "admission_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "semester": forms.NumberInput(attrs={"min": "1", "max": "8", "step": "1"}),
            "roll_no": forms.TextInput(attrs={
                "pattern": r"[A-Za-z0-9][A-Za-z0-9/_\-]*", "placeholder": "e.g. CSE2026001",
                "title": "Letters, digits, / _ - only (no spaces)."}),
            "email": forms.EmailInput(attrs={"placeholder": "name@example.com"}),
        }
        help_texts = {"semester": "1 to 8.", "roll_no": "Unique. Letters, digits, / _ - only."}

    field_order = ["student_name", "roll_no", "email", "department", "semester", "status",
                   "admission_date", "username", "password"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = self.instance.user if self.instance.pk else None
        self.live_unique("roll_no", "students")
        self.live_unique("email", "students")
        self.fields["admission_date"].widget.attrs["max"] = date.today().isoformat()
        if self.user:
            self.fields["username"].initial = self.user.username
            self.fields["username"].help_text = "The student's sign-in name."
            self.fields["password"].label = "New password"
            self.fields["password"].help_text = "Leave blank to keep the current password."
        else:
            self.fields["password"].help_text = "Needed only when you set a username above."

    def clean_student_name(self):
        return self.not_blank("student_name", "Student name", 2)

    def clean_roll_no(self):
        roll = self.not_blank("roll_no", "Roll number").upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9/_-]*", roll):
            raise ValidationError("Roll number may contain only letters, digits, / _ - (no spaces).")
        dup = Student.objects.filter(roll_no__iexact=roll)
        if self.instance.pk:
            dup = dup.exclude(pk=self.instance.pk)
        if dup.exists():
            raise ValidationError("A student with this roll number already exists.")
        return roll

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if not email:
            return None                      # optional; stored as NULL so it never clashes
        dup = Student.objects.filter(email__iexact=email)
        if self.instance.pk:
            dup = dup.exclude(pk=self.instance.pk)
        if dup.exists():
            raise ValidationError("A student with this email already exists.")
        return email

    def clean_admission_date(self):
        chosen = self.cleaned_data["admission_date"]
        if chosen > date.today():
            raise ValidationError("Admission date cannot be in the future.")
        return chosen

    def clean_semester(self):
        return _range_check(self.cleaned_data.get("semester"), 1, 8, "Semester")

    def clean_username(self):
        username = self.cleaned_data.get("username", "").strip()
        if username:
            self.check_username(username, self.user)
        elif self.user:
            raise ValidationError("A student who already has a login must keep a username.")
        return username

    def clean(self):
        cleaned = super().clean()
        username, password = cleaned.get("username"), cleaned.get("password")
        if username and not self.user and not password:
            self.add_error("password", "Set a password to create the login.")
        if password and not username:
            self.add_error("username", "Enter a username for this password.")
        if password and not self.errors.get("password"):
            try:
                self.check_password(password, self.user)
            except ValidationError as exc:
                self.add_error("password", exc)
        return cleaned

    @transaction.atomic
    def save(self, commit=True):
        student = super().save(commit=False)
        username, password = self.cleaned_data.get("username"), self.cleaned_data.get("password")
        if username:
            user = self.user or User(is_staff=False, is_superuser=False)
            user.username = username
            user.first_name, user.last_name = _split_name(student.student_name)
            user.email = student.email or ""
            if password:
                user.set_password(password)
            user.save()
            student.user = user
        student.save()
        return student


# --------------------------------------------------------------------------
# Subjects
# --------------------------------------------------------------------------
class TeacherChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, teacher):
        return f"{teacher} ({teacher.department.code})"


class SubjectForm(SiteModelForm):
    teacher = TeacherChoiceField(queryset=Teacher.objects.none(), required=False,
                                 empty_label="Unassigned")

    class Meta:
        model = Subject
        fields = ["code", "name", "credits", "semester", "department", "teacher"]
        help_texts = {"credits": "1 to 6.", "semester": "1 to 8."}
        widgets = {
            "credits": forms.NumberInput(attrs={"min": "1", "max": "6", "step": "1"}),
            "semester": forms.NumberInput(attrs={"min": "1", "max": "8", "step": "1"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.live_unique("code", "subjects")
        self.fields["teacher"].queryset = Teacher.objects.select_related(
            "user", "department").order_by("user__first_name", "user__last_name")

    def clean_code(self):
        return self.not_blank("code", "Subject code").upper()

    def clean_name(self):
        return self.not_blank("name", "Subject name", 2)

    def clean_credits(self):
        return _range_check(self.cleaned_data.get("credits"), 1, 6, "Credits")

    def clean_semester(self):
        return _range_check(self.cleaned_data.get("semester"), 1, 8, "Semester")

    def clean(self):
        cleaned = super().clean()
        teacher, department = cleaned.get("teacher"), cleaned.get("department")
        if teacher and department and teacher.department_id != department.pk:
            self.add_error("teacher", f"{teacher} belongs to {teacher.department.name}, "
                                      f"not {department.name}.")
        return cleaned


# --------------------------------------------------------------------------
# Enrollments, marks, attendance
# --------------------------------------------------------------------------
class StudentChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, student):
        return f"{student.roll_no} - {student.student_name}"


class SubjectChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, subject):
        return f"{subject.code} - {subject.name}"


class EnrollmentChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, enrollment):
        return (f"{enrollment.student.roll_no} - {enrollment.student.student_name} "
                f"| {enrollment.subject.code} ({enrollment.academic_year})")


def _enrollment_queryset():
    return Enrollment.objects.select_related("student", "subject").order_by(
        "student__roll_no", "subject__code")


class EnrollmentForm(SiteModelForm):
    student = StudentChoiceField(queryset=Student.objects.none())
    subject = SubjectChoiceField(queryset=Subject.objects.none())

    class Meta:
        model = Enrollment
        fields = ["student", "subject", "academic_year"]
        help_texts = {"academic_year": "Format 2026-27."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = Student.objects.order_by("roll_no")
        self.fields["subject"].queryset = Subject.objects.order_by("code")
        if self.instance.pk:   # changing who/what would silently move their marks
            self.fields["student"].disabled = True
            self.fields["subject"].disabled = True
            self.fields["student"].help_text = "Fixed after enrolling."

    def clean_academic_year(self):
        year = self.cleaned_data["academic_year"].strip()
        match = re.fullmatch(r"(\d{4})-(\d{2})", year)
        if not match or (int(match.group(1)) + 1) % 100 != int(match.group(2)):
            raise ValidationError("Use the format 2026-27 (two consecutive years).")
        return year

    def clean(self):
        cleaned = super().clean()
        student, subject, year = (cleaned.get("student"), cleaned.get("subject"),
                                  cleaned.get("academic_year"))
        if student and subject and year:
            dup = Enrollment.objects.filter(student=student, subject=subject, academic_year=year)
            if self.instance.pk:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                raise ValidationError(f"{student.student_name} is already enrolled in "
                                      f"{subject.code} for {year}.")
        return cleaned


class MarkForm(SiteModelForm):
    enrollment = EnrollmentChoiceField(queryset=Enrollment.objects.none())

    class Meta:
        model = Mark
        fields = ["enrollment", "exam_type", "marks_obtained", "max_marks"]
        widgets = {
            "marks_obtained": forms.NumberInput(attrs={"step": "0.01", "min": "0", "max": "999.99"}),
            "max_marks": forms.NumberInput(attrs={"step": "0.01", "min": "1", "max": "999"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["enrollment"].queryset = _enrollment_queryset()
        if self.instance.pk:
            self.fields["enrollment"].disabled = True
            self.fields["exam_type"].disabled = True

    def clean_max_marks(self):
        value = self.cleaned_data.get("max_marks")
        if value is not None and not (0 < value <= 999):
            raise ValidationError("Maximum marks must be above 0 and at most 999.")
        return value

    def clean(self):
        cleaned = super().clean()
        obtained, maximum = cleaned.get("marks_obtained"), cleaned.get("max_marks")
        if obtained is not None and obtained < 0:
            self.add_error("marks_obtained", "Marks cannot be negative.")
        elif obtained is not None and maximum is not None and obtained > maximum:
            self.add_error("marks_obtained", f"Cannot be more than the maximum ({maximum:g}).")
        enrollment, exam = cleaned.get("enrollment"), cleaned.get("exam_type")
        if enrollment and exam:
            dup = Mark.objects.filter(enrollment=enrollment, exam_type=exam)
            if self.instance.pk:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                raise ValidationError(f"{exam} marks already exist for this enrollment. "
                                      f"Edit the existing record instead.")
        return cleaned


class AttendanceModelForm(SiteModelForm):
    enrollment = EnrollmentChoiceField(queryset=Enrollment.objects.none())

    class Meta:
        model = Attendance
        fields = ["enrollment", "date", "status"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["enrollment"].queryset = _enrollment_queryset()
        self.fields["date"].widget.attrs["max"] = date.today().isoformat()
        if self.instance.pk:
            self.fields["enrollment"].disabled = True

    def clean_date(self):
        chosen = self.cleaned_data["date"]
        if chosen > date.today():
            raise ValidationError("Attendance cannot be recorded for a future date.")
        return chosen

    def clean(self):
        cleaned = super().clean()
        enrollment, day = cleaned.get("enrollment"), cleaned.get("date")
        if enrollment and day:
            dup = Attendance.objects.filter(enrollment=enrollment, date=day)
            if self.instance.pk:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                raise ValidationError(f"Attendance for {day:%d %b %Y} is already recorded for "
                                      f"this enrollment. Edit that record instead.")
        return cleaned


# ==========================================================================
# Teacher sheets (one exam / one date for a whole class)
# ==========================================================================
class MarksEntryForm(forms.Form):
    """One exam type for every student enrolled in a subject. Blank boxes are skipped."""
    exam_type = forms.ChoiceField(choices=Mark.Exam.choices, label="Exam")
    max_marks = forms.DecimalField(label="Maximum marks", min_value=1, max_value=999,
                                   max_digits=5, decimal_places=2, initial=100)

    def __init__(self, enrollments, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.enrollments = list(enrollments)
        for enr in self.enrollments:
            self.fields[f"marks_{enr.pk}"] = forms.DecimalField(
                required=False, min_value=0, max_digits=5, decimal_places=2,
                label=enr.student.student_name,
                widget=forms.NumberInput(attrs={"step": "0.01", "min": "0",
                                                "class": "mark-input", "inputmode": "decimal"}))

    @property
    def rows(self):
        return [(enr, self[f"marks_{enr.pk}"]) for enr in self.enrollments]

    def clean(self):
        cleaned = super().clean()
        maximum = cleaned.get("max_marks")
        entered = 0
        for enr in self.enrollments:
            name = f"marks_{enr.pk}"
            value = cleaned.get(name)
            if value is not None:
                entered += 1
                if maximum is not None and value > maximum:
                    self.add_error(name, f"Cannot be more than {maximum:g}.")
        if not entered and not self.errors:
            raise forms.ValidationError("Enter marks for at least one student.")
        return cleaned

    def marks_to_save(self):
        return [(enr, self.cleaned_data[f"marks_{enr.pk}"]) for enr in self.enrollments
                if self.cleaned_data.get(f"marks_{enr.pk}") is not None]


class AttendanceForm(forms.Form):
    """Present / Absent / Late for every student enrolled in a subject on one date."""
    date = forms.DateField(label="Class date", widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, enrollments, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.enrollments = list(enrollments)
        self.fields["date"].widget.attrs["max"] = date.today().isoformat()
        for enr in self.enrollments:
            self.fields[f"status_{enr.pk}"] = forms.ChoiceField(
                choices=Attendance.State.choices, widget=forms.RadioSelect,
                label=enr.student.student_name, initial=Attendance.State.PRESENT)

    @property
    def rows(self):
        return [(enr, self[f"status_{enr.pk}"]) for enr in self.enrollments]

    def clean_date(self):
        chosen = self.cleaned_data["date"]
        if chosen > date.today():
            raise forms.ValidationError("Attendance cannot be recorded for a future date.")
        return chosen

    def statuses(self):
        return [(enr, self.cleaned_data[f"status_{enr.pk}"]) for enr in self.enrollments]
