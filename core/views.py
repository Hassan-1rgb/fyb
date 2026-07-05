# ════════════════════════════════════════════════════════════════════
# 📦 IMPORTS - All dependencies consolidated here
# ════════════════════════════════════════════════════════════════════

# Django Core
from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, HttpResponseForbidden
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth import (
    authenticate, login, logout,
    get_user_model
)
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Sum, Count
from django.core.exceptions import ValidationError

# Python Standard Library
from datetime import date, datetime, timedelta
import json
import secrets
import string
import traceback

# App-specific Imports
from .forms import (
    UserRegisterForm, DonorForm, HospitalForm,
    ContactForm, DonationForm, AppointmentForm
)
from .models import (
    BloodRequest, Donation, Appointment, Hospital,
    UrgentBloodRequest, Donor, Patient
)

# Messages framework
from django.contrib import messages


# ════════════════════════════════════════════════════════════════════
# 🔀 REDIRECT HELPERS
# ════════════════════════════════════════════════════════════════════

def redirect_user_dashboard(user):
    """Redirect user based on their role"""
    if user.role == 'admin':
        return redirect('admin_dashboard')
    elif user.role == 'donor':
        return redirect('donor_dashboard')
    elif user.role == 'hospital':
        return redirect('hospital_dashboard')
    return redirect('home')


# ════════════════════════════════════════════════════════════════════
# 🏠 PUBLIC PAGES
# ════════════════════════════════════════════════════════════════════

def home(request):
    """
    Home/Landing page
    SECURITY: Users MUST logout before accessing this page
    If logged-in user tries to access /home, they're redirected to dashboard
    """
    # Check if user is authenticated
    if request.user.is_authenticated:
        # Redirect based on role
        if hasattr(request.user, 'role'):
            if request.user.role == 'admin':
                return redirect('admin_dashboard')
            elif request.user.role == 'donor':
                return redirect('donor_dashboard')
            else:
                return redirect('home')  # Default fallback
        
        # If no role attribute, check superuser or redirect to login
        if request.user.is_superuser:
            return redirect('admin_dashboard')
        else:
            # Force logout if somehow authenticated but invalid session
            from django.contrib.auth import logout
            logout(request)
            return redirect('login')
    
    # Not authenticated - show home/landing page
    return render(request, 'home.html')


def global_need(request):
    return render(request, 'global_need.html')


def about(request):
    return render(request, 'about.html')


def contact_us(request):
    form = ContactForm()
    return render(request, 'contact_us.html', {'form': form})


def contact_submission(request):
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            return JsonResponse({'status': 'success', 'message': 'Message sent successfully!'})
        else:
            return JsonResponse({'status': 'error', 'errors': form.errors}, status=400)
    return JsonResponse({'status': 'error', 'message': 'Invalid request'}, status=400)




# ════════════════════════════════════════════════════════════════════
# 🔐 AUTH VIEWS (Login / Register / Logout)
# ════════════════════════════════════════════════════════════════════

def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            return redirect_user_dashboard(user)
        else:
            return render(request, 'login.html', {'error': 'Invalid credentials'})

    return render(request, 'login.html')


@login_required(login_url='login')
def user_logout(request):
    logout(request)
    return redirect('home')


def register(request):
    user_form = UserRegisterForm()
    donor_form = DonorForm()
    hospital_form = HospitalForm()
    role = request.GET.get('role')
    error = None

    if request.method == 'POST':
        role = request.POST.get('role')
        user_form = UserRegisterForm(request.POST)

        if role == 'donor':
            donor_form = DonorForm(request.POST)

            if user_form.is_valid() and donor_form.is_valid():
                user = user_form.save(commit=False)
                user.role = 'donor'
                user.save()

                donor = donor_form.save(commit=False)
                donor.user = user
                donor.save()

                login(request, user)
                return redirect('donor_dashboard')

        elif role == 'hospital':
            hospital_form = HospitalForm(request.POST)

            if user_form.is_valid() and hospital_form.is_valid():
                hospital = hospital_form.save(commit=False)
                hospital_name = hospital.hospital_name

                if User.objects.filter(username=hospital_name).exists():
                    error = "Hospital name already exists!"
                else:
                    user = user_form.save(commit=False)
                    user.username = hospital_name
                    user.role = 'hospital'
                    user.save()

                    hospital.user = user
                    hospital.save()

                    login(request, user)
                    return redirect('hospital_dashboard')

        else:
            error = "Please select a role."

    context = {
        'user_form': user_form,
        'donor_form': donor_form,
        'hospital_form': hospital_form,
        'role': role,
        'error': error,
    }

    return render(request, 'register.html', context)


# ════════════════════════════════════════════════════════════════════
# 🩸 DONOR DASHBOARD & DONATION VIEWS
# ════════════════════════════════════════════════════════════════════

@login_required(login_url='login')
def donor_dashboard(request):
    """Main donor dashboard with stats and quick actions"""
    if request.user.role != 'donor':
        return redirect_user_dashboard(request.user)

    donor = getattr(request.user, 'donor', None)
    if not donor:
        return redirect('home')

    # Toggle availability
    if request.method == 'POST' and 'toggle_available' in request.POST:
        donor.is_available = not donor.is_available
        donor.save()
        return redirect('donor_dashboard')

    # Accept a blood request
    if request.method == 'POST' and 'accept_request' in request.POST:
        request_id = request.POST.get('request_id')
        blood_req = BloodRequest.objects.filter(id=request_id, status='pending').first()
        if blood_req:
            blood_req.status = 'accepted'
            blood_req.accepted_by = donor
            blood_req.save()
        return redirect('donor_dashboard')

    # Matching blood requests
    available_requests = []
    if donor.is_available:
        available_requests = BloodRequest.objects.filter(
            blood_group=donor.blood_group,
            status='pending'
        )[:10]

    # ✅ Get full donation history for stats
    all_donations = Donation.objects.filter(donor=donor).order_by('-donated_at')
    donation_history = all_donations[:10]  # Recent 10 for dashboard

    # Computed stats
    total_donations = all_donations.count()
    total_units = all_donations.aggregate(total=Sum('units_donated'))['total'] or 0
    
    last_donation_date = None
    days_since_last = None
    if total_donations > 0:
        last_donation_obj = all_donations.first()
        last_donation_date = last_donation_obj.donated_at.strftime('%b %d, %Y')
        days_since_last = (date.today() - last_donation_obj.donated_at.date()).days

    # Eligibility check
    can_donate = True
    next_eligible = None
    if donor.last_donated:
        days_since = (date.today() - donor.last_donated).days
        if days_since < 56:
            can_donate = False
            next_eligible = (donor.last_donated + timedelta(days=56)).strftime('%b %d, %Y')

    # ✅ Appointments count
    today = date.today()
    upcoming_appointments = Appointment.objects.filter(
        user=request.user,
        appointment_date__gte=today
    ).count()
    
    total_appointments = Appointment.objects.filter(
        user=request.user
    ).count()

    return render(request, 'donor_dashboard.html', {
        'donor': donor,
        'available_requests': available_requests,
        'donation_history': donation_history,
        'total_donations': total_donations,
        'total_units': total_units,
        'last_donation_date': last_donation_date,
        'days_since_last': days_since_last,
        'can_donate': can_donate,
        'next_eligible': next_eligible,
        'upcoming_appointments': upcoming_appointments,
        'total_appointments': total_appointments,
    })


@login_required(login_url='login')
def donate_blood(request):
    """Record a new blood donation"""
    try:
        donor = request.user.donor
    except Exception:
        messages.error(request, "You are not registered as a donor.")
        return redirect('home')

    initial_data = {
        'full_name': f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username,
        'email': request.user.email,
        'phone': getattr(donor, 'phone', ''),
        'address': getattr(donor, 'address', ''),
        'blood_group': str(getattr(donor, 'blood_group', '')).strip(),
        'height': getattr(donor, 'height', None),
        'weight': getattr(donor, 'weight', None),
    }

    if request.method == 'POST':
        form = DonationForm(request.POST)
        if form.is_valid():
            donation = form.save(commit=False)
            donation.donor = donor
            
            # Save selected hospital from form
            donation.hospital = form.cleaned_data.get('hospital')
            
            # Handle medical history (list field)
            donation.medical_history = form.cleaned_data.get('medical_history', [])
            
            # Handle is_healthy boolean
            donation.is_healthy = form.cleaned_data.get('is_healthy', True)
            
            # Handle blood group
            donation.blood_group = form.cleaned_data.get('blood_group', donor.blood_group)
            
            donation.save()
            
            # Update donor's last_donated date
            donor.last_donated = date.today()
            donor.save()
            
            messages.success(request, "🩸 Donation recorded successfully! Thank you for saving lives!")
            return redirect('donation_success')
    else:
        form = DonationForm(initial=initial_data)

    context = {
        'form': form,
        'donor_blood_group': getattr(donor, 'blood_group', 'N/A'),
        'hospitals_count': len(form.fields['hospital'].queryset) if hasattr(form.fields.get('hospital'), 'queryset') else 0,
    }
    
    return render(request, 'donation_form.html', context)


@login_required(login_url='login')
def donation_success(request):
    """Display success page after donation"""
    return render(request, 'donation_success.html')


# ════════════════════════════════════════════════════════════════════
# 📊 DONATION HISTORY VIEWS (NEW!)
# ════════════════════════════════════════════════════════════════════

