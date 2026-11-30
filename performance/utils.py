"""Helpers shared by the admin, teacher and student views."""
from django.db.models import Sum

from .models import Attendance, Mark, Student, Teacher

PASS_PERCENT = 40          # overall % needed to pass a subject
ATTENDANCE_MIN = 75        # attendance % below this is flagged
GRADE_SCALE = [(90, "A+"), (80, "A"), (70, "B"), (60, "C"), (50, "D"), (0, "F")]
EXAMS = [value for value, _label in Mark.Exam.choices]


def percent(part, whole):
    """Return part/whole as a percentage rounded to 1 decimal (None if whole is 0)."""
    if not whole:
        return None
    return round(float(part) * 100 / float(whole), 1)


def grade_for(pct):
    if pct is None:
        return "-"
    for floor, letter in GRADE_SCALE:
        if pct >= floor:
            return letter
    return "F"


def get_role(user):
    """'admin', 'teacher', 'student' or None for the logged-in user."""
    if not user.is_authenticated:
        return None
    if user.is_superuser or user.is_staff:
        return "admin"
    if Teacher.objects.filter(user=user).exists():
        return "teacher"
    if Student.objects.filter(user=user).exists():
        return "student"
    return None


def build_rows(enrollments):
    """One dict per enrollment with marks, grade, result and attendance figures."""
    enrollments = enrollments.select_related(
        "student", "student__department", "subject", "subject__teacher__user"
    ).prefetch_related("mark_set", "attendance_set")
    rows = []
    for enr in enrollments:
        marks = {m.exam_type: m for m in enr.mark_set.all()}
        obtained = sum(m.marks_obtained for m in marks.values())
        maximum = sum(m.max_marks for m in marks.values())
        pct = percent(obtained, maximum)

        if len(marks) == len(EXAMS):
            result = "Pass" if pct >= PASS_PERCENT else "Fail"
        elif marks:
            result = "In progress"
        else:
            result = "Pending"

        statuses = [a.status for a in enr.attendance_set.all()]
        present, late, absent = statuses.count("P"), statuses.count("L"), statuses.count("A")
        total = len(statuses)
        att_pct = percent(present + late, total)

        rows.append({
            "enrollment": enr,
            "student": enr.student,
            "subject": enr.subject,
            "marks": {exam: marks.get(exam) for exam in EXAMS},
            "obtained": obtained,
            "maximum": maximum,
            "pct": pct,
            "grade": grade_for(pct),
            "result": result,
            "present": present,
            "late": late,
            "absent": absent,
            "att_total": total,
            "att_pct": att_pct,
            "att_low": att_pct is not None and att_pct < ATTENDANCE_MIN,
        })
    return rows


def summarise(rows):
    """Average mark % and overall attendance % for a list of build_rows() dicts."""
    pcts = [r["pct"] for r in rows if r["pct"] is not None]
    attended = sum(r["present"] + r["late"] for r in rows)
    sessions = sum(r["att_total"] for r in rows)
    return {
        "avg_pct": round(sum(pcts) / len(pcts), 1) if pcts else None,
        "att_pct": percent(attended, sessions),
        "records": sessions,
    }


def overall_marks_percent(**filters):
    agg = Mark.objects.filter(**filters).aggregate(o=Sum("marks_obtained"), m=Sum("max_marks"))
    return percent(agg["o"] or 0, agg["m"])


def overall_attendance_percent(**filters):
    qs = Attendance.objects.filter(**filters)
    total = qs.count()
    return percent(qs.exclude(status="A").count(), total)
