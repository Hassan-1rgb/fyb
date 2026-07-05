from django.db import models
from django.conf import settings
from datetime import date
from django.contrib.auth.models import AbstractUser, Group, Permission
from django.utils import timezone

class User(AbstractUser):
    ROLE_CHOICES = (
        ('admin', 'Admin'),
        ('donor', 'Donor'),
        ('hospital', 'Hospital'),
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)

    # Make email required and unique
    email = models.EmailField(unique=True, blank=False)

    groups = models.ManyToManyField(
        Group,
        related_name='core_user_set',
        blank=True
    )
    user_permissions = models.ManyToManyField(
        Permission,
        related_name='core_user_permissions_set',
        blank=True
    )

    class Meta:
        db_table = 'user'

    def __str__(self):
        return self.username


class Donor(models.Model):
    BLOOD_GROUP_CHOICES = (
        ('A+', 'A+'), ('A-', 'A-'),
        ('B+', 'B+'), ('B-', 'B-'),
        ('AB+', 'AB+'), ('AB-', 'AB-'),
        ('O+', 'O+'), ('O-', 'O-'),
    )

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='donor')

    donor_id = models.CharField(max_length=20, unique=True, blank=True)  # ✅ NEW

    blood_group = models.CharField(max_length=3, choices=BLOOD_GROUP_CHOICES)
    phone = models.CharField(max_length=15)
    city = models.CharField(max_length=100, blank=True, default='')
    address = models.TextField(blank=True, default='')
    is_verified = models.BooleanField(default=False)
    is_available = models.BooleanField(default=True)
    last_donated = models.DateField(null=True, blank=True)

    def save(self, *args, **kwargs):
        if not self.donor_id:
            last_id = Donor.objects.count() + 1
            self.donor_id = f"D-{1000 + last_id}"
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.username} ({self.blood_group})"

    class Meta:
        db_table = 'donor'


class Hospital(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    hospital_name = models.CharField(max_length=200, unique=True)
    department_name = models.CharField(max_length=200)
    phone = models.CharField(max_length=15)
    email = models.EmailField()
    address = models.TextField()
    is_verified = models.BooleanField(default=False)  # Can be True or False
    
    def __str__(self):
        return self.hospital_name
    
    class Meta:
        db_table = 'hospital'

class Donation(models.Model):
    MEDICAL_CHOICES = [
        ('tattoo', 'Recent Tattoo'),
        ('surgery', 'Recent Surgery'),
        ('malaria', 'Malaria History'),
    ]

    donor = models.ForeignKey(Donor, on_delete=models.CASCADE, related_name='donations')
    hospital = models.ForeignKey(
        Hospital, 
        on_delete=models.SET_NULL,
        related_name='donations',
        null=True, 
        blank=True,  # ✅ Allows NULL/empty values
        verbose_name="Hospital (Optional)"
    )
    blood_group = models.CharField(max_length=3)
    units_donated = models.PositiveIntegerField(default=1)
    height = models.FloatField(null=True, blank=True)
    weight = models.FloatField(null=True, blank=True)
    is_healthy = models.BooleanField(default=True)
    medical_history = models.JSONField(blank=True, null=True)
    donated_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        # ✅ FIXED: Handle case when hospital is None
        if self.hospital:
            return f"{self.donor.user.username} → {self.hospital.hospital_name}"
        return f"{self.donor.user.username} → No Hospital Selected"

    class Meta:
        db_table = 'donation'
        ordering = ['-donated_at']




class ContactMessage(models.Model):
    full_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    email = models.EmailField()
    message = models.TextField()

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.full_name} - {self.email}"

    class Meta:
        db_table = 'contact_message'
        ordering = ['-created_at']
        verbose_name = "Contact Message"
        verbose_name_plural = "Contact Messages"





