from django.urls import path

from . import crud, views

urlpatterns = [
    path('', views.home, name='home'),

    # authentication
    path('login/', views.SignInView.as_view(), name='login'),
    path('logout/', views.sign_out, name='logout'),
    path('password/', views.ChangePasswordView.as_view(), name='password_change'),
    path('dashboard/', views.dashboard, name='dashboard'),

    # admin dashboard
    path('panel/', views.admin_dashboard, name='admin_dashboard'),
    # website CRUD for admins: list, view, add, edit, delete (kind = students, teachers, ...)
    path('panel/manage/<str:kind>/', crud.manage_list, name='manage_list'),
    path('panel/manage/<str:kind>/add/', crud.manage_add, name='manage_add'),
    path('panel/manage/<str:kind>/<int:pk>/', crud.manage_detail, name='manage_detail'),
    path('panel/manage/<str:kind>/<int:pk>/edit/', crud.manage_edit, name='manage_edit'),
    path('panel/manage/<str:kind>/<int:pk>/delete/', crud.manage_delete, name='manage_delete'),

    # dynamic student search (page + JSON endpoint)
    path('panel/search/', views.student_search, name='student_search'),
    path('panel/search/api/', views.student_search_api, name='student_search_api'),

    path('panel/check-unique/', views.check_unique, name='check_unique'),

    # teacher dashboard
    path('teacher/', views.teacher_dashboard, name='teacher_dashboard'),
    path('teacher/subject/<int:subject_id>/', views.teacher_subject, name='teacher_subject'),
    path('teacher/subject/<int:subject_id>/marks/', views.teacher_marks, name='teacher_marks'),
    path('teacher/subject/<int:subject_id>/attendance/', views.teacher_attendance,
         name='teacher_attendance'),

    # student dashboard
    path('student/', views.student_dashboard, name='student_dashboard'),
]
