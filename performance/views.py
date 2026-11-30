from datetime import date
from functools import wraps

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.views.decorators.http import require_POST

from .forms import AttendanceForm, LoginForm, MarksEntryForm
from .models import (Attendance, Department, Enrollment, Mark, Student, Subject,
                     Teacher)
from .utils import (ATTENDANCE_MIN, EXAMS, build_rows, get_role, grade_for,
                    overall_attendance_percent, overall_marks_percent, summarise)


# --------------------------------------------------------------------------
# Access control
# --------------------------------------------------------------------------
def role_required(*roles):
    """Login needed, and the user's role must be one of `roles`."""
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if get_role(request.user) not in roles:
                messages.error(request, "You do not have permission to open that page.")
                return redirect("dashboard")
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


# --------------------------------------------------------------------------
# Public pages and authentication
# --------------------------------------------------------------------------
def home(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    return render(request, "home.html", {
        "counts": {
            "students": Student.objects.count(),
            "teachers": Teacher.objects.count(),
            "subjects": Subject.objects.count(),
        }
    })


class SignInView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        name = form.get_user().get_full_name() or form.get_user().username
        messages.success(self.request, f"Welcome back, {name}!")
        return response

    def form_invalid(self, form):
        messages.error(self.request, "Sign-in failed. Check your username and password.")
        return super().form_invalid(form)


@require_POST
def sign_out(request):
    logout(request)
    messages.success(request, "You have been signed out.")
    return redirect("login")


class ChangePasswordView(SuccessMessageMixin, PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("dashboard")
    success_message = "Your password was changed."

    def form_invalid(self, form):
        messages.error(self.request, "Password not changed. Please fix the errors below.")
        return super().form_invalid(form)


@login_required
def dashboard(request):
    """Sends each user to the dashboard for their role."""
    role = get_role(request.user)
    if role == "admin":
        return redirect("admin_dashboard")
    if role == "teacher":
        return redirect("teacher_dashboard")
    if role == "student":
        return redirect("student_dashboard")
    logout(request)
    messages.error(request, "This account is not linked to a teacher or student record.")
    return redirect("login")


# --------------------------------------------------------------------------
# Admin dashboard
# --------------------------------------------------------------------------
@role_required("admin")
def admin_dashboard(request):
    counts = {
        "departments": Department.objects.count(),
        "teachers": Teacher.objects.count(),
        "students": Student.objects.count(),
        "subjects": Subject.objects.count(),
        "enrollments": Enrollment.objects.count(),
        "marks": Mark.objects.count(),
        "attendance": Attendance.objects.count(),
    }

    # per-department summary
    dept_rows = []
    for dept in Department.objects.annotate(
        n_students=Count("student", distinct=True),
        n_teachers=Count("teacher", distinct=True),
        n_subjects=Count("subject", distinct=True),
    ).order_by("name"):
        dept_rows.append({
            "dept": dept,
            "avg_pct": overall_marks_percent(enrollment__subject__department=dept),
            "att_pct": overall_attendance_percent(enrollment__subject__department=dept),
        })

    # per-student figures -> top performers and students needing attention
    student_rows = []
    for student in Student.objects.select_related("department").order_by("roll_no"):
        rows = build_rows(student.enrollment_set.all())
        s = summarise(rows)
        student_rows.append({"student": student, **s})

    ranked = [r for r in student_rows if r["avg_pct"] is not None]
    top = sorted(ranked, key=lambda r: r["avg_pct"], reverse=True)[:5]
    attention = [r for r in student_rows
                 if (r["att_pct"] is not None and r["att_pct"] < ATTENDANCE_MIN)
                 or (r["avg_pct"] is not None and r["avg_pct"] < 50)]
    attention.sort(key=lambda r: (r["att_pct"] if r["att_pct"] is not None else 100))

    manage_links = [
        ("departments", "Departments", counts["departments"]),
        ("teachers", "Teachers", counts["teachers"]),
        ("students", "Students", counts["students"]),
        ("subjects", "Subjects", counts["subjects"]),
        ("enrollments", "Enrollments", counts["enrollments"]),
        ("marks", "Marks", counts["marks"]),
        ("attendance", "Attendance", counts["attendance"]),
    ]
    return render(request, "admin_panel/dashboard.html", {
        "counts": counts,
        "overall_marks": overall_marks_percent(),
        "overall_attendance": overall_attendance_percent(),
        "dept_rows": dept_rows,
        "top": top,
        "attention": attention,
        "attendance_min": ATTENDANCE_MIN,
        "manage_links": manage_links,
    })


# --------------------------------------------------------------------------
# Teacher dashboard
# --------------------------------------------------------------------------
def _teacher_subject(request, subject_id):
    return get_object_or_404(Subject.objects.select_related("department"),
                             pk=subject_id, teacher__user=request.user)


def _subject_enrollments(subject):
    return Enrollment.objects.filter(subject=subject).select_related("student").order_by(
        "student__roll_no")


@role_required("teacher")
def teacher_dashboard(request):
    teacher = Teacher.objects.select_related("department", "user").get(user=request.user)
    subjects = Subject.objects.filter(teacher=teacher).select_related("department").order_by("code")

    cards, student_rows = [], []
    for subject in subjects:
        rows = build_rows(_subject_enrollments(subject))
        cards.append({"subject": subject, "n_students": len(rows), **summarise(rows)})
        student_rows.extend(rows)

    totals = summarise(student_rows)
    return render(request, "teacher/dashboard.html", {
        "teacher": teacher,
        "cards": cards,
        "student_rows": student_rows,
        "totals": totals,
        "n_students": len({r["student"].pk for r in student_rows}),
        "attendance_min": ATTENDANCE_MIN,
    })


@role_required("teacher")
def teacher_subject(request, subject_id):
    subject = _teacher_subject(request, subject_id)
    rows = build_rows(_subject_enrollments(subject))
    return render(request, "teacher/subject_detail.html", {
        "subject": subject,
        "rows": rows,
        "exams": EXAMS,
        "totals": summarise(rows),
        "attendance_min": ATTENDANCE_MIN,
    })


@role_required("teacher")
def teacher_marks(request, subject_id):
    subject = _teacher_subject(request, subject_id)
    enrollments = _subject_enrollments(subject)

    if request.method == "POST":
        form = MarksEntryForm(enrollments, request.POST)
        if form.is_valid():
            exam = form.cleaned_data["exam_type"]
            maximum = form.cleaned_data["max_marks"]
            with transaction.atomic():
                for enr, value in form.marks_to_save():
                    Mark.objects.update_or_create(
                        enrollment=enr, exam_type=exam,
                        defaults={"marks_obtained": value, "max_marks": maximum})
            messages.success(request, f"{exam} marks saved for {len(form.marks_to_save())} "
                                      f"student(s) in {subject.code}.")
            return redirect("teacher_subject", subject_id=subject.pk)
        messages.error(request, "Marks were not saved. Please fix the highlighted errors.")
        exam = request.POST.get("exam_type", EXAMS[0])
    else:
        exam = request.GET.get("exam", EXAMS[0])
        if exam not in EXAMS:
            exam = EXAMS[0]
        existing = {m.enrollment_id: m for m in
                    Mark.objects.filter(enrollment__in=enrollments, exam_type=exam)}
        initial = {"exam_type": exam, "max_marks": 100}
        for enr_id, mark in existing.items():
            initial[f"marks_{enr_id}"] = mark.marks_obtained
            initial["max_marks"] = mark.max_marks
        form = MarksEntryForm(enrollments, initial=initial)

    return render(request, "teacher/marks_form.html", {
        "subject": subject, "form": form, "exam": exam, "exams": EXAMS})


@role_required("teacher")
def teacher_attendance(request, subject_id):
    subject = _teacher_subject(request, subject_id)
    enrollments = _subject_enrollments(subject)

    if request.method == "POST":
        form = AttendanceForm(enrollments, request.POST)
        if form.is_valid():
            day = form.cleaned_data["date"]
            with transaction.atomic():
                for enr, status in form.statuses():
                    Attendance.objects.update_or_create(
                        enrollment=enr, date=day, defaults={"status": status})
            messages.success(request, f"Attendance for {day:%d %b %Y} saved for "
                                      f"{subject.code} ({len(form.statuses())} students).")
            return redirect("teacher_subject", subject_id=subject.pk)
        messages.error(request, "Attendance was not saved. Please fix the highlighted errors.")
    else:
        try:
            day = date.fromisoformat(request.GET.get("date", ""))
        except ValueError:
            day = date.today()
        if day > date.today():
            day = date.today()
        existing = {a.enrollment_id: a.status for a in
                    Attendance.objects.filter(enrollment__in=enrollments, date=day)}
        initial = {"date": day}
        for enr in enrollments:
            initial[f"status_{enr.pk}"] = existing.get(enr.pk, "P")
        form = AttendanceForm(enrollments, initial=initial)

    return render(request, "teacher/attendance_form.html", {
        "subject": subject, "form": form})


# --------------------------------------------------------------------------
# Student dashboard
# --------------------------------------------------------------------------
@role_required("student")
def student_dashboard(request):
    student = get_object_or_404(Student.objects.select_related("department", "user"),
                                user=request.user)
    rows = build_rows(student.enrollment_set.order_by("subject__code"))
    summary = summarise(rows)
    recent = Attendance.objects.filter(enrollment__student=student).select_related(
        "enrollment__subject").order_by("-date", "enrollment__subject__code")[:10]
    return render(request, "student/dashboard.html", {
        "student": student,
        "rows": rows,
        "summary": summary,
        "overall_grade": grade_for(summary["avg_pct"]),
        "passed": sum(1 for r in rows if r["result"] == "Pass"),
        "failed": sum(1 for r in rows if r["result"] == "Fail"),
        "exams": EXAMS,
        "recent_attendance": recent,
        "attendance_min": ATTENDANCE_MIN,
    })



# --------------------------------------------------------------------------
# Dynamic student search (page + JSON endpoint used by fetch())
# --------------------------------------------------------------------------
SEARCH_LIMIT = 20


@role_required("admin")
def student_search(request):
    """Page with the search box. Results are loaded by static/js/main.js via fetch()."""
    return render(request, "admin_panel/student_search.html", {
        "api_url": reverse("student_search_api"),
        "limit": SEARCH_LIMIT,
    })


def student_search_api(request):
    """GET ?q=<name or roll number> -> JSON. Always JSON (also for auth errors), never a redirect."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Please sign in again."}, status=401)
    if get_role(request.user) != "admin":
        return JsonResponse({"error": "You do not have permission to search students."}, status=403)
    if request.method != "GET":
        return JsonResponse({"error": "Only GET is allowed."}, status=405)

    query = request.GET.get("q", "").strip()
    if not query:
        return JsonResponse({"query": "", "count": 0, "total": 0, "results": []})
    if len(query) > 100:
        return JsonResponse({"error": "Search text is too long (max 100 characters)."}, status=400)

    matches = Student.objects.filter(
        Q(student_name__icontains=query) | Q(roll_no__icontains=query)
    ).select_related("department").order_by("roll_no")
    total = matches.count()
    students = list(matches[:SEARCH_LIMIT])

    # one query for all enrollments, then group by student (avoids a query per student)
    by_student = {s.pk: [] for s in students}
    for row in build_rows(Enrollment.objects.filter(student__in=students)):
        by_student[row["student"].pk].append(row)

    results = []
    for s in students:
        rows = by_student[s.pk]
        summary = summarise(rows)
        results.append({
            "id": s.pk,
            "roll_no": s.roll_no,
            "name": s.student_name,
            "email": s.email or "",
            "department": s.department.name,
            "semester": s.semester,
            "status": s.status,
            "subjects": len(rows),
            "avg_pct": summary["avg_pct"],
            "grade": grade_for(summary["avg_pct"]),
            "att_pct": summary["att_pct"],
            "att_low": summary["att_pct"] is not None and summary["att_pct"] < ATTENDANCE_MIN,
            "detail_url": reverse("manage_detail", args=["students", s.pk]),
        })
    return JsonResponse({"query": query, "count": len(results), "total": total, "results": results})


# Fields whose uniqueness can be checked live from the forms: (record type, field) -> (model, column)
UNIQUE_FIELDS = {
    ("students", "roll_no"): (Student, "roll_no"),
    ("students", "email"): (Student, "email"),
    ("teachers", "employee_id"): (Teacher, "employee_id"),
    ("subjects", "code"): (Subject, "code"),
    ("departments", "code"): (Department, "code"),
}


def check_unique(request):
    """GET ?kind=students&field=roll_no&value=R1[&exclude=<pk>] -> {"available": bool}.
    Only a hint for the form; the real check always runs again on the server when saving."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Please sign in again."}, status=401)
    if get_role(request.user) != "admin":
        return JsonResponse({"error": "You do not have permission."}, status=403)
    target = UNIQUE_FIELDS.get((request.GET.get("kind", ""), request.GET.get("field", "")))
    if target is None:
        return JsonResponse({"error": "Unknown field."}, status=400)
    model, column = target
    value = request.GET.get("value", "").strip()
    if not value:
        return JsonResponse({"available": True})
    qs = model.objects.filter(**{f"{column}__iexact": value})
    exclude = request.GET.get("exclude", "")
    if exclude.isdigit():
        qs = qs.exclude(pk=int(exclude))
    return JsonResponse({"available": not qs.exists()})


def csrf_failure(request, reason=""):
    """Friendly page when a form's CSRF token is missing or expired (protection stays ON)."""
    messages.error(request, "Your session or form expired, so nothing was saved. "
                            "Please reload the page and try again.")
    return render(request, "403.html", status=403)