@login_required(login_url='login')
def donation_history_view(request):
    """Display complete donation history with stats and filtering"""
    
    # Get all donations for current user
    donations = Donation.objects.filter(donor=request.user.donor).order_by('-donated_at')
    
    # Calculate statistics
    total_donations = donations.count()
    total_units = donations.aggregate(total=Sum('units_donated'))['total'] or 0
    
    # Blood group breakdown
    blood_group_stats = donations.values('blood_group').annotate(
        count=Count('id')
    ).order_by('-count')
    
    # Last donation info
    last_donation = donations.first()
    days_since_last = None
    if last_donation:
        days_since_last = (date.today() - last_donation.donated_at.date()).days
    
    # Filter by time period
    filter_period = request.GET.get('period', 'all')
    today = date.today()
    
    if filter_period == 'this_month':
        start_of_month = today.replace(day=1)
        donations = donations.filter(donated_at__date__gte=start_of_month)
    elif filter_period == 'last_3_months':
        three_months_ago = today - timedelta(days=90)
        donations = donations.filter(donated_at__date__gte=three_months_ago)
    elif filter_period == 'this_year':
        start_of_year = today.replace(month=1, day=1)
        donations = donations.filter(donated_at__date__gte=start_of_year)
    
    context = {
        'donations': donations,
        'total_donations': total_donations,
        'total_units': total_units,
        'blood_group_stats': blood_group_stats,
        'last_donation': last_donation,
        'days_since_last': days_since_last,
        'filter_period': filter_period,
        'today': today,
    }
    
    return render(request, 'donation_history.html', context)

@login_required(login_url='login')
def donation_detail_view(request, pk):
    """View details of a specific donation"""
    donation = get_object_or_404(Donation, pk=pk, donor=request.user.donor)
    
    context = {
        'donation': donation,
    }
    
    return render(request, 'donation_detail.html', context)

# ════════════════════════════════════════════════════════════════════
# delete 
# ════════════════════════════════════════════════════════════════════

@login_required(login_url='login')
def delete_donation(request, pk):
    donation = get_object_or_404(
        Donation,
        pk=pk,
        donor=request.user.donor
    )

    donation.delete()

    messages.success(request, "Donation record deleted successfully.")
    return redirect('donation_history')

# ════════════════════════════════════════════════════════════════════
# 📅 APPOINTMENT VIEWS
# ════════════════════════════════════════════════════════════════════

@login_required(login_url='login')
def appointment_view(request):
    """Book a new appointment"""
    success = False
    
    # --- FETCH USER DATA FOR PRE-FILLING ---
    user = request.user
    donor = getattr(user, 'donor', None) # Safe access to donor profile
    
    # Prepare initial data
    initial_data = {
        'name': user.get_full_name() or user.username,
        'email': user.email,
        'phone': donor.phone if donor else '',
        'blood_group': donor.blood_group if donor else '',
        'address': donor.address if donor else '',
    }
    # ------------------------------------

    if request.method == 'POST':
        form = AppointmentForm(request.POST, user=request.user)
        
        if form.is_valid():
            appointment = form.save(commit=False)
            appointment.user = request.user
            
            # Ensure blood group is set
            if not appointment.blood_group and donor and donor.blood_group:
                appointment.blood_group = donor.blood_group
            
            # Logic for last donation
            appointment.donated_before = form.cleaned_data['donated_before']
            if not appointment.donated_before:
                appointment.last_donation_date = None
            
            # Weight validation
            weight = form.cleaned_data.get('weight_check')
            if weight and weight < 50:
                form.add_error('weight_check', 'Minimum weight required is 50 kg for blood donation.')
            else:
                try:
                    appointment.save()
                    messages.success(request, "✅ Appointment booked successfully!")
                    success = True
                    # Reset form with initial data on success
                    form = AppointmentForm(initial=initial_data, user=request.user)
                except Exception as e:
                    form.add_error(None, f"Error saving appointment: {str(e)}")
        else:
            # If POST fails, keep user data in form
            form = AppointmentForm(request.POST, initial=initial_data, user=request.user)
    else:
        # GET request: Initialize form with user data
        form = AppointmentForm(initial=initial_data, user=request.user)
    
    min_date = date.today()
    max_date = date.today() + timedelta(days=90)
    
    context = {
        'form': form,
        'success': success,
        'min_date': min_date.strftime('%Y-%m-%d'),
        'max_date': max_date.strftime('%Y-%m-%d'),
    }
    
    return render(request, 'appointment.html', context)

@login_required(login_url='login')
def appointment_history_view(request):
    """Display user's appointment history"""
    
    appointments = Appointment.objects.filter(
        user=request.user
    ).order_by('-appointment_date', '-created_at')
    
    # Filtering
    filter_status = request.GET.get('filter', 'all')
    today = date.today()
    
    if filter_status == 'upcoming':
        appointments = appointments.filter(appointment_date__gte=today)
    elif filter_status == 'past':
        appointments = appointments.filter(appointment_date__lt=today)
    
    context = {
        'appointments': appointments,
        'filter_status': filter_status,
        'total_appointments': appointments.count(),
        'upcoming_count': Appointment.objects.filter(
            user=request.user, 
            appointment_date__gte=today
        ).count(),
        'past_count': Appointment.objects.filter(
            user=request.user, 
            appointment_date__lt=today
        ).count(),
    }
    
    return render(request, 'appointment_history.html', context)


@login_required(login_url='login')
def cancel_appointment_view(request, pk):
    """Cancel an appointment"""
    appointment = get_object_or_404(
        Appointment, 
        pk=pk, 
        user=request.user
    )
    
    if appointment.appointment_date > date.today():
        appointment.delete()
        messages.info(request, "Appointment cancelled successfully.")
        
    return redirect('appointment_history')


@login_required(login_url='login')
def appointment_detail_view(request, pk):
    """View details of a specific appointment"""
    appointment = get_object_or_404(
        Appointment, 
        pk=pk, 
        user=request.user
    )
    
    context = {
        'appointment': appointment,
        'is_upcoming': appointment.appointment_date >= date.today(),
    }
    
    return render(request, 'appointment_detail.html', context)


# ════════════════════════════════════════════════════════════════════
# 🩸 BLOOD REQUESTS VIEW (Enhanced with Filtering)
# ════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════
# 🩸 BLOOD COMPATIBILITY MAPPING
# Key = Donor's blood group → Value = List of blood groups they can donate TO
# ═══════════════════════════════════════════════════════════════
BLOOD_COMPATIBILITY = {
    'O-':  ['O-', 'O+', 'A-', 'A+', 'B-', 'B+', 'AB-', 'AB+'],  # Universal Donor
    'O+':  ['O+', 'A+', 'B+', 'AB+'],
    'A-':  ['A-', 'A+', 'AB-', 'AB+'],
    'A+':  ['A+', 'AB+'],
    'B-':  ['B-', 'B+', 'AB-', 'AB+'],
    'B+':  ['B+', 'AB+'],
    'AB-': ['AB-', 'AB+'],
    'AB+': ['AB+'],
}


@login_required
def blood_requests(request):
    """
    Blood Requests Page View
    - By DEFAULT: Shows only blood requests that match the donor's compatible blood groups
    - Donor can click "All Requests" to see everything
    - All existing filters (status, priority) still work on top of the compatibility filter
    """
    
    # ═══════════════════════════════════════════════════════════════
    # 🔴 Get Donor Profile Object (Required for navbar + compatibility)
    # ═══════════════════════════════════════════════════════════════
    
    try:
        donor = Donor.objects.select_related('user').get(user=request.user)
    except Donor.DoesNotExist:
        donor = None
    
    # ═══════════════════════════════════════════════════════════════
    # 🩸 DETERMINE COMPATIBLE BLOOD GROUPS FOR THIS DONOR
    # ═══════════════════════════════════════════════════════════════
    
    compatible_groups = []
    donor_blood_group = None
    
    if donor and donor.blood_group:
        donor_blood_group = donor.blood_group.upper().strip()
        compatible_groups = BLOOD_COMPATIBILITY.get(donor_blood_group, [])
    
    # ═══════════════════════════════════════════════════════════════
    # 📊 GET FILTER PARAMETERS FROM URL
    # ═══════════════════════════════════════════════════════════════
    
    filter_status = request.GET.get('status', 'all').lower()
    filter_blood = request.GET.get('blood_group', '').upper()
    filter_priority = request.GET.get('priority', 'all').lower()
    show_all = request.GET.get('show_all', '').lower() == 'true'  # NEW: toggle all vs compatible
    
    valid_statuses = ['all', 'pending', 'submitted', 'completed', 'cancelled']
    if filter_status not in valid_statuses:
        filter_status = 'all'
    
    # ═══════════════════════════════════════════════════════════════
    # 🔍 BUILD QUERYSET
    # ═══════════════════════════════════════════════════════════════
    
    requests_qs = BloodRequest.objects.all().select_related(
        'hospital',
        'accepted_by'
    ).order_by('-created_at')
    
    # ─── 🔴 KEY CHANGE: FILTER BY COMPATIBLE BLOOD GROUPS BY DEFAULT ───
    # If donor has a blood group AND "show_all" is NOT explicitly requested,
    # then ONLY show requests for blood groups this donor can donate to.
    if compatible_groups and not show_all:
        requests_qs = requests_qs.filter(blood_group__in=compatible_groups)
    
    # Apply STATUS filter
    if filter_status == 'pending':
        requests_qs = requests_qs.filter(status='pending')
    elif filter_status == 'submitted':
        requests_qs = requests_qs.filter(status='submitted')
    elif filter_status == 'completed':
        requests_qs = requests_qs.filter(status__in=['completed', 'issued'])
    elif filter_status == 'cancelled':
        requests_qs = requests_qs.filter(status='cancelled')
    
    # Apply PRIORITY filter
    if filter_priority == 'emergency':
        requests_qs = requests_qs.filter(priority_level='emergency')
    elif filter_priority == 'urgent':
        requests_qs = requests_qs.filter(priority_level='urgent')
    elif filter_priority == 'routine':
        requests_qs = requests_qs.filter(priority_level='routine')
    
    # Apply BLOOD GROUP filter (manual override from filter bar)
    if filter_blood and filter_blood in ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']:
        requests_qs = requests_qs.filter(blood_group=filter_blood)
    
    # Execute query
    requests = requests_qs[:50]
    
    # ═══════════════════════════════════════════════════════════════
    # 📈 CALCULATE STATISTICS
    # ═══════════════════════════════════════════════════════════════
    
    # Stats should also reflect compatible groups if donor exists
    base_stats_qs = BloodRequest.objects.all()
    if compatible_groups and not show_all:
        base_stats_qs = base_stats_qs.filter(blood_group__in=compatible_groups)
    
    total_requests = base_stats_qs.count()
    
    emergency_count = base_stats_qs.filter(
        priority_level__in=['emergency', 'urgent']
    ).exclude(
        status__in=['completed', 'cancelled', 'issued']
    ).count()
    
    pending_count = base_stats_qs.filter(
        status__in=['pending', 'submitted', 'cross_matching']
    ).count()
    
    completed_count = base_stats_qs.filter(
        status__in=['completed', 'issued']
    ).count()
    
    # Blood group statistics (filtered by compatibility)
    blood_group_stats = base_stats_qs.values('blood_group').annotate(
        count=Count('id')
    ).filter(
        status__in=['pending', 'submitted', 'cross_matching']
    ).order_by('-count')[:8]
    
    # Component type statistics
    component_stats = base_stats_qs.values('component_type').annotate(
        count=Count('id')
    ).order_by('-count')[:5]
    
    # ═══════════════════════════════════════════════════════════════
    # 🎯 BUILD CONTEXT DICTIONARY
    # ═══════════════════════════════════════════════════════════════
    
    context = {
        # User/Donor info
        'donor': donor,
        'user': request.user,
        
        # Main data
        'requests': requests,
        
        # Statistics
        'total_requests': total_requests,
        'emergency_count': emergency_count,
        'pending_count': pending_count,
        'completed_count': completed_count,
        
        # Filter state
        'filter_status': filter_status,
        'filter_blood': filter_blood,
        'filter_priority': filter_priority,
        'show_all': show_all,                        # NEW
        'compatible_groups': compatible_groups,       # NEW
        'donor_blood_group': donor_blood_group,       # NEW
        
        # Summary statistics
        'blood_group_stats': blood_group_stats,
        'component_stats': component_stats,
        
        # Timestamp
        'now': timezone.now(),
    }
    
    return render(request, 'blood_requests.html', context)

