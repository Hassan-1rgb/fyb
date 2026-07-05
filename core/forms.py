from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import User, Donor, Hospital, ContactMessage, Donation, Appointment

from .models import date



class UserRegisterForm(UserCreationForm):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Enter your email'})
    )

    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2']

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        if commit:
            user.save()
        return user


class DonorForm(forms.ModelForm):
    class Meta:
        model = Donor
        fields = ['blood_group', 'phone', 'city', 'address']
        widgets = {
            'address': forms.Textarea(attrs={'rows': 2}),
        }


class HospitalForm(forms.ModelForm):
    class Meta:
        model = Hospital
        fields = ['hospital_name', 'department_name', 'phone', 'address']
        widgets = {
            'address': forms.Textarea(attrs={'rows': 2}),
        }



class ContactForm(forms.ModelForm):
    class Meta:
        model = ContactMessage
        fields = ['full_name', 'phone', 'email', 'message']

        widgets = {
            'full_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your full name'
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your phone number'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your email'
            }),
            'message': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Write your message...',
                'rows': 4
            }),
        }



# ===== DONATION FORM =====


class DonationForm(forms.ModelForm):
    MEDICAL_CHOICES = [
        ('tattoo', 'Recent Tattoo'),
        ('surgery', 'Recent Surgery'),
        ('malaria', 'Malaria History'),
    ]

    BLOOD_GROUP_CHOICES = (
        ('A+', 'A+'), ('A-', 'A-'),
        ('B+', 'B+'), ('B-', 'B-'),
        ('AB+', 'AB+'), ('AB-', 'AB-'),
        ('O+', 'O+'), ('O-', 'O-'),
    )

    full_name = forms.CharField(
        max_length=200,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Full Name',
            'readonly': True
        })
    )
    
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Email Address',
            'readonly': True
        })
    )
    
    phone = forms.CharField(
        max_length=15,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Phone Number',
            'readonly': True
        })
    )
    
    address = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Address',
            'readonly': True
        })
    )
    
    # ✅ FIXED: Hospital dropdown - OPTIONAL & SHOWS ALL HOSPITALS
    hospital = forms.ModelChoiceField(
        queryset=Hospital.objects.all(),  # Show ALL hospitals (not just verified)
        empty_label="Select Hospital (Optional)",  # Shows as default option
        widget=forms.Select(attrs={'class': 'form-control'}),
        label="Select Hospital",
        required=False  # ✅ Makes it OPTIONAL
    )

    medical_history = forms.MultipleChoiceField(
        choices=MEDICAL_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        required=False
    )

    is_healthy = forms.ChoiceField(
        choices=[(True, 'Yes'), (False, 'No')],
        widget=forms.RadioSelect,
        initial=True
    )
    
    blood_group = forms.ChoiceField(
        choices=BLOOD_GROUP_CHOICES,
        widget=forms.Select(attrs={'class': 'form-control'}),
        label='Blood Group'
    )
    
    height = forms.FloatField(
        required=False,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter height (cm)'
        })
    )
    
    weight = forms.FloatField(
        required=False,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter weight (kg)'
        })
    )
    
    units_donated = forms.IntegerField(
        min_value=1,
        initial=1,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'min': 1
        })
    )

    class Meta:
        model = Donation
        fields = [
            'full_name',
            'email',
            'phone',
            'address',
            'hospital',  # Hospital field
            'height',
            'weight',
            'blood_group',
            'units_donated',
            'is_healthy',
            'medical_history'
        ]





from .models import Appointment, BLOOD_GROUP_CHOICES, TIME_SLOTS


class AppointmentForm(forms.ModelForm):
    
    donated_before = forms.TypedChoiceField(
        label="Have you donated before?",
        choices=((True, 'Yes'), (False, 'No')),
        widget=forms.RadioSelect,
        coerce=lambda x: x == 'True'
    )

    class Meta:
        model = Appointment
        fields = [
            # Auto-filled User Info
            'name', 'email', 'phone', 'address', 'blood_group',
            
            # Appointment Details
            'appointment_date', 'time_slot', 'donation_center',
            
            # Donation History & Health
            'donated_before', 'last_donation_date', 
            'weight_check', 'is_healthy'
        ]
        
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'readonly': True,
                'placeholder': 'Auto-filled from your profile'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'readonly': True
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your phone number'
            }),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 2,
                'placeholder': 'Enter your full address'
            }),
            'blood_group': forms.Select(
                choices=[('', '-- Select Blood Group --')] + list(BLOOD_GROUP_CHOICES),
                attrs={'class': 'form-control'}
            ),
            'appointment_date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'form-control'
            }),
            'time_slot': forms.Select(attrs={
                'class': 'form-control'
            }),
            'donation_center': forms.Select(attrs={
                'class': 'form-control'
            }),
            'last_donation_date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'form-control'
            }),
            'weight_check': forms.NumberInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter weight in kg',
                'min': '30',
                'max': '200',
                'step': '0.1'
            }),
            'is_healthy': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        # ✅ Auto-fill user information when user is logged in
        if user and user.is_authenticated:
            self.fields['name'].initial = getattr(user, 'get_full_name', lambda: user.username)() or user.username
            self.fields['email'].initial = user.email
            
            # Get from user profile (customize based on your User model)
            self.fields['phone'].initial = getattr(user, 'phone', '') or ''
            self.fields['address'].initial = getattr(user, 'address', '') or ''
            self.fields['blood_group'].initial = getattr(user, 'blood_group', '') or ''

        # Filter only verified hospitals
        self.fields['donation_center'].queryset = Hospital.objects.filter(is_verified=True)
        self.fields['donation_center'].empty_label = "Select a Hospital"