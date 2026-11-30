"""Admin-only website pages to list, view, add, edit and delete records.

Every page is reached through one URL pattern per action, with the record type in the URL
(`/panel/manage/students/`, `/panel/manage/students/3/edit/` ...). What differs between
record types (queryset, columns, filters, form, delete rules) lives in one small `Entity`
class each, listed in ENTITIES at the bottom of this file. The views use ModelForms and the
ORM only.
"""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import (AttendanceModelForm, DepartmentForm, EnrollmentForm, MarkForm,
                    StudentForm, SubjectForm, TeacherForm)
from .models import (Attendance, Department, Enrollment, Mark, Student, Subject,
                     Teacher)
from .utils import build_rows
from .views import role_required

PAGE_SIZE = 15
SEMESTERS = [(i, f"Semester {i}") for i in range(1, 9)]


def pct_text(value):
    return "-" if value is None else f"{value}%"


def department_choices():
    return [(d.pk, d.name) for d in Department.objects.order_by("name")]


def subject_choices():
    return [(s.pk, f"{s.code} - {s.name}") for s in Subject.objects.order_by("code")]


# ==========================================================================
# Entity descriptions
# ==========================================================================
class Entity:
    kind = ""                 # the word used in the URL
    label = ""                # singular, for messages and buttons
    plural = ""               # page title
    model = None
    form_class = None
    has_detail = False        # has a read-only detail page
    can_delete = True
    headers = []
    search_fields = []

    def queryset(self):
        return self.model.objects.all()

    def filter_defs(self):
        """[{'name', 'label', 'lookup', 'choices'}]; add 'kind': 'date' for a date box."""
        return []

    def row_cells(self, obj):
        raise NotImplementedError

    def details(self, obj):
        return []

    def sections(self, obj):
        return []

    def blocked_reason(self, obj):
        """A sentence if the record must not be deleted, else None."""
        return None

    def impact(self, obj):
        """Sentences describing what else a delete will remove or change."""
        return []

    def perform_delete(self, obj):
        obj.delete()


class DepartmentEntity(Entity):
    kind, label, plural = "departments", "department", "Departments"
    model, form_class, has_detail = Department, DepartmentForm, True
    headers = ["Code", "Name", "Students", "Teachers", "Subjects"]
    search_fields = ["name", "code"]

    def queryset(self):
        return Department.objects.annotate(
            n_students=Count("student", distinct=True),
            n_teachers=Count("teacher", distinct=True),
            n_subjects=Count("subject", distinct=True)).order_by("name")

    def row_cells(self, d):
        return [d.code, d.name, d.n_students, d.n_teachers, d.n_subjects]

    def details(self, d):
        return [("Name", d.name), ("Code", d.code)]

    def sections(self, d):
        return [
            {"title": "Teachers", "headers": ["Employee ID", "Name"],
             "rows": [{"cells": [t.employee_id, str(t)], "url": reverse("manage_detail", args=["teachers", t.pk])}
                      for t in d.teacher_set.select_related("user").order_by("employee_id")]},
            {"title": "Subjects", "headers": ["Code", "Name", "Semester"],
             "rows": [{"cells": [s.code, s.name, s.semester], "url": reverse("manage_detail", args=["subjects", s.pk])}
                      for s in d.subject_set.order_by("code")]},
            {"title": "Students", "headers": ["Roll no", "Name", "Semester", "Status"],
             "rows": [{"cells": [s.roll_no, s.student_name, s.semester, s.status],
                       "url": reverse("manage_detail", args=["students", s.pk])}
                      for s in d.student_set.order_by("roll_no")]},
        ]

    def blocked_reason(self, d):
        parts = []
        for word, count in (("student", d.student_set.count()), ("teacher", d.teacher_set.count()),
                            ("subject", d.subject_set.count())):
            if count:
                parts.append(f"{count} {word}{'s' if count != 1 else ''}")
        if parts:
            return (f"“{d}” cannot be deleted while it still has {', '.join(parts)}. "
                    f"Move or delete those first.")
        return None