@login_required
def respond_to_request(request, request_id):
    """
    Handle donor response to a blood request.
    Shows detailed view of the request and accepts donations.
    """
    donor = get_object_or_404(Donor, user=request.user)
    blood_request = get_object_or_404(
        BloodRequest.objects.select_related('hospital', 'accepted_by'),
        pk=request_id
    )
    
    # Handle POST (Form Submission)
    if request.method == 'POST':
        # Check if request is still available
        if blood_request.accepted_by:
            # Already accepted by someone
            pass
        elif blood_request.status in ['completed', 'cancelled']:
            # Request no longer active
            pass
        else:
            # Process the acceptance
            contact_phone = request.POST.get('contact_phone', '')
            available_date = request.POST.get('available_date', '')
            time_slot = request.POST.get('time_slot', '')
            message = request.POST.get('message', '')
            
            # Update the blood request
            blood_request.accepted_by = donor
            blood_request.status = 'cross_matching'
            
            # Store additional info in metadata_json
            metadata = blood_request.metadata_json or {}
            metadata.update({
                'donor_response': {
                    'contact_phone': contact_phone,
                    'available_date': available_date,
                    'time_slot': time_slot,
                    'message': message,
                    'responded_at': timezone.now().isoformat()
                }
            })
            blood_request.metadata_json = metadata
            blood_request.save()
            
            # TODO: Send notification email to hospital
            # TODO: Create notification for donor
            
            # Redirect to success page or show success message
            from django.contrib import messages
            messages.success(request, f'✅ You have successfully accepted the blood request for {blood_request.patient_name}!')
            
            return redirect('blood_requests')
    
    context = {
        'donor': donor,
        'request_obj': blood_request,  # Using request_obj to avoid conflict with Django's 'request'
        'related_requests': BloodRequest.objects.filter(
            blood_group=blood_request.blood_group
        ).exclude(pk=request_id).exclude(status__in=['completed', 'cancelled'])[:5],
        'now': timezone.now(),
    }
    
    return render(request, 'respond_to_request.html', context)


@login_required  
def request_detail(request, request_id):
    """Display detailed view of a single blood request."""
    donor = get_object_or_404(Donor, user=request.user)
    
    blood_request = get_object_or_404(
        BloodRequest.objects.select_related('hospital', 'accepted_by'),
        pk=request_id
    )
    
    context = {
        'donor': donor,
        'request': blood_request,
        'related_requests': BloodRequest.objects.filter(
            blood_group=blood_request.blood_group
        ).exclude(pk=request_id)[:5],
    }
    
    return render(request, 'request_detail.html', context)


# ════════════════════════════════════════════════════════════════════
# 🏥 HOSPITAL DASHBOARD & MANAGEMENT VIEWS
# ════════════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════
# 🏥 PATIENT MANAGEMENT VIEWS
# ═══════════════════════════════════════════════════════════════

def hospital_blood_request_history(request):
    """
    Hospital Blood Request History View - COMPLETE VERSION
    Displays all blood requests for THIS hospital with statistics & filtering
    
    Template: hospital_blood_request_history.html
    """
    
    # ═══════════════════════════════════════════════════════════════
    # 🔐 AUTHENTICATION CHECK
    # ═══════════════════════════════════════════════════════════════
    
    # Ensure user is logged in as hospital
    if not request.user.is_authenticated:
        from django.contrib import messages
        messages.error(request, "⛔ Please login to access this page.")
        return redirect('login')
    
    if request.user.role != 'hospital':
        from django.contrib import messages
        messages.error(request, "⛔ Access denied. Hospital privileges required.")
        return redirect_user_dashboard(request.user)
    
    # Get hospital object
    try:
        hospital = Hospital.objects.get(user=request.user)
    except Hospital.DoesNotExist:
        from django.contrib import messages
        messages.error(request, "❌ Hospital profile not found.")
        return redirect('home')
    
    # ═══════════════════════════════════════════════════════════════
    # 📊 GET ALL REQUESTS FOR THIS HOSPITAL ONLY
    # ═══════════════════════════════════════════════════════════════
    
    # Main queryset - only THIS hospital's requests
    all_requests = BloodRequest.objects.filter(
        hospital=hospital
    ).select_related(
        'accepted_by',
        'accepted_by__user'
    ).order_by('-created_at')
    
    # ═══════════════════════════════════════════════════════════════
    # 📈 CALCULATE STATISTICS (What your template NEEDS!)
    # ═══════════════════════════════════════════════════════════════
    
    # Total count
    total_requests = all_requests.count()
    
    # Pending count (includes: pending, submitted, draft, cross_matching, ready, issued)
    pending_count = all_requests.filter(
        status__in=['pending', 'submitted', 'draft', 'cross_matching', 'ready', 'issued']
    ).count()
    
    # Completed count
    completed_count = all_requests.filter(
        status='completed'
    ).count()
    
    # Cancelled count
    cancelled_count = all_requests.filter(
        status='cancelled'
    ).count()
    
    # Emergency count (bonus stat for hero section)
    emergency_count = all_requests.filter(
        priority_level='emergency'
    ).exclude(
        status__in=['completed', 'cancelled']
    ).count()
    
    # ═══════════════════════════════════════════════════════════════
    # 🔍 OPTIONAL: URL PARAMETER FILTERING
    # ═══════════════════════════════════════════════════════════════
    
    filter_status = request.GET.get('status', 'all').lower()
    
    # Apply filter if specified in URL
    if filter_status == 'pending':
        all_requests = all_requests.filter(
            status__in=['pending', 'submitted', 'draft', 'cross_matching', 'ready', 'issued']
        )
    elif filter_status == 'completed':
        all_requests = all_requests.filter(status='completed')
    elif filter_status == 'cancelled':
        all_requests = all_requests.filter(status='cancelled')
    # If 'all' or anything else, show everything (no additional filter)
    
    # ═══════════════════════════════════════════════════════════════
    # 🎯 BUILD CONTEXT DICTIONARY (Must match template variables!)
    # ═══════════════════════════════════════════════════════════════
    
    context = {
        # ✅ MAIN DATA (Template expects 'all_requests' NOT 'requests')
        'all_requests': all_requests,
        
        # ✅ STATISTICS FOR HERO BANNER
        'total_requests': total_requests,
        'pending_count': pending_count,
        'completed_count': completed_count,
        'cancelled_count': cancelled_count,
        
        # ✅ BONUS STATS (useful for enhancements)
        'emergency_count': emergency_count,
        
        # ✅ HOSPITAL INFO (for navbar/display)
        'hospital': hospital,
        
        # ✅ TIMESTAMP
        'now': timezone.now(),
    }
    
    # Debug output (remove in production)
    print(f"\n🏥 HOSPITAL BLOOD REQUEST HISTORY DEBUG:")
    print(f"  Hospital: {hospital.hospital_name} (ID: {hospital.id})")
    print(f"  Total Requests: {total_requests}")
    print(f"  Pending: {pending_count}")
    print(f"  Completed: {completed_count}")
    print(f"  Cancelled: {cancelled_count}")
    print(f"  Filtered Count: {all_requests.count()}")
    print(f"  Active Filter: {filter_status}\n")
    
    return render(request, 'hospital_blood_request_history.html', context)