BLOOD_GROUP_CHOICES = (
    ('A+', 'A+'), ('A-', 'A-'),
    ('B+', 'B+'), ('B-', 'B-'),
    ('AB+', 'AB+'), ('AB-', 'AB-'),
    ('O+', 'O+'), ('O-', 'O-'),
)

TIME_SLOTS = (
    ('09:00-10:00','09:00-10:00'),
    ('10:00-11:00','10:00-11:00'),
    ('11:00-12:00','11:00-12:00'),
    ('12:00-13:00','12:00-13:00'),
)



class Appointment(models.Model):
    STATUS_CHOICES = (
        ('scheduled', 'Scheduled'),
        ('confirmed', 'Confirmed'),
        ('completed', 'Completed'),
        ('waitlisted', 'Waitlisted'),
        ('cancelled', 'Cancelled'),
        ('no_show', 'No Show'),
    )
    
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='appointments')
    name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20)
    address = models.TextField()
    blood_group = models.CharField(max_length=3, choices=BLOOD_GROUP_CHOICES)
    appointment_date = models.DateField()
    time_slot = models.CharField(max_length=20, choices=TIME_SLOTS)
    donation_center = models.ForeignKey('Hospital', on_delete=models.CASCADE, limit_choices_to={'is_verified': True})
    donated_before = models.BooleanField(default=False)
    last_donation_date = models.DateField(null=True, blank=True)
    weight_check = models.FloatField(null=True, blank=True)
    is_healthy = models.BooleanField(default=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='scheduled')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} ({self.appointment_date}) - {self.get_status_display()}"

    class Meta:
        db_table = 'appointment'
        ordering = ['-appointment_date']
        verbose_name = "Appointment"
        verbose_name_plural = "Appointments"