class TeacherEntity(Entity):
    kind, label, plural = "teachers", "teacher", "Teachers"
    model, form_class, has_detail = Teacher, TeacherForm, True
    headers = ["Employee ID", "Name", "Username", "Department", "Subjects"]
    search_fields = ["employee_id", "user__first_name", "user__last_name", "user__username"]

    def queryset(self):
        return Teacher.objects.select_related("user", "department").annotate(
            n_subjects=Count("subject")).order_by("employee_id")

    def filter_defs(self):
        return [{"name": "department", "label": "Department", "lookup": "department_id",
                 "choices": department_choices()}]

    def row_cells(self, t):
        return [t.employee_id, str(t), t.user.username, t.department.name, t.n_subjects]

    def details(self, t):
        return [("Name", str(t)), ("Employee ID", t.employee_id), ("Username", t.user.username),
                ("Email", t.user.email or "-"), ("Department", t.department.name)]

    def sections(self, t):
        rows = [{"cells": [s.code, s.name, s.semester, s.n],
                 "url": reverse("manage_detail", args=["subjects", s.pk])}
                for s in t.subject_set.annotate(n=Count("enrollment")).order_by("code")]
        return [{"title": "Subjects taught", "headers": ["Code", "Name", "Semester", "Students"],
                 "rows": rows}]

    def impact(self, t):
        out = ["The teacher's login account will also be deleted."]
        n = t.subject_set.count()
        if n:
            out.append(f"{n} subject{'s' if n != 1 else ''} will become unassigned. "
                       f"Marks and attendance are kept.")
        return out

    def perform_delete(self, t):
        t.user.delete()       # removes the Teacher row too; subjects become unassigned


class StudentEntity(Entity):
    kind, label, plural = "students", "student", "Students"
    model, form_class, has_detail = Student, StudentForm, True
    headers = ["Roll no", "Name", "Department", "Semester", "Status", "Login"]
    search_fields = ["roll_no", "student_name", "email", "department__name"]

    def queryset(self):
        return Student.objects.select_related("department", "user").order_by("roll_no")

    def filter_defs(self):
        return [
            {"name": "department", "label": "Department", "lookup": "department_id",
             "choices": department_choices()},
            {"name": "semester", "label": "Semester", "lookup": "semester", "choices": SEMESTERS},
            {"name": "status", "label": "Status", "lookup": "status", "choices": Student.Status.choices},
        ]

    def row_cells(self, s):
        return [s.roll_no, s.student_name, s.department.name, s.semester, s.status,
                s.user.username if s.user else "none"]

    def details(self, s):
        return [("Name", s.student_name), ("Roll number", s.roll_no), ("Email", s.email or "-"),
                ("Department", s.department.name), ("Semester", s.semester), ("Status", s.status),
                ("Admission date", s.admission_date.strftime("%d %b %Y")),
                ("Login username", s.user.username if s.user else "No login")]

    def sections(self, s):
        rows = [{"cells": [r["subject"].code, r["subject"].name, r["enrollment"].academic_year,
                           pct_text(r["pct"]), r["grade"], pct_text(r["att_pct"])],
                 "url": reverse("manage_detail", args=["subjects", r["subject"].pk])}
                for r in build_rows(s.enrollment_set.order_by("subject__code"))]
        return [{"title": "Enrollments, marks and attendance",
                 "headers": ["Subject", "Name", "Year", "Marks", "Grade", "Attendance"],
                 "rows": rows,
                 "action": {"label": "+ Enroll in a subject",
                            "url": f"{reverse('manage_add', args=['enrollments'])}?student={s.pk}"}}]

    def impact(self, s):
        out = []
        n_enr = s.enrollment_set.count()
        if n_enr:
            n_marks = Mark.objects.filter(enrollment__student=s).count()
            n_att = Attendance.objects.filter(enrollment__student=s).count()
            out.append(f"{n_enr} enrollment(s), {n_marks} mark record(s) and {n_att} attendance "
                       f"record(s) will be permanently deleted.")
        if s.user:
            out.append("The student's login account will also be deleted.")
        return out

    def perform_delete(self, s):
        user = s.user
        s.delete()            # cascades to enrollments, marks and attendance
        if user:
            user.delete()