@login_required(login_url='login')
def add_patient(request):
    """
    Add New Patient - Hospital Side
    Complete medical registration form based on handwritten ADD PATIENT form
    """
    if request.user.role.strip().lower() != 'hospital':
        return redirect_user_dashboard(request.user)
    
    try:
        hospital = Hospital.objects.get(user=request.user)
    except Hospital.DoesNotExist:
        return redirect('home')
    
    error = None
    success = None
    
    if request.method == 'POST':
        try:
            # Extract Personal Info (fields i-viii)
            full_name = request.POST.get('full_name', '').strip()
            date_of_birth_str = request.POST.get('date_of_birth', '').strip()
            gender = request.POST.get('gender', '')
            phone = request.POST.get('phone', '').strip()
            email = request.POST.get('email', '').strip() or None
            address = request.POST.get('address', '').strip() or None
            id_card_number = request.POST.get('id_card_number', '').strip()
            id_card_image = request.FILES.get('id_card_image')
            
            # Extract General Info (fields i-vii)
            blood_group = request.POST.get('blood_group', '')
            height_cm = request.POST.get('height_cm', '').strip() or None
            weight_kg = request.POST.get('weight_kg', '').strip() or None
            blood_pressure = request.POST.get('blood_pressure', '').strip() or None
            pulse = request.POST.get('pulse', '').strip() or None
            temperature = request.POST.get('temperature', '').strip() or None
            blood_units_required = int(request.POST.get('blood_units_required', 1))
            
            # Extract Medical Condition (fields i-xi)
            is_casualty = request.POST.get('is_casualty') == 'on' or request.POST.get('is_casualty') == 'yes'
            department = request.POST.get('department', '').strip()
            consultant_doctor = request.POST.get('consultant_doctor', '').strip()
            patient_type = request.POST.get('patient_type', 'inpatient')
            admit_date_str = request.POST.get('admit_date', '').strip() or None
            wait_number = request.POST.get('wait_number', '').strip() or None
            bed_number = request.POST.get('bed_number', '').strip() or None
            test_reports_image = request.FILES.get('test_reports_image')
            symptoms_title = request.POST.get('symptoms_title', '').strip() or None
            symptoms_type = request.POST.get('symptoms_type', '') or None
            symptoms_description = request.POST.get('symptoms_description', '').strip() or None
            
            # Validation - Required fields check
            required_fields = {
                'Full Name': full_name,
                'Date of Birth': date_of_birth_str,
                'Gender': gender,
                'Phone': phone,
                'ID Card Number': id_card_number,
                'Blood Group': blood_group,
                'Department': department,
                'Consultant Doctor': consultant_doctor,
            }
            
            missing_fields = [k for k, v in required_fields.items() if not v]
            
            if missing_fields:
                error = f"⚠️ Required fields missing: {', '.join(missing_fields)}"
            else:
                # Convert dates
                date_of_birth = datetime.strptime(date_of_birth_str, '%Y-%m-%d').date()
                admit_date = datetime.strptime(admit_date_str, '%Y-%m-%d').date() if admit_date_str else None
                
                # Create Patient Record
                patient = Patient.objects.create(
                    hospital=hospital,
                    full_name=full_name,
                    date_of_birth=date_of_birth,
                    gender=gender,
                    phone=phone,
                    email=email,
                    address=address,
                    id_card_number=id_card_number,
                    id_card_image=id_card_image,
                    blood_group=blood_group,
                    height_cm=float(height_cm) if height_cm else None,
                    weight_kg=float(weight_kg) if weight_kg else None,
                    blood_pressure=blood_pressure,
                    pulse=int(pulse) if pulse else None,
                    temperature=float(temperature) if temperature else None,
                    is_casualty=is_casualty,
                    department=department,
                    consultant_doctor=consultant_doctor,
                    patient_type=patient_type,
                    admit_date=admit_date,
                    wait_number=int(wait_number) if wait_number else None,
                    bed_number=bed_number,
                    test_reports_image=test_reports_image,
                    symptoms_title=symptoms_title,
                    symptoms_type=symptoms_type,
                    symptoms_description=symptoms_description,
                )
                
                success = f"✅ Patient {patient.patient_id} - {full_name} added successfully!"
                
                from django.contrib import messages
                messages.success(request, success)
                return redirect('hospital_dashboard')
                
        except ValueError as ve:
            error = f"❌ Invalid data format: {str(ve)}"
        except Exception as e:
            error = f"❌ Error adding patient: {str(e)}"
            import traceback
            traceback.print_exc()
    
    context = {
        'hospital': hospital,
        'error': error,
        'success': success,
        'today': date.today().isoformat(),
    }
    return render(request, 'add_patient.html', context)


@login_required(login_url='login')
def hospital_patient_list(request):
    """
    Hospital Patient List View - COMPLETE VERSION
    Displays all patients registered by THIS hospital with statistics & filtering
    
    Template: hospital_patient_list.html
    """
    
    # ═══════════════════════════════════════════════════════════════
    # 🔐 AUTHENTICATION CHECK
    # ═══════════════════════════════════════════════════════════════
    
    if not request.user.is_authenticated:
        messages.error(request, "⛔ Please login to access this page.")
        return redirect('login')
    
    if request.user.role != 'hospital':
        messages.error(request, "⛔ Access denied. Hospital privileges required.")
        return redirect_user_dashboard(request.user)
    
    # Get hospital object
    try:
        hospital = Hospital.objects.get(user=request.user)
    except Hospital.DoesNotExist:
        messages.error(request, "❌ Hospital profile not found.")
        return redirect('home')
    
    # ═══════════════════════════════════════════════════════════════
    # 📊 GET ALL PATIENTS FOR THIS HOSPITAL ONLY
    # ═══════════════════════════════════════════════════════════════
    
    # Main queryset - only THIS hospital's active patients
    all_patients = Patient.objects.filter(
        hospital=hospital,
        is_active=True  # Only show active patients (not discharged/deleted)
    ).order_by('-created_at')
    
    # ═══════════════════════════════════════════════════════════════
    # 📈 CALCULATE STATISTICS (For Hero Banner)
    # ═══════════════════════════════════════════════════════════════
    
    total_patients = all_patients.count()
    
    # Inpatients count
    inpatient_count = all_patients.filter(
        patient_type='inpatient',
        is_discharged=False
    ).count()
    
    # Outpatients/Day-care count
    outpatient_count = all_patients.filter(
        patient_type__in=['outpatient', 'day_care']
    ).count()
    
    # Emergency/Casualty count
    casualty_count = all_patients.filter(
        is_casualty=True
    ).count()
    
    # Discharged patients count (for reference)
    discharged_count = Patient.objects.filter(
        hospital=hospital,
        is_discharged=True
    ).count()
    
    # Blood group distribution (bonus stat)
    blood_group_stats = all_patients.values('blood_group').annotate(
        count=Count('id')
    ).order_by('-count')[:8]
    
    # Department distribution
    department_stats = all_patients.values('department').annotate(
        count=Count('id')
    ).order_by('-count')[:5]
    
    # ═══════════════════════════════════════════════════════════════
    # 🔍 OPTIONAL: URL PARAMETER FILTERING
    # ═══════════════════════════════════════════════════════════════
    
    filter_type = request.GET.get('type', 'all').lower()
    filter_department = request.GET.get('department', '').strip()
    filter_blood = request.GET.get('blood_group', '').upper()
    
    # Apply filters
    if filter_type == 'inpatient':
        all_patients = all_patients.filter(patient_type='inpatient', is_discharged=False)
    elif filter_type == 'outpatient':
        all_patients = all_patients.filter(patient_type__in=['outpatient', 'day_care'])
    elif filter_type == 'casualty':
        all_patients = all_patients.filter(is_casualty=True)
    elif filter_type == 'discharged':
        all_patients = Patient.objects.filter(hospital=hospital, is_discharged=True)
    
    if filter_department:
        all_patients = all_patients.filter(department__icontains=filter_department)
    
    if filter_blood and filter_blood in ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']:
        all_patients = all_patients.filter(blood_group=filter_blood)
    
    # Search functionality
    search_query = request.GET.get('search', '').strip()
    if search_query:
        from django.db.models import Q
        all_patients = all_patients.filter(
            Q(full_name__icontains=search_query) |
            Q(patient_id__icontains=search_query) |
            Q(phone__icontains=search_query) |
            Q(id_card_number__icontains=search_query)
        )
    
    # ═══════════════════════════════════════════════════════════════
    # 🎯 BUILD CONTEXT DICTIONARY
    # ═══════════════════════════════════════════════════════════════
    
    context = {
        # ✅ MAIN DATA
        'patients': all_patients,
        
        # ✅ STATISTICS FOR HERO BANNER
        'total_patients': total_patients,
        'inpatient_count': inpatient_count,
        'outpatient_count': outpatient_count,
        'casualty_count': casualty_count,
        'discharged_count': discharged_count,
        
        # ✅ BONUS STATS
        'blood_group_stats': blood_group_stats,
        'department_stats': department_stats,
        
        # ✅ FILTER STATE
        'filter_type': filter_type,
        'filter_department': filter_department,
        'filter_blood': filter_blood,
        'search_query': search_query,
        
        # ✅ HOSPITAL INFO
        'hospital': hospital,
        
        # ✅ TIMESTAMP
        'now': timezone.now(),
        
        # ✅ TODAY'S DATE (for age calculation in template)
        'today': date.today(),
    }
    
    # Debug output (remove in production)
    print(f"\n🏥 HOSPITAL PATIENT LIST DEBUG:")
    print(f"  Hospital: {hospital.hospital_name} (ID: {hospital.id})")
    print(f"  Total Patients: {total_patients}")
    print(f"  Inpatients: {inpatient_count}")
    print(f"  Outpatients: {outpatient_count}")
    print(f"  Casualty: {casualty_count}")
    print(f"  Filtered Count: {all_patients.count()}\n")
    
    return render(request, 'hospital_patient_list.html', context)


@login_required(login_url='login')
def patient_detail_view(request, pk):
    """
    View detailed information of a specific patient
    """
    if request.user.role != 'hospital':
        return redirect_user_dashboard(request.user)
    
    try:
        hospital = Hospital.objects.get(user=request.user)
    except Hospital.DoesNotExist:
        return redirect('home')
    
    patient = get_object_or_404(
        Patient,
        pk=pk,
        hospital=hospital  # Ensure this hospital owns this patient
    )
    
    # Get related blood requests for this patient
    related_requests = BloodRequest.objects.filter(
        hospital=hospital,
        patient_name__icontains=patient.full_name
    ).order_by('-created_at')[:5]
    
    context = {
        'hospital': hospital,
        'patient': patient,
        'related_requests': related_requests,
        'now': timezone.now(),
        'today': date.today(),
    }
    
    return render(request, 'patient_detail.html', context)



