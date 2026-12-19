from datetime import timedelta
import uuid
from django.db import models
from django.utils import timezone
from django.contrib.auth.models import User


def default_expiry():
    return timezone.now() + timedelta(hours=1)


def generate_pickup_code():
    return f"MQ-{uuid.uuid4().hex[:6].upper()}"


class Clinic(models.Model):
    owner = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_clinics",
    )
    name = models.CharField(max_length=200)
    area = models.CharField(max_length=120)
    specialty = models.CharField(max_length=120)
    current_token = models.PositiveIntegerField(default=0)
    avg_wait_mins = models.PositiveIntegerField(default=10)
    is_open = models.BooleanField(default=True)
    is_verified = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.name} ({self.area})"


class TokenBooking(models.Model):
    class Status(models.TextChoices):
        WAITING = "WAITING", "Waiting"
        IN_CONSULTATION = "IN_CONSULTATION", "In Consultation"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    clinic = models.ForeignKey(
        Clinic,
        on_delete=models.CASCADE,
        related_name="bookings",
    )
    patient_name = models.CharField(max_length=150)
    token_number = models.PositiveIntegerField()
    is_emergency = models.BooleanField(default=False)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.WAITING,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_emergency", "token_number"]

    @property
    def estimated_wait_mins(self):
        if self.status != self.Status.WAITING:
            return 0
        ahead = max(0, self.token_number - self.clinic.current_token)
        return ahead * self.clinic.avg_wait_mins

    def __str__(self):
        tag = " [EMERGENCY]" if self.is_emergency else ""
        return f"#{self.token_number}{tag} - {self.patient_name}"


class PharmacyStock(models.Model):
    owner = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_stocks",
    )
    class ItemType(models.TextChoices):
        MEDICINE = "MEDICINE", "Medicine"
        BLOOD = "BLOOD", "Blood"
        EQUIPMENT = "EQUIPMENT", "Equipment"

    store_name = models.CharField(max_length=200)
    area = models.CharField(max_length=120)
    item_type = models.CharField(max_length=20, choices=ItemType.choices)
    item_name = models.CharField(max_length=200)
    blood_group = models.CharField(max_length=10, blank=True, null=True)
    available_units = models.PositiveIntegerField(default=0)
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_verified = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.item_name} - {self.store_name}"


class Reservation(models.Model):
    class Status(models.TextChoices):
        RESERVED = "RESERVED", "Reserved"
        PICKED_UP = "PICKED_UP", "Picked Up"
        EXPIRED = "EXPIRED", "Expired"
        CANCELLED = "CANCELLED", "Cancelled"

    stock_item = models.ForeignKey(
        PharmacyStock,
        on_delete=models.CASCADE,
        related_name="reservations",
    )
    patient_name = models.CharField(max_length=150)
    quantity = models.PositiveIntegerField(default=1)
    pickup_code = models.CharField(max_length=32, default=generate_pickup_code, unique=True)
    expires_at = models.DateTimeField(default=default_expiry)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.RESERVED,
    )

    @property
    def is_expired(self):
        return timezone.now() > self.expires_at

    def __str__(self):
        return f"{self.pickup_code} - {self.patient_name}"
    


class UserProfile(models.Model):
    class Role(models.TextChoices):
        PATIENT = "PATIENT", "Patient"
        CLINIC = "CLINIC", "Clinic / Doctor"
        PHARMACY = "PHARMACY", "Pharmacy / Blood Bank"
        ADMIN = "ADMIN", "Admin"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PATIENT)

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"