class SubjectEntity(Entity):
    kind, label, plural = "subjects", "subject", "Subjects"
    model, form_class, has_detail = Subject, SubjectForm, True
    headers = ["Code", "Name", "Credits", "Semester", "Department", "Teacher"]
    search_fields = ["code", "name", "department__name", "teacher__user__first_name",
                     "teacher__user__last_name"]

    def queryset(self):
        return Subject.objects.select_related("department", "teacher__user").order_by("code")

    def filter_defs(self):
        return [
            {"name": "department", "label": "Department", "lookup": "department_id",
             "choices": department_choices()},
            {"name": "semester", "label": "Semester", "lookup": "semester", "choices": SEMESTERS},
        ]

    def row_cells(self, s):
        return [s.code, s.name, s.credits, s.semester, s.department.name,
                str(s.teacher) if s.teacher else "Unassigned"]

    def details(self, s):
        return [("Code", s.code), ("Name", s.name), ("Credits", s.credits), ("Semester", s.semester),
                ("Department", s.department.name),
                ("Teacher", str(s.teacher) if s.teacher else "Unassigned")]

    def sections(self, s):
        rows = [{"cells": [r["student"].roll_no, r["student"].student_name, r["enrollment"].academic_year,
                           pct_text(r["pct"]), r["grade"], pct_text(r["att_pct"])],
                 "url": reverse("manage_detail", args=["students", r["student"].pk])}
                for r in build_rows(s.enrollment_set.order_by("student__roll_no"))]
        return [{"title": "Enrolled students",
                 "headers": ["Roll no", "Name", "Year", "Marks", "Grade", "Attendance"],
                 "rows": rows,
                 "action": {"label": "+ Enroll a student",
                            "url": f"{reverse('manage_add', args=['enrollments'])}?subject={s.pk}"}}]

    def impact(self, s):
        n_enr = s.enrollment_set.count()
        if not n_enr:
            return []
        n_marks = Mark.objects.filter(enrollment__subject=s).count()
        n_att = Attendance.objects.filter(enrollment__subject=s).count()
        return [f"{n_enr} enrollment(s), {n_marks} mark record(s) and {n_att} attendance "
                f"record(s) will be permanently deleted."]


class EnrollmentEntity(Entity):
    kind, label, plural = "enrollments", "enrollment", "Enrollments"
    model, form_class = Enrollment, EnrollmentForm
    headers = ["Student", "Subject", "Academic year"]
    search_fields = ["student__roll_no", "student__student_name", "subject__code", "subject__name"]

    def queryset(self):
        return Enrollment.objects.select_related("student", "subject").order_by(
            "student__roll_no", "subject__code")

    def filter_defs(self):
        years = Enrollment.objects.order_by("academic_year").values_list(
            "academic_year", flat=True).distinct()
        return [
            {"name": "subject", "label": "Subject", "lookup": "subject_id", "choices": subject_choices()},
            {"name": "year", "label": "Academic year", "lookup": "academic_year",
             "choices": [(y, y) for y in years]},
        ]

    def row_cells(self, e):
        return [str(e.student), str(e.subject), e.academic_year]

    def blocked_reason(self, e):
        n_marks, n_att = e.mark_set.count(), e.attendance_set.count()
        if n_marks or n_att:
            return (f"This enrollment already has {n_marks} mark record(s) and {n_att} attendance "
                    f"record(s), so it cannot be deleted. Edit it instead.")
        return None