class Patient(models.Model):
    """
    Comprehensive Patient Model - Hospital Side
    Fields based on handwritten ADD PATIENT form image
    """
    
    GENDER_CHOICES = (
        ('male', 'Male'),
        ('female', 'Female'),
        ('other', 'Other'),
    )
    
    BLOOD_GROUP_CHOICES = (
        ('A+', 'A+'), ('A-', 'A-'),
        ('B+', 'B+'), ('B-', 'B-'),
        ('AB+', 'AB+'), ('AB-', 'AB-'),
        ('O+', 'O+'), ('O-', 'O-'),
    )
    
    PATIENT_TYPE_CHOICES = (
        ('inpatient', 'Inpatient'),
        ('outpatient', 'Outpatient'),
        ('emergency', 'Emergency'),
        ('day_care', 'Day Care'),
    )
    
    SYMPTOMS_TYPE_CHOICES = (
        ('acute', 'Acute'),
        ('chronic', 'Chronic'),
        ('trauma', 'Trauma'),
        ('infectious', 'Infectious'),
        ('degenerative', 'Degenerative'),
        ('other', 'Other'),
    )
    
    # =========================
    # RELATIONSHIP
    # =========================
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, related_name='patients')
    
    # Auto-generated Patient ID
    patient_id = models.CharField(max_length=20, unique=True, blank=True)
    
    # =========================
    # PERSONAL INFO (i-viii from image)
    # =========================
    full_name = models.CharField(max_length=200)
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=10, choices=GENDER_CHOICES)
    phone = models.CharField(max_length=15)
    email = models.EmailField(blank=True, null=True)
    address = models.TextField(blank=True, null=True)
    id_card_number = models.CharField(max_length=50, unique=True)
    id_card_image = models.ImageField(
        upload_to='patient_id_cards/', 
        blank=True, 
        null=True,
        verbose_name="ID Card Image"
    )
    
    # =========================
    # GENERAL INFO (i-vii from image)
    # =========================
    blood_group = models.CharField(max_length=3, choices=BLOOD_GROUP_CHOICES)
    height_cm = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True, verbose_name="Height (cm)")
    weight_kg = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True, verbose_name="Weight (kg)")
    blood_pressure = models.CharField(max_length=20, blank=True, null=True, help_text="e.g., 120/80", verbose_name="Blood Pressure")
    pulse = models.PositiveIntegerField(blank=True, null=True, help_text="Beats per minute", verbose_name="Pulse Rate")
    temperature = models.DecimalField(max_digits=3, decimal_places=1, blank=True, null=True, verbose_name="Temperature (°C)")
    
    # =========================
    # MEDICAL CONDITION (i-xi from image)
    # =========================
    is_casualty = models.BooleanField(default=False, verbose_name="Casualty Case? (Y/N)")
    department = models.CharField(max_length=100)
    consultant_doctor = models.CharField(max_length=200, verbose_name="Consultant Doctor")
    patient_type = models.CharField(max_length=20, choices=PATIENT_TYPE_CHOICES, default='inpatient')
    admit_date = models.DateField(blank=True, null=True, verbose_name="Admission Date")
    wait_number = models.PositiveIntegerField(blank=True, null=True, verbose_name="Wait Number")
    bed_number = models.CharField(max_length=20, blank=True, null=True, verbose_name="Bed No.")
    test_reports_image = models.ImageField(upload_to='patient_test_reports/', blank=True, null=True, verbose_name="Test Reports (Image)")
    symptoms_title = models.CharField(max_length=200, blank=True, null=True)
    symptoms_type = models.CharField(max_length=20, choices=SYMPTOMS_TYPE_CHOICES, blank=True, null=True)
    symptoms_description = models.TextField(blank=True, null=True, verbose_name="Symptoms Description")
    
    # =========================
    # STATUS & TRACKING
    # =========================
    is_active = models.BooleanField(default=True)
    is_discharged = models.BooleanField(default=False)
    discharge_date = models.DateField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'patient'
        ordering = ['-created_at']
        verbose_name = "Patient"
        verbose_name_plural = "Patients"
        indexes = [
            models.Index(fields=['hospital', 'is_active']),
            models.Index(fields=['blood_group']),
            models.Index(fields=['department']),
        ]
    
    def save(self, *args, **kwargs):
        if not self.patient_id:
            last_patient = Patient.objects.order_by('-id').first()
            next_num = (last_patient.id + 1) if last_patient else 1
            self.patient_id = f"PAT-{timezone.now().strftime('%Y%m')}-{next_num:04d}"
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"{self.patient_id} - {self.full_name} ({self.blood_group})"
    
    @property
    def age(self):
        """Calculate age from DOB"""
        today = date.today()
        return today.year - self.date_of_birth.year - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))





# =========================================================
# 🏥 BLOOD REQUEST (MAIN MODEL)
# =========================================================