@login_required(login_url='login')
def appointment_detail_popup(request, pk):
    """
    Get appointment details as JSON for popup display
    """
    if request.user.role != 'hospital':
        return JsonResponse({'success': False, 'error': 'Access denied'}, status=403)
    
    try:
        apt = Appointment.objects.get(pk=pk)
        
        # Build response data
        data = {
            'success': True,
            'appointment': {
                'id': apt.id,
                'name': apt.name,
                'email': apt.email,
                'phone': apt.phone,
                'address': apt.address,
                'blood_group': apt.blood_group,
                'appointment_date': apt.appointment_date.strftime('%Y-%m-%d'),
                'time_slot': apt.time_slot,
                'weight_check': str(apt.weight_check) if apt.weight_check else None,
                'donated_before': apt.donated_before,
                'last_donation_date': apt.last_donation_date.strftime('%Y-%m-%d') if apt.last_donation_date else None,
                'is_healthy': apt.is_healthy,
                'status': apt.status,
                'created_at': apt.created_at.strftime('%Y-%m-%d %H:%M'),
                'updated_at': apt.updated_at.strftime('%Y-%m-%d %H:%M'),
            }
        }
        return JsonResponse(data)
    
    except Appointment.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Appointment not found'}, status=404)


# ═════════════════chedule Appointment
# ════════════════════════════════════════════════════

@login_required(login_url='login')
@csrf_exempt
def reschedule_appointment(request):
    """Reschedule an appointment - AJAX endpoint"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)
    
    if request.user.role != 'hospital':
        return JsonResponse({'success': False, 'error': 'Access denied'}, status=403)
    
    try:
        apt = Appointment.objects.get(pk=request.POST.get('appointment_id'))
        
        # Update fields
        new_date = request.POST.get('new_date')
        new_time = request.POST.get('new_time')
        reason = request.POST.get('reason', '')
        
        if new_date:
            apt.appointment_date = datetime.strptime(new_date, '%Y-%m-%d').date()
        if new_time:
            apt.time_slot = new_time
        
        apt.status = 'scheduled'  # Reset to scheduled when rescheduled
        apt.save()
        
        messages.success(request, f'✅ Appointment #{apt.id} rescheduled successfully to {apt.appointment_date} at {apt.time_slot}')
        
        return JsonResponse({
            'success': True,
            'message': f'Appointment rescheduled!',
            'new_date': apt.appointment_date.strftime('%Y-%m-%d'),
            'new_time': apt.time_slot,
            'appointment_id': apt.id
        })
        
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


# ═════════════════Mark as Completed
# ════════════════════════════════════════════════════

@login_required(login_url='login')
@csrf_exempt
def complete_appointment(request):
    """Mark appointment as completed - AJAX endpoint"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)
    
    if request.user.role != 'hospital':
        return JsonResponse({'success': False, 'error': 'Access denied'}, status=403)
    
    try:
        apt = Appointment.objects.get(pk=request.POST.get('appointment_id'))
        
        # Mark as completed
        apt.status = 'completed'
        apt.updated_at = timezone.now()
        apt.save()
        
        # If donor exists, update their last donation date
        if apt.user and hasattr(apt.user, 'donor'):
            try:
                donor = apt.user.donor
                donor.last_donated = date.today()
                donor.save()
            except:
                pass
        
        messages.success(request, f'✅ Appointment #{apt.id} marked as COMPLETED!')
        
        return JsonResponse({
            'success': True,
            'message': 'Appointment marked as completed',
            'status': 'completed',
            'appointment_id': apt.id
        })
        
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


# ═════════════════Cancel Appointment
# ════════════════════════════════════════════════════

@login_required(login_url='login')
@csrf_exempt
def cancel_appointment(request):
    """Cancel an appointment - AJAX endpoint"""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request'}, status=400)
    
    if request.user.role != 'hospital':
        return JsonResponse({'success': False, 'error': 'Access denied'}, status=403)
    
    try:
        apt = Appointment.objects.get(pk=request.POST.get('appointment_id'))
        
        # Mark as cancelled
        apt.status = 'cancelled'
        apt.updated_at = timezone.now()
        apt.save()
        
        messages.warning(request, f'⚠️ Appointment #{apt.id} has been CANCELLED')
        
        return JsonResponse({
            'success': True,
            'message': 'Appointment cancelled successfully',
            'status': 'cancelled',
            'appointment_id': apt.id
        })
        
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


# ══════════════════════════════════════════════════════
# 🎯 MAIN APPOINTMENT HISTORY VIEW
# ════════════════════════════════════════════════════

@login_required(login_url='login')
def hospital_appointment_history(request):
    """
    Hospital Appointment History - WORKING VERSION
    Shows all appointments with popup modals
    """

    # Authentication check
    if request.user.role != 'hospital':
        messages.error(request, "⛔ Access denied. Hospital privileges required.")
        return redirect_user_dashboard(request.user)

    try:
        hospital = Hospital.objects.get(user=request.user)
    except Hospital.DoesNotExist:
        messages.error(request, "❌ Hospital profile not found.")
        return redirect('home')

    today = timezone.localdate()

    # Get ALL appointments (not filtered by hospital - shows everything)
    appointments = Appointment.objects.all().order_by('-appointment_date', '-created_at')

    # Apply URL filters
    filter_status = request.GET.get('filter', 'all').lower()

    if filter_status == 'today':
        appointments = appointments.filter(appointment_date=today)
    elif filter_status == 'upcoming':
        appointments = appointments.filter(appointment_date__gt=today)
    elif filter_status == 'past':
        appointments = appointments.filter(appointment_date__lt=today)
    elif filter_status == 'cancelled':
        appointments = appointments.filter(status='cancelled')
    elif filter_status == 'waitlisted':
        appointments = appointments.filter(status='waitlisted')

    # Calculate statistics from ALL data
    total_count = Appointment.objects.count()
    today_count = Appointment.objects.filter(appointment_date=today).count()
    upcoming_count = Appointment.objects.filter(appointment_date__gt=today).count()
    past_count = Appointment.objects.filter(appointment_date__lt=today).count()
    cancelled_count = Appointment.objects.filter(status='cancelled').count()

    context = {
        'appointments': appointments,
        'filter_status': filter_status,
        'total_count': total_count,
        'today_count': today_count,
        'upcoming_count': upcoming_count,
        'past_count': past_count,
        'cancelled_count': cancelled_count,
        'hospital': hospital,
        'now': timezone.now(),
        'today': today,
    }

    return render(request, 'hospital_appointment_history.html', context)
  


# ═══════════════════════════════════════════════════════════════
# 🏥 HOSPITAL DASHBOARD VIEW (ENHANCED)
# ═══════════════════════════════════════════════════════════════

@login_required(login_url='login')
def hospital_dashboard(request):
    """
    Hospital Dashboard View - COMPLETE VERSION
    Shows filtered requests + patient/appointment stats
    """
    from django.contrib import messages
    
    # Check if user is hospital
    if request.user.role != 'hospital':
        return redirect_user_dashboard(request.user)

    # Get hospital profile
    hospital = getattr(request.user, 'hospital', None)
    if not hospital:
        return redirect('home')

    # ═══════════════════════════════════════════════════════════════
    # 📝 CREATE NEW BLOOD REQUEST (POST Handler)
    # ═══════════════════════════════════════════════════════════════
    if request.method == 'POST' and 'create_request' in request.POST:
        try:
            BloodRequest.objects.create(
                hospital=hospital,
                blood_group=request.POST.get('blood_group'),
                priority_level=request.POST.get('priority_level', 'routine'),
                quantity_units=int(request.POST.get('quantity_units', 1)),
                patient_name=request.POST.get('patient_name', ''),
                diagnosis=request.POST.get('diagnosis', ''),
                component_type=request.POST.get('component_type', 'RBC'),
                clinician_name=request.POST.get('clinician_name', ''),
                clinician_contact=request.POST.get('clinician_contact', ''),
                status='submitted',
            )
            messages.success(request, '✅ Blood request created successfully!')
        except Exception as e:
            messages.error(request, f'❌ Error creating request: {e}')
        return redirect('hospital_dashboard')

    # ═══════════════════════════════════════════════════════════════
    # ✅ MARK REQUEST AS COMPLETED
    # ═══════════════════════════════════════════════════════════════
    if request.method == 'POST' and 'complete_request' in request.POST:
        request_id = request.POST.get('request_id')
        
        blood_req = BloodRequest.objects.filter(
            id=request_id,
            hospital=hospital,
            status__in=['cross_matching', 'ready', 'issued']
        ).select_related('accepted_by').first()
        
        if blood_req and blood_req.accepted_by:
            blood_req.status = 'completed'
            blood_req.completed_at = timezone.now()
            blood_req.save()

            Donation.objects.create(
                donor=blood_req.accepted_by,
                hospital=hospital,
                blood_group=blood_req.blood_group,
                units_donated=blood_req.quantity_units,
            )

            if blood_req.accepted_by:
                blood_req.accepted_by.last_donated = date.today()
                blood_req.accepted_by.save()

            messages.success(request, f'✅ Request #{blood_req.id} marked as COMPLETED!')
        else:
            messages.error(request, '❌ Cannot complete this request.')
            
        return redirect('hospital_dashboard')

    # ═══════════════════════════════════════════════════════════════
    # ❌ CANCEL REQUEST
    # ═══════════════════════════════════════════════════════════════
    if request.method == 'POST' and 'cancel_request' in request.POST:
        request_id = request.POST.get('request_id')
        
        blood_req = BloodRequest.objects.filter(
            id=request_id,
            hospital=hospital,
            status__in=['pending', 'submitted', 'draft']
        ).first()
        
        if blood_req:
            blood_req.status = 'cancelled'
            blood_req.save()
            messages.warning(request, f'⚠️ Request #{blood_req.id} has been cancelled.')
            
        return redirect('hospital_dashboard')

    # ═══════════════════════════════════════════════════════════════
    # 📊 GET ALL REQUESTS WITH FILTERING
    # ═══════════════════════════════════════════════════════════════
    all_requests = BloodRequest.objects.filter(
        hospital=hospital
    ).select_related(
        'accepted_by',
        'accepted_by__user',
        'hospital'
    ).order_by('-created_at')
    
    # ✅ FILTERED REQUEST SECTIONS (Key Feature!)
    completed_requests = all_requests.filter(status='completed')
    pending_requests = all_requests.filter(status__in=['submitted', 'pending'])
    cancelled_requests = all_requests.filter(status='cancelled')
    
    # ═══════════════════════════════════════════════════════════════
    # 📈 STATISTICS
    # ═══════════════════════════════════════════════════════════════
    pending_count = pending_requests.count()
    accepted_count = all_requests.filter(
        accepted_by__isnull=False,
        status__in=['cross_matching', 'ready', 'issued']
    ).count()
    completed_count = completed_requests.count()
    emergency_count = all_requests.filter(
        priority_level='emergency'
    ).exclude(status__in=['completed', 'cancelled']).count()
    
    # Patient & Appointment Stats (NEW!)
    total_patients = Patient.objects.filter(hospital=hospital, is_active=True).count()
    today_appointments = Appointment.objects.filter(
        donation_center=hospital,
        appointment_date=date.today()
    ).exclude(status='cancelled').count()
    
    # Get donation history
    donation_history = Donation.objects.filter(
        hospital=hospital
    ).select_related('donor', 'donor__user').order_by('-donated_at')[:10]

    context = {
        'hospital': hospital,
        'all_requests': all_requests,
        # Filtered Request Sections (NEW!)
        'completed_requests': completed_requests,
        'pending_requests': pending_requests,
        'cancelled_requests': cancelled_requests,
        # Counts
        'pending_count': pending_count,
        'accepted_count': accepted_count,
        'completed_count': completed_count,
        'emergency_count': emergency_count,
        # Patient & Appointment Stats (NEW!)
        'total_patients': total_patients,
        'today_appointments': today_appointments,
        # Donation History
        'donation_history': donation_history,
        'now': timezone.now(),
    }
    
    return render(request, 'hospital_dashboard.html', context)