class MarkEntity(Entity):
    kind, label, plural = "marks", "mark", "Marks"
    model, form_class, can_delete = Mark, MarkForm, False
    headers = ["Student", "Subject", "Exam", "Marks", "Out of", "%"]
    search_fields = ["enrollment__student__roll_no", "enrollment__student__student_name",
                     "enrollment__subject__code"]

    def queryset(self):
        return Mark.objects.select_related("enrollment__student", "enrollment__subject").order_by(
            "enrollment__student__roll_no", "enrollment__subject__code", "exam_type")

    def filter_defs(self):
        return [
            {"name": "subject", "label": "Subject", "lookup": "enrollment__subject_id",
             "choices": subject_choices()},
            {"name": "exam", "label": "Exam", "lookup": "exam_type", "choices": Mark.Exam.choices},
        ]

    def row_cells(self, m):
        pct = round(float(m.marks_obtained) * 100 / float(m.max_marks), 1) if m.max_marks else None
        return [str(m.enrollment.student), m.enrollment.subject.code, m.exam_type,
                f"{m.marks_obtained:g}", f"{m.max_marks:g}", pct_text(pct)]


class AttendanceEntity(Entity):
    kind, label, plural = "attendance", "attendance record", "Attendance"
    model, form_class, can_delete = Attendance, AttendanceModelForm, False
    headers = ["Student", "Subject", "Date", "Status"]
    search_fields = ["enrollment__student__roll_no", "enrollment__student__student_name",
                     "enrollment__subject__code"]

    def queryset(self):
        return Attendance.objects.select_related(
            "enrollment__student", "enrollment__subject").order_by("-date", "enrollment__student__roll_no")

    def filter_defs(self):
        return [
            {"name": "subject", "label": "Subject", "lookup": "enrollment__subject_id",
             "choices": subject_choices()},
            {"name": "status", "label": "Status", "lookup": "status", "choices": Attendance.State.choices},
            {"name": "date", "label": "Date", "lookup": "date", "kind": "date"},
        ]

    def row_cells(self, a):
        return [str(a.enrollment.student), a.enrollment.subject.code,
                a.date.strftime("%d %b %Y"), a.get_status_display()]


ENTITIES = {e.kind: e for e in (
    DepartmentEntity(), TeacherEntity(), StudentEntity(), SubjectEntity(),
    EnrollmentEntity(), MarkEntity(), AttendanceEntity(),
)}


# ==========================================================================
# Views
# ==========================================================================
def _entity(request, kind):
    entity = ENTITIES.get(kind)
    if entity is None:
        messages.error(request, "Unknown section.")
    return entity


def _error_summary(form):
    n = len(form.errors)
    return (f"Nothing was saved: {n} field{'s' if n != 1 else ''} need{'s' if n == 1 else ''} "
            f"attention. Please fix the highlighted errors.")


def _after_save_url(entity, obj):
    if entity.has_detail:
        return reverse("manage_detail", args=[entity.kind, obj.pk])
    return reverse("manage_list", args=[entity.kind])


@role_required("admin")
def manage_list(request, kind):
    entity = _entity(request, kind)
    if entity is None:
        return redirect("admin_dashboard")

    qs = entity.queryset()
    query = request.GET.get("q", "").strip()
    if query:
        cond = Q()
        for field in entity.search_fields:
            cond |= Q(**{f"{field}__icontains": query})
        qs = qs.filter(cond)

    filters = []
    for f in entity.filter_defs():
        value = request.GET.get(f["name"], "").strip()
        if value:
            try:
                qs = qs.filter(**{f["lookup"]: value})
            except (ValueError, TypeError, ValidationError):
                pass                        # ignore a malformed value typed into the URL
        filters.append({**f, "kind": f.get("kind", "select"), "value": value})

    page = Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page"))
    rows = [{
        "cells": entity.row_cells(obj),
        "detail_url": reverse("manage_detail", args=[kind, obj.pk]) if entity.has_detail else None,
        "edit_url": reverse("manage_edit", args=[kind, obj.pk]),
        "delete_url": reverse("manage_delete", args=[kind, obj.pk]) if entity.can_delete else None,
    } for obj in page]

    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "admin_panel/manage_list.html", {
        "kind": kind, "title": entity.plural, "headers": entity.headers, "rows": rows,
        "page": page, "query": query, "filters": filters, "base_query": params.urlencode(),
        "has_search": bool(entity.search_fields), "total": page.paginator.count,
        "add_url": reverse("manage_add", args=[kind]), "add_label": f"Add {entity.label}",
        "list_url": reverse("manage_list", args=[kind]),
    })


