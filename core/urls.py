from django.urls import path
from . import views

app_name = 'core'

urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path("login/", views.login_view, name="login"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),
    path('book-token/', views.book_token, name='book_token'),
    path('live-queue/<int:clinic_id>/', views.live_queue_status, name='live_queue_status'),
    path('clinic/', views.clinic_panel, name='clinic_panel'),
    path('clinic/<int:clinic_id>/next-token/', views.next_token, name='next_token'),
    path('clinic/<int:clinic_id>/emergency-token/', views.add_emergency_token, name='add_emergency_token'),
    path('clinic/<int:clinic_id>/toggle-status/', views.toggle_clinic_status, name='toggle_clinic_status'),
    path('pharmacy/', views.pharmacy_panel, name='pharmacy_panel'),
    path('pharmacy/add-stock/', views.add_stock_item, name='add_stock_item'),
    path('pharmacy/adjust-stock/<int:stock_id>/<str:action>/', views.adjust_stock, name='adjust_stock'),
    path('reserve/<int:stock_id>/', views.reserve_stock, name='reserve_stock'),
    path('reservation/<int:res_id>/<str:action>/', views.handle_reservation, name='handle_reservation'),
    path('admin-panel/', views.admin_panel, name='admin_panel'),
    path('admin-panel/verify/<str:entity_type>/<int:entity_id>/', views.verify_entity, name='verify_entity'),
    path("clinic/<int:clinic_id>/display/", views.clinic_display, name="clinic_display"),
    path("admin-panel/export-csv/", views.export_report_csv, name="export_report_csv"),
]