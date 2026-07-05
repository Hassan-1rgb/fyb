from django.urls import path
from . import views

urlpatterns = [
    # Public Pages
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('contact/', views.contact_us, name='contact_us'),
    path('contact/submit/', views.contact_submission, name='contact_submit'),
    path('global-need/', views.global_need, name='global_need'),
    
    
    # Auth
    path('login/', views.login_view, name='login'),
    path('register/', views.register, name='register'),
    path('logout/', views.user_logout, name='logout'),
    
    # Dashboards
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('donor/dashboard/', views.donor_dashboard, name='donor_dashboard'),
    path('hospital/dashboard/', views.hospital_dashboard, name='hospital_dashboard'),
    
    # Donor Actions
    path('donate/', views.donate_blood, name='donation_form'),
    path(
    'donation/delete/<int:pk>/',views.delete_donation,name='delete_donation'),
    path('blood-requests/', views.blood_requests, name='blood_requests'),
    path('respond/<int:request_id>/', views.respond_to_request, name='respond_to_request'),
    path('request/<int:request_id>/', views.request_detail, name='request_detail'),
    path('donate/success/', views.donation_success, name='donation_success'),
    
    # ✅ NEW: Donation History
    path('donation-history/', views.donation_history_view, name='donation_history'),
    path('donation/<int:pk>/', views.donation_detail_view, name='donation_detail'),
    
    # Appointments
    path('book-appointment/', views.appointment_view, name='book_appointment'),
    path('my-appointments/', views.appointment_history_view, name='appointment_history'),
    path('appointment/<int:pk>/', views.appointment_detail_view, name='appointment_detail'),
    path('appointment/<int:pk>/cancel/', views.cancel_appointment_view, name='cancel_appointment'),

    #blood request system
    path('hospital/request/create/<int:patient_id>/', views.create_blood_request, name='create_blood_request_for_patient'),

    path('hospital/request/create/', views.create_blood_request, name='create_blood_request'),
    path('hospital/request/urgent/', views.urgent_blood_request, name='urgent_blood_request'),
    path('hospital/request/tracker/', views.request_tracker, name='request_tracker'),
    path('hospital/request/tracker/<int:request_id>/', views.request_tracker, name='request_detail'),
    path('hospital/blood-request-history/',views.hospital_blood_request_history,name='hospital_blood_request_history'),
    path('add-patient/', views.add_patient, name='add_patient'),
    path('hospital/patients/', views.hospital_patient_list, name='hospital_patient_list'),
    path('hospital/patient/<int:pk>/', views.patient_detail_view, name='patient_detail'),
    path('hospital/appointments/', views.hospital_appointment_history, name='hospital_appointment_history'),
    
    
    # NEW: Separate Management Pages
    path('admin/manage-hospitals/', views.manage_hospitals, name='manage_hospitals'),
    path('admin/manage-donors/', views.manage_donors, name='manage_donors'),
    
    # Verification endpoints (AJAX)
    path('admin/toggle-hospital-verification/', views.toggle_hospital_verification, name='toggle_hospital_verification'),
    path('admin/toggle-donor-verification/', views.toggle_donor_verification, name='toggle_donor_verification'),
    path('add-hospital/', views.add_hospital, name='add_hospital'),
    path('add-donor/', views.add_donor, name='add_donor'),

]   