@role_required("admin")
def manage_detail(request, kind, pk):
    entity = _entity(request, kind)
    if entity is None:
        return redirect("admin_dashboard")
    if not entity.has_detail:
        return redirect("manage_list", kind=kind)
    obj = get_object_or_404(entity.queryset(), pk=pk)
    return render(request, "admin_panel/record_detail.html", {
        "kind": kind, "title": str(obj), "verbose_name": entity.label, "object": obj,
        "details": entity.details(obj), "sections": entity.sections(obj),
        "list_url": reverse("manage_list", args=[kind]),
        "edit_url": reverse("manage_edit", args=[kind, obj.pk]),
        "delete_url": reverse("manage_delete", args=[kind, obj.pk]) if entity.can_delete else None,
    })


@role_required("admin")
def manage_add(request, kind):
    entity = _entity(request, kind)
    if entity is None:
        return redirect("admin_dashboard")
    if request.method == "POST":
        form = entity.form_class(request.POST)
        if form.is_valid():
            obj = form.save()
            messages.success(request, f"{entity.label.capitalize()} “{obj}” was added.")
            return redirect(_after_save_url(entity, obj))
        messages.error(request, _error_summary(form))
    else:
        # links such as ?student=3 pre-fill the matching form fields
        initial = {name: request.GET[name] for name in entity.form_class.base_fields
                   if name in request.GET}
        form = entity.form_class(initial=initial)
    return render(request, "admin_panel/record_form.html", {
        "form": form, "kind": kind, "title": f"Add {entity.label}",
        "submit_label": f"Add {entity.label}", "list_url": reverse("manage_list", args=[kind]),
        "cancel_url": reverse("manage_list", args=[kind]),
    })


@role_required("admin")
def manage_edit(request, kind, pk):
    entity = _entity(request, kind)
    if entity is None:
        return redirect("admin_dashboard")
    obj = get_object_or_404(entity.queryset(), pk=pk)
    if request.method == "POST":
        form = entity.form_class(request.POST, instance=obj)
        if form.is_valid():
            obj = form.save()
            messages.success(request, f"{entity.label.capitalize()} “{obj}” was updated.")
            return redirect(_after_save_url(entity, obj))
        messages.error(request, _error_summary(form))
    else:
        form = entity.form_class(instance=obj)
    cancel = _after_save_url(entity, obj)
    return render(request, "admin_panel/record_form.html", {
        "form": form, "kind": kind, "object": obj, "title": f"Edit {entity.label}",
        "submit_label": "Save changes", "list_url": reverse("manage_list", args=[kind]),
        "cancel_url": cancel,
    })


@role_required("admin")
def manage_delete(request, kind, pk):
    entity = _entity(request, kind)
    if entity is None:
        return redirect("admin_dashboard")
    list_url = reverse("manage_list", args=[kind])
    obj = get_object_or_404(entity.queryset(), pk=pk)

    if not entity.can_delete:
        messages.error(request, f"{entity.plural} cannot be deleted from the website. "
                                f"Edit the record instead.")
        return redirect(list_url)
    blocked = entity.blocked_reason(obj)

    if request.method == "POST":
        if blocked:
            messages.error(request, blocked)
            return redirect(list_url)
        name = str(obj)
        try:
            with transaction.atomic():
                entity.perform_delete(obj)
        except ProtectedError:
            messages.error(request, f"“{name}” is still used by other records and cannot be deleted.")
            return redirect(list_url)
        messages.success(request, f"{entity.label.capitalize()} “{name}” was deleted.")
        return redirect(list_url)

    back = reverse("manage_detail", args=[kind, obj.pk]) if entity.has_detail else list_url
    return render(request, "admin_panel/record_confirm_delete.html", {
        "title": f"Delete {entity.label}", "verbose_name": entity.label, "object": obj,
        "blocked": blocked, "impact": entity.impact(obj), "cancel_url": back, "kind": kind,
    })