# ═══════════════════════════════════════════════════════════════
# 🩸 CREATE BLOOD REQUEST PAGE
# ═══════════════════════════════════════════════════════════════

@login_required(login_url='login')
def create_blood_request(request, patient_id=None):
    """
    Comprehensive Blood Request Form
    Updated: Auto-fetches patient info if patient_id is provided.
    """
    from django.contrib import messages
    from django.utils import timezone
    from datetime import date
    
    if request.user.role != 'hospital':
        return redirect_user_dashboard(request.user)
    
    try:
        hospital = Hospital.objects.get(user=request.user)
    except Hospital.DoesNotExist:
        return redirect('home')
    
    # ═════════ AUTO-FETCH LOGIC ═════════
    initial = {}
    if patient_id:
        try:
            patient = Patient.objects.get(pk=patient_id, hospital=hospital)
            
            # Map Patient Model fields to Form fields
            initial = {
                'patient_name': patient.full_name,
                'blood_group': patient.blood_group,
                'location_ward': patient.department if hasattr(patient, 'department') else '',
                'gender': patient.gender if hasattr(patient, 'gender') else '',
                'weight_kg': patient.weight_kg if hasattr(patient, 'weight_kg') else '',
                # Handle Date formatting safely
                'date_of_birth': patient.date_of_birth.strftime('%Y-%m-%d') if hasattr(patient, 'date_of_birth') and patient.date_of_birth else '',
            }
        except Patient.DoesNotExist:
            messages.error(request, "Patient profile not found.")
            return redirect('hospital_patient_list')
    # ═════════ END AUTO-FETCH ═════════

    error = None
    success = None
    
    if request.method == 'POST':
        try:
            patient_name = request.POST.get('patient_name', '').strip()
            location_ward = request.POST.get('location_ward', '').strip()
            location_room = request.POST.get('location_room', '').strip()
            date_of_birth_str = request.POST.get('date_of_birth', '').strip()
            gender = request.POST.get('gender', '').strip() or None
            weight_kg_str = request.POST.get('weight_kg', '').strip()
            
            try:
                weight_kg = float(weight_kg_str) if weight_kg_str else None
            except ValueError:
                weight_kg = None
            
            diagnosis = request.POST.get('diagnosis', '').strip()
            hemoglobin_raw = request.POST.get('hemoglobin', '').strip()
            platelet_count_raw = request.POST.get('platelet_count', '').strip()
            inr_level_raw = request.POST.get('inr_level', '').strip()
            
            def clean_numeric_field(value):
                if not value:
                    return None
                placeholders = ['e.g.', 'e.g', 'example', 'enter', '...']
                value_lower = value.lower()
                for ph in placeholders:
                    if ph in value_lower:
                        return None
                return value
            
            hemoglobin = clean_numeric_field(hemoglobin_raw)
            platelet_count = clean_numeric_field(platelet_count_raw)
            inr_level = clean_numeric_field(inr_level_raw)
            
            transfusion_history = request.POST.get('transfusion_history') == 'yes'
            component_type = request.POST.get('component_type', '')
            quantity_units = int(request.POST.get('quantity_units', 1))
            quantity_ml = request.POST.get('quantity_ml', '').strip() or None
            priority = request.POST.get('priority', 'routine')
            blood_group = request.POST.get('blood_group', '')
            clinician_name = request.POST.get('clinician_name', '').strip()
            clinician_contact = request.POST.get('clinician_contact', '').strip()
            informed_consent = request.POST.get('informed_consent') == 'yes' or 'informed_consent' in request.POST
            sample_collection_time = request.POST.get('sample_collection_time', '').strip() or None
            additional_notes = request.POST.get('additional_notes', '').strip()
            ip_address = request.META.get('REMOTE_ADDR', None)
            
            if not patient_name:
                error = "Patient Name is required."
            elif not blood_group:
                error = "Blood Group is required."
            elif not component_type:
                error = "Component Type is required."
            elif not informed_consent:
                error = "Informed Consent must be confirmed."
            elif not clinician_name:
                error = "Clinician Name (Digital Signature) is required."
            else:
                blood_request = BloodRequest.objects.create(
                    hospital=hospital,
                    patient_name=patient_name,
                    patient_gender=gender,
                    patient_weight_kg=weight_kg,
                    blood_group=blood_group,
                    component_type=component_type,
                    quantity_units=quantity_units,
                    priority_level=priority,
                    urgency=priority if priority != 'routine' else 'normal',
                    diagnosis=diagnosis,
                    hemoglobin=hemoglobin,
                    platelet_count=platelet_count,
                    inr_level=inr_level,
                    status='pending',
                    clinician_name=clinician_name,
                    clinician_contact=clinician_contact,
                    informed_consent_confirmed=informed_consent,
                    ip_address=ip_address,
                )
                
                description_parts = [
                    f"**DIAGNOSIS:** {diagnosis}",
                    f"**COMPONENT:** {component_type} ({quantity_units} units)",
                    f"**PRIORITY:** {priority.upper()}",
                    f"**LOCATION:** Ward {location_ward}, Room {location_room}" if location_ward else "",
                    f"**CLINICIAN:** {clinician_name} ({clinician_contact})",
                ]
                
                lab_values = []
                if hemoglobin:
                    lab_values.append(f"**Hb:** {hemoglobin} g/dL")
                if platelet_count:
                    lab_values.append(f"**Platelets:** {platelet_count} × 10⁹/L")
                if inr_level:
                    lab_values.append(f"**INR:** {inr_level}")
                
                if lab_values:
                    description_parts.append(" | ".join(lab_values))
                
                description_parts.append(f"**CONSENT:** {'✅ Confirmed' if informed_consent else '❌ Not Confirmed'}")
                
                if quantity_ml:
                    description_parts.append(f"**VOLUME:** {quantity_ml} mL")
                if additional_notes:
                    description_parts.append(f"**NOTES:** {additional_notes}")
                if date_of_birth_str:
                    description_parts.append(f"**DOB:** {date_of_birth_str}")
                if gender:
                    description_parts.append(f"**GENDER:** {gender.capitalize()}")
                if weight_kg:
                    description_parts.append(f"**WEIGHT:** {weight_kg} kg")
                
                blood_request.description = "\n".join(filter(None, description_parts))
                blood_request.save()
                
                success = f"✅ Blood request #{blood_request.id} created successfully for {patient_name}!"
                messages.success(request, success)
                return redirect('hospital_dashboard')
                
        except Exception as e:
            error = f"Error creating request: {str(e)}"
            import traceback
            traceback.print_exc()
    
    context = {
        'hospital': hospital,
        'error': error,
        'success': success,
        'initial': initial,  # Pass pre-filled data to template
        'today': timezone.now().date().isoformat(),
        'now': timezone.now().strftime('%Y-%m-%dT%H:%M'),
    }
    
    return render(request, 'create_blood_request.html', context)


# ═══════════════════════════════════════════════════════════════
# 🚨 URGENT BLOOD REQUEST
# ═══════════════════════════════════════════════════════════════

def urgent_blood_request(request):
    """
    Handle urgent blood request form submission
    """
    from django.contrib import messages
    
    if request.method == 'POST':
        try:
            patient_name = request.POST.get('patient_name')
            blood_group = request.POST.get('blood_group')
            component_type = request.POST.get('component_type')
            quantity = request.POST.get('quantity', 2)
            urgency_reason = request.POST.get('urgency_reason')
            clinician_name = request.POST.get('clinician_name')
            clinician_phone = request.POST.get('clinician_phone')
            
            if not all([patient_name, blood_group, component_type, urgency_reason, clinician_name, clinician_phone]):
                return render(request, 'urgent_blood_request.html', {
                    'error': '⚠️ All required fields must be filled!'
                })
            
            urgent_request = UrgentBloodRequest.objects.create(
                hospital=request.user.hospital,
                patient_name=patient_name,
                blood_group=blood_group,
                component_type=component_type,
                quantity=int(quantity),
                urgency_reason=urgency_reason,
                clinician_name=clinician_name,
                clinician_phone=clinician_phone,
                status='submitted'
            )
            
            messages.success(request, f'🚨 Emergency request submitted! ID: {urgent_request.id}')
            return redirect('hospital_dashboard')
            
        except Exception as e:
            return render(request, 'urgent_blood_request.html', {
                'error': f'❌ Error: {str(e)}'
            })
    
    return render(request, 'urgent_blood_request.html')


