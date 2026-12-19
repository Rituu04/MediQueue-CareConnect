from django.contrib import admin
from .models import Clinic, TokenBooking, PharmacyStock, Reservation, UserProfile

admin.site.register(Clinic)
admin.site.register(TokenBooking)
admin.site.register(PharmacyStock)
admin.site.register(Reservation)
admin.site.register(UserProfile)