class BloodRequest(models.Model):

    STATUS_CHOICES = (
        ('draft', 'Draft'),
        ('submitted', 'Submitted'),
        ('pending', 'Pending'),
        ('cross_matching', 'Cross Matching'),
        ('ready', 'Ready for Pickup'),
        ('issued', 'Issued'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    )

    PRIORITY_CHOICES = (
        ('emergency', 'Emergency'),
        ('urgent', 'Urgent'),
        ('routine', 'Routine'),
        ('standby', 'Standby'),
    )

    COMPONENT_TYPE_CHOICES = (
        ('RBC', 'Red Cells'),
        ('Platelets', 'Platelets'),
        ('FFP', 'Fresh Frozen Plasma'),
        ('Cryo', 'Cryoprecipitate'),
        ('Whole_Blood', 'Whole Blood'),
    )

    # RELATIONSHIPS
    hospital = models.ForeignKey(Hospital, on_delete=models.CASCADE, related_name='blood_requests')
    accepted_by = models.ForeignKey(Donor, on_delete=models.SET_NULL, null=True, blank=True)

    # PATIENT INFO
    patient_name = models.CharField(max_length=200)
    patient_gender = models.CharField(max_length=10, blank=True, null=True, choices=(('male','Male'),('female','Female'),('other','Other')))
    patient_weight_kg = models.DecimalField(max_digits=5, decimal_places=2, blank=True, null=True)

    # BLOOD DETAILS
    blood_group = models.CharField(max_length=5, choices=(
        ('A+', 'A+'), ('A-', 'A-'), ('B+', 'B+'), ('B-', 'B-'),
        ('AB+', 'AB+'), ('AB-', 'AB-'), ('O+', 'O+'), ('O-', 'O-'),
    ))
    component_type = models.CharField(max_length=20, choices=COMPONENT_TYPE_CHOICES, default='RBC')
    quantity_units = models.PositiveIntegerField(default=1)

    # PRIORITY
    priority_level = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='routine')
    urgency = models.CharField(max_length=10, choices=(('normal','Normal'),('urgent','Urgent'),('emergency','Emergency')), default='normal')

    # CLINICAL INFO
    diagnosis = models.TextField()
    hemoglobin = models.CharField(max_length=10, blank=True, null=True)
    platelet_count = models.CharField(max_length=15, blank=True, null=True)
    inr_level = models.CharField(max_length=10, blank=True, null=True)
    description = models.TextField(blank=True, null=True)

    # WORKFLOW
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='submitted')
    clinician_name = models.CharField(max_length=200)
    clinician_contact = models.CharField(max_length=50)
    informed_consent_confirmed = models.BooleanField(default=False)

    # TRACKING
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    metadata_json = models.JSONField(blank=True, null=True)

    # TIMESTAMPS
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        db_table = 'blood_request'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['hospital', 'status']),
            models.Index(fields=['status']),
            models.Index(fields=['priority_level']),
        ]

    def __str__(self):
        return f"#{self.id} - {self.blood_group} for {self.patient_name}"

    @property
    def is_active(self):
        return self.status in ['submitted', 'pending', 'cross_matching', 'ready', 'issued']

# =========================================================
# 🚨 URGENT BLOOD REQUEST
# =========================================================

class UrgentBloodRequest(models.Model):

    STATUS_CHOICES = (
        ('submitted', 'Submitted'),
        ('processing', 'Processing'),
        ('approved', 'Approved'),
        ('completed', 'Completed'),
    )

    hospital = models.ForeignKey('Hospital', on_delete=models.CASCADE)

    patient_name = models.CharField(max_length=200)

    blood_group = models.CharField(max_length=5)

    component_type = models.CharField(max_length=20)

    quantity = models.PositiveIntegerField(default=2)

    urgency_reason = models.CharField(max_length=100)

    clinician_name = models.CharField(max_length=200)
    clinician_phone = models.CharField(max_length=20)

    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='submitted')

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'urgent_blood_request'
        ordering = ['-created_at']

    def __str__(self):
        return f"🚨 {self.patient_name} ({self.blood_group})"


# =========================================================
# 📊 REQUEST TRACKER
# =========================================================

class RequestTracker(models.Model):

    STATUS_FLOW = (
        ('requested', 'Requested'),
        ('processing', 'Processing'),
        ('ready', 'Ready'),
        ('issued', 'Issued'),
        ('completed', 'Completed'),
    )

    blood_request = models.OneToOneField(
        BloodRequest,
        on_delete=models.CASCADE,
        related_name='tracker'
    )

    hospital = models.ForeignKey('Hospital', on_delete=models.CASCADE)

    current_status = models.CharField(max_length=20, choices=STATUS_FLOW, default='requested')

    assigned_to = models.CharField(max_length=200, blank=True, null=True)

    progress_percentage = models.PositiveIntegerField(default=0)

    notes = models.TextField(blank=True, null=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'request_tracker'

    def __str__(self):
        return f"Tracker #{self.id} - Request #{self.blood_request.id}"

    def advance_status(self, new_status):
        self.current_status = new_status
        self.updated_at = timezone.now()
        self.save()