# ═══════════════════════════════════════════════════════════════
# 📊 REQUEST TRACKER
# ═══════════════════════════════════════════════════════════════

@login_required(login_url='login')
def request_tracker(request, request_id=None):
    """
    View and track blood request status
    """
    if request.user.role != 'hospital':
        return redirect_user_dashboard(request.user)
    
    try:
        hospital = Hospital.objects.get(user=request.user)
    except Hospital.DoesNotExist:
        return redirect('home')
    
    if request_id:
        blood_request = get_object_or_404(BloodRequest, id=request_id, hospital=hospital)
        requests_list = [blood_request]
    else:
        requests_list = BloodRequest.objects.filter(hospital=hospital).order_by('-created_at')
        blood_request = None
    
    context = {
        'hospital': hospital,
        'requests': requests_list,
        'selected_request': blood_request,
        'status_flow': [
            {'status': 'requested', 'label': 'Requested', 'icon': '📋'},
            {'status': 'cross_matching', 'label': 'Cross-Matching', 'icon': '🔬'},
            {'status': 'ready', 'label': 'Ready for Pickup', 'icon': '✅'},
            {'status': 'issued', 'label': 'Issued', 'icon': '📦'},
            {'status': 'completed', 'label': 'Completed', 'icon': '✓'},
        ]
    }
    
    return render(request, 'request_tracker.html', context)


# ════════════════════════════════════════════════════════════════════
# 👨‍💼 ADMIN DASHBOARD VIEWS
# ════════════════════════════════════════════════════════════════════
"""
Blood Bank Management System - Admin Views
============================================
Complete views with:
- Login protection (@login_required)
- Role-based access control (admin only)
- AJAX form submissions
- Security validations
- Error handling
"""


# ═══════════════════════════════════════════════════════════════════
# 🔒 SECURITY DECORATOR - Custom Admin Access Control
# ═══════════════════════════════════════════════════════════════════

def admin_required(view_func):
    """
    Custom decorator that ensures:
    1. User is logged in
    2. User has 'admin' role
    3. Prevents direct URL access without proper auth
    """
    @login_required(login_url='login')
    def wrapper(request, *args, **kwargs):
        # Check if user has admin role
        if not hasattr(request.user, 'role') or request.user.role != 'admin':
            # If not admin, redirect to login with error message
            from django.contrib import messages
            messages.error(request, '⛔ Access denied! Admin privileges required.')
            return redirect('login')
        
        # Additional check: Ensure session is valid
        if not request.session.session_key:
            return redirect('login')
        
        return view_func(request, *args, **kwargs)
    
    return wrapper


# ═══════════════════════════════════════════════════════════════════
# 📊 ADMIN DASHBOARD VIEWS (Protected)
# ═══════════════════════════════════════════════════════════════════

@admin_required
def admin_dashboard(request):
    """
    Main admin dashboard overview
    ACCESS: Admin only (via @admin_required decorator)
    """
    try:
        # Stats counts
        total_hospitals = Hospital.objects.count()
        total_donors = Donor.objects.count()
        total_requests = BloodRequest.objects.count()
        urgent_requests = UrgentBloodRequest.objects.count()
        
        # Recent data lists (limited to 10 for performance)
        hospitals = Hospital.objects.all().order_by('-id')[:10]
        donors = Donor.objects.all().select_related('user').order_by('-id')[:10]
        requests = BloodRequest.objects.all().select_related('hospital').order_by('-id')[:10]
        urgent = UrgentBloodRequest.objects.all().select_related('hospital').order_by('-id')[:10]

        context = {
            'total_hospitals': total_hospitals,
            'total_donors': total_donors,
            'total_requests': total_requests,
            'urgent_requests': urgent_requests,
            'hospitals': hospitals,
            'donors': donors,
            'requests': requests,
            'urgent': urgent,
            'now': timezone.now(),
        }

        return render(request, 'admin_dashboard.html', context)
    
    except Exception as e:
        # Log error and show friendly message
        print(f"Dashboard Error: {str(e)}")
        from django.contrib import messages
        messages.error(request, f'⚠️ Error loading dashboard: {str(e)}')
        return render(request, 'admin_dashboard.html', {'now': timezone.now()})


@admin_required
def manage_hospitals(request):
    """
    Dedicated page for managing all hospitals
    ACCESS: Admin only
    """
    try:
        hospitals = Hospital.objects.all().order_by('-id')
        verified_count = Hospital.objects.filter(is_verified=True).count()
        pending_count = Hospital.objects.filter(is_verified=False).count()

        context = {
            'hospitals': hospitals,
            'verified_count': verified_count,
            'pending_count': pending_count,
            'total_hospitals': hospitals.count(),
        }

        return render(request, 'manage_hospitals.html', context)
    
    except Exception as e:
        from django.contrib import messages
        messages.error(request, f'⚠️ Error loading hospitals: {str(e)}')
        return redirect('admin_dashboard')


@admin_required
def manage_donors(request):
    """
    Dedicated page for managing all donors
    ACCESS: Admin only
    """
    try:
        donors = Donor.objects.select_related('user').all().order_by('-id')
        verified_count = Donor.objects.filter(is_verified=True).count()
        pending_count = Donor.objects.filter(is_verified=False).count()

        context = {
            'donors': donors,
            'verified_count': verified_count,
            'pending_count': pending_count,
            'total_donors': donors.count(),
        }

        return render(request, 'manage_donors.html', context)
    
    except Exception as e:
        from django.contrib import messages
        messages.error(request, f'⚠️ Error loading donors: {str(e)}')
        return redirect('admin_dashboard')


# ═══════════════════════════════════════════════════════════════════
# ➕ ADD HOSPITAL VIEW (AJAX Endpoint)
# ═══════════════════════════════════════════════════════════════════

@admin_required
def add_hospital(request):
    """
    Add new hospital via AJAX form submission
    METHOD: POST only (AJAX)
    RETURNS: JSON response
    
    SECURITY:
    - Requires admin authentication
    - CSRF token validated automatically by Django
    - Input sanitization & validation
    """
    # Only accept POST requests (AJAX form submission)
    if request.method != 'POST':
        return JsonResponse({
            'success': False,
            'error': 'Invalid request method. POST required.'
        })
    
    # Verify it's an AJAX request
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'success': False,
            'error': 'Invalid request type.'
        })
    
    try:
        # Extract form data with stripping
        hospital_name = request.POST.get('hospital_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        city = request.POST.get('city', '').strip()
        state = request.POST.get('state', '').strip()
        contact_person = request.POST.get('contact_person', '').strip()
        
        # ═══ VALIDATION ═══
        errors = []
        
        if not hospital_name:
            errors.append('Hospital name is required')
        elif len(hospital_name) < 3:
            errors.append('Hospital name must be at least 3 characters')
        elif len(hospital_name) > 100:
            errors.append('Hospital name too long (max 100 chars)')
            
        if not email:
            errors.append('Email address is required')
        elif '@' not in email or '.' not in email:
            errors.append('Invalid email format')
            
        if not phone:
            errors.append('Phone number is required')
        elif len(phone) < 7:
            errors.append('Phone number too short')
            
        if not address:
            errors.append('Address is required')
        elif len(address) < 5:
            errors.append('Address too short')
        
        # Return errors if any
        if errors:
            return JsonResponse({
                'success': False,
                'error': errors[0],  # Show first error
                'all_errors': errors
            })
        
        # Check for duplicate hospital name
        if Hospital.objects.filter(hospital_name__iexact=hospital_name).exists():
            return JsonResponse({
                'success': False,
                'error': f'Hospital "{hospital_name}" already exists!'
            })
        
        # Check for duplicate email
        if Hospital.objects.filter(email__iexact=email).exists():
            return JsonResponse({
                'success': False,
                'error': 'Hospital with this email already registered!'
            })
        
        # ✅ CREATE HOSPITAL
        hospital = Hospital.objects.create(
            hospital_name=hospital_name,
            email=email.lower(),  # Normalize to lowercase
            phone=phone,
            address=address,
            city=city,
            state=state,
            contact_person=contact_person,
            is_verified=False,  # Default: needs admin verification
            created_at=timezone.now(),
            updated_at=timezone.now()
        )
        
        # Success response
        return JsonResponse({
            'success': True,
            'message': f'✅ Hospital "{hospital_name}" registered successfully! 🏥',
            'hospital_id': hospital.id,
            'hospital_name': hospital.hospital_name,
            'action': 'created'
        })
        
    except Exception as e:
        # Log the actual error for debugging
        print(f"Add Hospital Error: {str(e)}")
        
        return JsonResponse({
            'success': False,
            'error': f'Server error: Unable to create hospital. Please try again.'
        })


# ═══════════════════════════════════════════════════════════════════
# ➕ ADD DONOR VIEW (AJAX Endpoint)
# ═══════════════════════════════════════════════════════════════════

@admin_required
def add_donor(request):
    """
    Add new donor via AJAX form submission
    Creates both User account AND Donor profile
    METHOD: POST only (AJAX)
    RETURNS: JSON response
    
    SECURITY:
    - Requires admin authentication
    - Automatic User account creation
    - Password generation
    - Input validation
    """
    # Only accept POST requests
    if request.method != 'POST':
        return JsonResponse({
            'success': False,
            'error': 'Invalid request method.'
        })
    
    # Verify AJAX request
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'success': False,
            'error': 'Invalid request type.'
        })
    
    try:
        # Extract form data
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        blood_group = request.POST.get('blood_group', '').strip()
        age = request.POST.get('age', '')
        address = request.POST.get('address', '').strip()
        city = request.POST.get('city', '').strip()
        gender = request.POST.get('gender', '').strip()
        
        # ═══ VALIDATION ═══
        valid_blood_groups = ['A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-']
        valid_genders = ['Male', 'Female', 'Other']
        
        errors = []
        
        if not first_name:
            errors.append('First name is required')
        elif len(first_name) < 2:
            errors.append('First name too short')
            
        if not last_name:
            errors.append('Last name is required')
        elif len(last_name) < 2:
            errors.append('Last name too short')
            
        if not email:
            errors.append('Email address is required')
        elif '@' not in email:
            errors.append('Invalid email format')
            
        if not phone:
            errors.append('Phone number is required')
        elif len(phone) < 7:
            errors.append('Invalid phone number')
            
        if not blood_group:
            errors.append('Blood group selection is required')
        elif blood_group not in valid_blood_groups:
            errors.append('Invalid blood group selected')
        
        if age and (int(age) < 18 or int(age) > 65):
            errors.append('Age must be between 18 and 65')
            
        if gender and gender not in valid_genders:
            errors.append('Invalid gender selected')
        
        # Return errors if any
        if errors:
            return JsonResponse({
                'success': False,
                'error': errors[0],
                'all_errors': errors
            })
        
        # Check for duplicate email in User model
        if User.objects.filter(email__iexact=email).exists():
            return JsonResponse({
                'success': False,
                'error': 'User with this email already exists in system!'
            })
        
        # Check for duplicate donor with same email
        if Donor.objects.filter(user__email__iexact=email).exists():
            return JsonResponse({
                'success': False,
                'error': 'Donor with this email already registered!'
            })
        
        # Generate unique username
        base_username = email.split('@')[0].replace('.', '_').replace('-', '_')
        username = base_username
        counter = 1
        while User.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1
        
        # Generate random secure password
        password_chars = string.ascii_letters + string.digits + '!@#$%'
        temp_password = ''.join(secrets.choice(password_chars) for _ in range(12))
        
        # ✅ CREATE USER ACCOUNT
        user = User.objects.create_user(
            username=username,
            email=email.lower(),
            first_name=first_name,
            last_name=last_name,
            password=temp_password,
            is_active=True  # Account active but needs verification
        )
        
        # Generate unique donor ID
        donor_count = Donor.objects.count() + 1
        donor_id_str = f'D-{1000 + donor_count}'
        
        # Ensure donor_id is unique
        while Donor.objects.filter(donor_id=donor_id_str).exists():
            donor_count += 1
            donor_id_str = f'D-{1000 + donor_count}'
        
        # ✅ CREATE DONOR PROFILE
        donor = Donor.objects.create(
            user=user,
            donor_id=donor_id_str,
            blood_group=blood_group,
            phone=phone,
            address=address,
            city=city,
            gender=gender if gender else None,
            age=int(age) if age else None,
            is_verified=False,   # Needs verification
            is_available=True,   # Available by default
            date_registered=timezone.now(),
            created_at=timezone.now(),
            updated_at=timezone.now()
        )
        
        full_name = f'{first_name} {last_name}'
        
        # Success response with credentials info
        return JsonResponse({
            'success': True,
            'message': f'✅ Donor "{full_name}" registered successfully! 🩸',
            'donor_id': donor.id,
            'donor_code': donor.donor_id,
            'donor_name': full_name,
            'blood_group': blood_group,
            'username': username,
            'temp_password': temp_password,  # Show this to admin!
            'info': f'Username: {username} | Temp Password: {temp_password}',
            'action': 'created'
        })
        
    except Exception as e:
        # Log error
        print(f"Add Donor Error: {str(e)}")
        traceback.print_exc()
        
        return JsonResponse({
            'success': False,
            'error': 'Server error: Unable to register donor. Please try again.'
        })


