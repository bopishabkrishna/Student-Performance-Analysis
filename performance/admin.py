from django.contrib import admin
from .models import Department, Teacher, Student, Subject, Enrollment, Mark, Attendance


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('roll_no', 'student_name', 'department', 'semester', 'status')
    search_fields = ('student_name', 'roll_no')
    list_filter = ('department', 'semester', 'status')


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')


@admin.register(Teacher)
class TeacherAdmin(admin.ModelAdmin):
    list_display = ('employee_id', 'user', 'department')
    list_filter = ('department',)


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'credits', 'semester', 'department', 'teacher')
    list_filter = ('department', 'semester')


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ('student', 'subject', 'academic_year')
    list_filter = ('academic_year', 'subject')


@admin.register(Mark)
class MarkAdmin(admin.ModelAdmin):
    list_display = ('enrollment', 'exam_type', 'marks_obtained', 'max_marks')
    list_filter = ('exam_type',)


@admin.register(Attendance)
class AttendanceAdmin(admin.ModelAdmin):
    list_display = ('enrollment', 'date', 'status')
    list_filter = ('status', 'date')