# ═══════════════════════════════════════════════════════════════════
# ✅ VERIFICATION TOGGLE VIEWS (AJAX Endpoints)
# ═══════════════════════════════════════════════════════════════════

@admin_required
def toggle_hospital_verification(request):
    """
    Toggle hospital verification status (AJAX)
    METHOD: POST with JSON body
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST method required'})
    
    try:
        data = json.loads(request.body)
        hospital_id = data.get('hospital_id')
        is_verified = data.get('is_verified')
        
        # Validate inputs
        if not hospital_id:
            return JsonResponse({'success': False, 'error': 'Hospital ID required'})
        
        if is_verified is None:
            return JsonResponse({'success': False, 'error': 'Verification status required'})
        
        # Get hospital object
        hospital = get_object_or_404(Hospital, id=hospital_id)
        
        # Update status
        hospital.is_verified = bool(is_verified)
        hospital.updated_at = timezone.now()
        hospital.save(update_fields=['is_verified', 'updated_at'])
        
        action = "✅ VERIFIED" if is_verified else "❌ UNVERIFIED"
        
        return JsonResponse({
            'success': True,
            'message': f'Hospital "{hospital.hospital_name}" has been {action} successfully! 🏥',
            'hospital_id': hospital.id,
            'new_status': hospital.is_verified
        })
        
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON data'})
    except Exception as e:
        print(f"Toggle Hospital Verification Error: {str(e)}")
        return JsonResponse({'success': False, 'error': str(e)})


@admin_required
def toggle_donor_verification(request):
    """
    Toggle donor verification status (AJAX)
    METHOD: POST with JSON body
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST method required'})
    
    try:
        data = json.loads(request.body)
        donor_id = data.get('donor_id')
        is_verified = data.get('is_verified')
        
        # Validate inputs
        if not donor_id:
            return JsonResponse({'success': False, 'error': 'Donor ID required'})
        
        if is_verified is None:
            return JsonResponse({'success': False, 'error': 'Verification status required'})
        
        # Get donor with related user (optimized query)
        donor = get_object_or_404(
            Donor.objects.select_related('user'), 
            id=donor_id
        )
        
        # Update status
        donor.is_verified = bool(is_verified)
        donor.updated_at = timezone.now()
        donor.save(update_fields=['is_verified', 'updated_at'])
        
        # Build display info
        donor_display_name = donor.user.get_full_name() or donor.user.username
        donor_id_display = donor.donor_id
        blood_group = donor.blood_group
        
        action = "✅ VERIFIED" if is_verified else "❌ UNVERIFIED"
        success_msg = (
            f'Donor "{donor_display_name}" '
            f'(ID: {donor_id_display}, Blood: {blood_group}) '
            f'has been {action} successfully! 🩸'
        )
        
        return JsonResponse({
            'success': True,
            'message': success_msg,
            'donor_id': donor.id,
            'new_status': donor.is_verified
        })
        
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'Invalid JSON data'})
    except Exception as e:
        print(f"Toggle Donor Verification Error: {str(e)}")
        return JsonResponse({'success': False, 'error': f'⚠️ Error: {str(e)}'})


# ═══════════════════════════════════════════════════════════════════
# 🚪 LOGOUT VIEW (Enhanced)
# ═══════════════════════════════════════════════════════════════════

@login_required(login_url='login')
def custom_logout(request):
    """
    Custom logout view
    - Clears session completely
    - Prevents back-button access
    - Redirects to login page
    """
    from django.contrib.auth import logout
    
    # Store username for goodbye message
    username = request.user.username
    
    # Logout user (clears session)
    logout(request)
    
    # Clear any remaining session data
    request.session.flush()
    
    from django.contrib import messages
    messages.success(request, f'👋 Goodbye {username}! You have been logged out successfully.')
    
    return redirect('login')


# ═══════════════════════════════════════════════════════════════════
# 🚫 ACCESS DENIED VIEW (For unauthorized attempts)
# ═══════════════════════════════════════════════════════════════════

def access_denied(request):
    """
    Displayed when user tries to access restricted page
    """
    return render(request, 'access_denied.html', status=403)


# ═══════════════════════════════════════════════════════════════════
# 📈 UTILITY VIEWS (Optional Enhancements)
# ═══════════════════════════════════════════════════════════════════

@admin_required
def dashboard_stats_api(request):
    """
    API endpoint to get real-time stats (for AJAX refresh)
    Returns JSON with current statistics
    """
    if request.method != 'GET':
        return JsonResponse({'error': 'GET method required'}, status=405)
    
    try:
        stats = {
            'total_hospitals': Hospital.objects.count(),
            'total_donors': Donor.objects.count(),
            'total_requests': BloodRequest.objects.count(),
            'urgent_requests': UrgentBloodRequest.objects.count(),
            'verified_hospitals': Hospital.objects.filter(is_verified=True).count(),
            'verified_donors': Donor.objects.filter(is_verified=True).count(),
            'pending_hospitals': Hospital.objects.filter(is_verified=False).count(),
            'pending_donors': Donor.objects.filter(is_verified=False).count(),
            'timestamp': timezone.now().isoformat()
        }
        
        return JsonResponse({'success': True, 'data': stats})
    
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)


@admin_required
def delete_hospital(request):
    """
    Delete a hospital (soft delete or hard delete)
    METHOD: POST
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST required'})
    
    try:
        hospital_id = request.POST.get('hospital_id')
        hospital = get_object_or_404(Hospital, id=hospital_id)
        
        hospital_name = hospital.hospital_name
        hospital.delete()
        
        return JsonResponse({
            'success': True,
            'message': f'🗑️ Hospital "{hospital_name}" deleted permanently!'
        })
        
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@admin_required
def delete_donor(request):
    """
    Delete a donor (also deletes associated User account)
    METHOD: POST
    ⚠️ DANGEROUS: Permanently deletes data!
    """
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'POST required'})
    
    try:
        donor_id = request.POST.get('donor_id')
        donor = get_object_or_404(Donor.objects.select_related('user'), id=donor_id)
        
        donor_username = donor.user.username
        donor_user = donor.user
        
        # Delete donor profile first
        donor.delete()
        
        # Delete associated user account
        donor_user.delete()
        
        return JsonResponse({
            'success': True,
            'message': f'🗑️ Donor "{donor_username}" deleted permanently!'
        })
        
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})