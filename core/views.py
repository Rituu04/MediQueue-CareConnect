from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib import messages
from django.db import transaction
from django.db.models import F, Max
from django.utils import timezone
from .models import Clinic, TokenBooking, PharmacyStock, Reservation, UserProfile
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from functools import wraps
import csv
from django.http import HttpResponse



def _redirect_by_role(user):
    if user.is_superuser:
        return redirect("core:admin_panel")
    profile = getattr(user, "profile", None)
    if profile:
        if profile.role == UserProfile.Role.CLINIC:
            return redirect("core:clinic_panel")
        elif profile.role == UserProfile.Role.PHARMACY:
            return redirect("core:pharmacy_panel")
        elif profile.role == UserProfile.Role.ADMIN:
            return redirect("core:admin_panel")
    return redirect("core:dashboard")


def login_view(request):
    if request.user.is_authenticated:
        return _redirect_by_role(request.user)

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f"Welcome back, {user.username}!")
            return _redirect_by_role(user)
        messages.error(request, "Invalid username or password.")

    return render(request, "core/login.html")


def register_view(request):
    if request.user.is_authenticated:
        return _redirect_by_role(request.user)

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        role = request.POST.get("role", UserProfile.Role.PATIENT)

        if not username or not password:
            messages.error(request, "Username and password are required.")
        elif User.objects.filter(username=username).exists():
            messages.error(request, "This username is already taken.")
        else:
            user = User.objects.create_user(username=username, email=email, password=password)
            UserProfile.objects.create(user=user, role=role)
            login(request, user)
            messages.success(request, f"Account created as {role.title()}!")
            return _redirect_by_role(user)

    return render(request, "core/register.html")


def logout_view(request):
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("core:login")

def role_required(allowed_roles):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect("core:login")
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)
            profile = getattr(request.user, "profile", None)
            if profile and profile.role in allowed_roles:
                return view_func(request, *args, **kwargs)
            raise PermissionDenied("You do not have permission to access that page.")
        return _wrapped_view
    return decorator

def _expire_old_reservations():
    """Automatically mark expired RESERVED items as EXPIRED and restore stock."""
    expired_qs = Reservation.objects.select_related("stock_item").filter(
        status=Reservation.Status.RESERVED,
        expires_at__lte=timezone.now(),
    )
    for res in expired_qs:
        with transaction.atomic():
            res.status = Reservation.Status.EXPIRED
            res.save(update_fields=["status"])
            PharmacyStock.objects.filter(id=res.stock_item.id).update(
                available_units=F("available_units") + res.quantity
            )

@login_required(login_url="core:login")
@role_required([UserProfile.Role.PATIENT])
def dashboard(request):
    _expire_old_reservations()

    query = request.GET.get("q", "").strip()
    area_filter = request.GET.get("area", "").strip()
    type_filter = request.GET.get("type", "").strip()

    clinics = Clinic.objects.filter(is_verified=True).order_by("id")
    stock_items = PharmacyStock.objects.filter(is_verified=True).order_by("id")

    if query:
        stock_items = (
            stock_items.filter(item_name__icontains=query)
            | PharmacyStock.objects.filter(
                is_verified=True, blood_group__iexact=query
            )
            | PharmacyStock.objects.filter(
                is_verified=True, store_name__icontains=query
            )
        )
    if area_filter:
        clinics = clinics.filter(area__icontains=area_filter)
        stock_items = stock_items.filter(area__icontains=area_filter)
    if type_filter in [
        PharmacyStock.ItemType.MEDICINE,
        PharmacyStock.ItemType.BLOOD,
        PharmacyStock.ItemType.EQUIPMENT,
    ]:
        stock_items = stock_items.filter(item_type=type_filter)

    recent_bookings = TokenBooking.objects.select_related("clinic").order_by(
        "-created_at"
    )[:10]
    recent_reservations = Reservation.objects.select_related("stock_item").order_by(
        "-id"
    )[:10]

    context = {
        "clinics": clinics,
        "stock_items": stock_items.distinct(),
        "recent_bookings": recent_bookings,
        "recent_reservations": recent_reservations,
        "query": query,
        "area_filter": area_filter,
        "type_filter": type_filter,
    }
    return render(request, "core/dashboard.html", context)

@login_required(login_url="core:login")
@role_required([UserProfile.Role.PATIENT])
def book_token(request):
    if request.method == "POST":
        clinic_id = request.POST.get("clinic_id")
        patient_name = request.POST.get("patient_name", "").strip()

        if not clinic_id or not patient_name:
            messages.error(request, "Please select a clinic and enter your name.")
            return redirect("core:dashboard")

        clinic = get_object_or_404(Clinic, id=clinic_id, is_verified=True)
        with transaction.atomic():
            last_num = (
                TokenBooking.objects.filter(clinic=clinic).aggregate(
                    max_tok=Max("token_number")
                )["max_tok"]
                or clinic.current_token
            )
            next_num = last_num + 1

            booking = TokenBooking.objects.create(
                clinic=clinic,
                patient_name=patient_name,
                token_number=next_num,
                is_emergency=False,
                status=TokenBooking.Status.WAITING,
            )
            if clinic.current_token == 0:
                clinic.current_token = next_num
                clinic.save(update_fields=["current_token"])

        messages.success(
            request,
            f"Token #{booking.token_number} booked at {clinic.name}. Est. wait: {booking.estimated_wait_mins} mins.",
        )
    return redirect("core:dashboard")

@login_required(login_url="core:login")
@role_required([UserProfile.Role.PATIENT])
def live_queue_status(request, clinic_id):
    clinic = get_object_or_404(Clinic, id=clinic_id)
    waiting_bookings = [
        {
            "id": b.id,
            "token_number": b.token_number,
            "patient_name": b.patient_name,
            "is_emergency": b.is_emergency,
            "est_wait_mins": b.estimated_wait_mins,
        }
        for b in TokenBooking.objects.filter(
            clinic=clinic, status=TokenBooking.Status.WAITING
        )
    ]
    return JsonResponse({
        "clinic_id": clinic.id,
        "clinic_name": clinic.name,
        "current_token": clinic.current_token,
        "avg_wait_mins": clinic.avg_wait_mins,
        "is_open": clinic.is_open,
        "waiting_bookings": waiting_bookings,
    })

@login_required(login_url="core:login")
@role_required([UserProfile.Role.CLINIC])
def clinic_panel(request):
    if request.user.is_superuser:
        clinics = Clinic.objects.prefetch_related("bookings").order_by("id")
    else:
        clinics = Clinic.objects.filter(owner=request.user).prefetch_related("bookings").order_by("id")
    return render(request, "core/clinic_panel.html", {"clinics": clinics})  

def _get_owned_clinic_or_404(request, clinic_id):
    if request.user.is_superuser:
        return get_object_or_404(Clinic, id=clinic_id)
    return get_object_or_404(Clinic, id=clinic_id, owner=request.user)


def _get_owned_stock_or_404(request, stock_id):
    if request.user.is_superuser:
        return get_object_or_404(PharmacyStock, id=stock_id)
    return get_object_or_404(PharmacyStock, id=stock_id, owner=request.user)

@login_required(login_url="core:login")
@role_required([UserProfile.Role.CLINIC])
def next_token(request, clinic_id):
    if request.method == "POST":
        clinic = _get_owned_clinic_or_404(request, clinic_id)
        with transaction.atomic():
            TokenBooking.objects.filter(
                clinic=clinic, status=TokenBooking.Status.IN_CONSULTATION
            ).update(status=TokenBooking.Status.COMPLETED)

            next_waiting = TokenBooking.objects.filter(
                clinic=clinic, status=TokenBooking.Status.WAITING
            ).first()
            if next_waiting:
                next_waiting.status = TokenBooking.Status.IN_CONSULTATION
                next_waiting.save(update_fields=["status"])
                clinic.current_token = next_waiting.token_number
                clinic.save(update_fields=["current_token"])
                messages.success(
                    request,
                    f"Now serving Token #{next_waiting.token_number} ({next_waiting.patient_name}).",
                )
            else:
                clinic.current_token = F("current_token") + 1
                clinic.save(update_fields=["current_token"])
                messages.info(request, "No waiting patients; queue counter moved forward.")
    return redirect("core:clinic_panel")

@login_required(login_url="core:login")
@role_required([UserProfile.Role.CLINIC])
def add_emergency_token(request, clinic_id):
    if request.method == "POST":
        clinic = _get_owned_clinic_or_404(request, clinic_id)
        patient_name = (
            request.POST.get("patient_name", "Emergency Patient").strip()
            or "Emergency Patient"
        )
        with transaction.atomic():
            new_tok_num = clinic.current_token + 1
            TokenBooking.objects.create(
                clinic=clinic,
                patient_name=patient_name,
                token_number=new_tok_num,
                is_emergency=True,
                status=TokenBooking.Status.WAITING,
            )
        messages.warning(
            request,
            f"Emergency Priority Token #{new_tok_num} added for {patient_name}.",
        )
    return redirect("core:clinic_panel")

@login_required(login_url="core:login")
@role_required([UserProfile.Role.CLINIC])
def toggle_clinic_status(request, clinic_id):
    if request.method == "POST":
        clinic = _get_owned_clinic_or_404(request, clinic_id)
        clinic.is_open = not clinic.is_open
        clinic.save(update_fields=["is_open"])
        state = "Open" if clinic.is_open else "Closed / On Break"
        messages.info(request, f"{clinic.name} status changed to {state}.")
    return redirect("core:clinic_panel")

@login_required(login_url="core:login")
@role_required([UserProfile.Role.PHARMACY])
def pharmacy_panel(request):
    _expire_old_reservations()
    code_query = request.GET.get("code", "").strip()

    if request.user.is_superuser:
        stocks = PharmacyStock.objects.order_by("id")
        reservations = Reservation.objects.select_related("stock_item").order_by("-id")
    else:
        stocks = PharmacyStock.objects.filter(owner=request.user).order_by("id")
        reservations = Reservation.objects.select_related("stock_item").filter(
            stock_item__owner=request.user
        ).order_by("-id")

    if code_query:
        reservations = reservations.filter(pickup_code__icontains=code_query)

    return render(
        request,
        "core/pharmacy_panel.html",
        {"stocks": stocks, "reservations": reservations, "code_query": code_query},
    )
    
@login_required(login_url="core:login")
@role_required([UserProfile.Role.PHARMACY])
def add_stock_item(request):
    if request.method == "POST":
        store_name = request.POST.get("store_name", "").strip()
        area = request.POST.get("area", "").strip()
        item_type = request.POST.get("item_type", PharmacyStock.ItemType.MEDICINE)
        item_name = request.POST.get("item_name", "").strip()
        blood_group = request.POST.get("blood_group", "").strip() or None
        units = int(request.POST.get("available_units", 1) or 1)
        price = request.POST.get("price", "0.00") or "0.00"

        if store_name and area and item_name:
            PharmacyStock.objects.create(
                owner=request.user,
                store_name=store_name,
                area=area,
                item_type=item_type,
                item_name=item_name,
                blood_group=blood_group if item_type == PharmacyStock.ItemType.BLOOD else None,
                available_units=max(0, units),
                price=price,
                is_verified=True,
            )
            messages.success(request, f'Added "{item_name}" to {store_name}.')
        else:
            messages.error(request, "Store name, area, and item name are required.")
    return redirect("core:pharmacy_panel")

@login_required(login_url="core:login")
@role_required([UserProfile.Role.PHARMACY])
def adjust_stock(request, stock_id, action):
    if request.method == "POST":
        stock = _get_owned_stock_or_404(request, stock_id)
        if action == "inc":
            stock.available_units = F("available_units") + 1
            stock.save(update_fields=["available_units"])
        elif action == "dec" and stock.available_units > 0:
            stock.available_units = F("available_units") - 1
            stock.save(update_fields=["available_units"])
    return redirect("core:pharmacy_panel")

@login_required(login_url="core:login")
@role_required([UserProfile.Role.PATIENT])
def reserve_stock(request, stock_id):
    if request.method == "POST":
        _expire_old_reservations()
        patient_name = request.POST.get("patient_name", "").strip()
        qty = int(request.POST.get("quantity", 1) or 1)

        if not patient_name:
            messages.error(request, "Please enter your name to reserve.")
            return redirect("core:dashboard")

        with transaction.atomic():
            stock = get_object_or_404(
                PharmacyStock.objects.select_for_update(), id=stock_id
            )
            if qty < 1 or stock.available_units < qty:
                messages.error(request, "Not enough stock available for hold.")
                return redirect("core:dashboard")

            stock.available_units = F("available_units") - qty
            stock.save(update_fields=["available_units"])

            res = Reservation.objects.create(
                stock_item=stock,
                patient_name=patient_name,
                quantity=qty,
                status=Reservation.Status.RESERVED,
            )

        messages.success(
            request,
            f"Hold confirmed for {qty} unit(s) of {stock.item_name}. Pickup Code: {res.pickup_code} (1-hour hold).",
        )
    return redirect("core:dashboard")

@login_required(login_url="core:login")
@role_required([UserProfile.Role.PHARMACY])
def handle_reservation(request, res_id, action):
    if request.method == "POST":
        with transaction.atomic():
            res = get_object_or_404(
                Reservation.objects.select_related("stock_item"), id=res_id
            )
            if not request.user.is_superuser and res.stock_item.owner != request.user:
                raise PermissionDenied("Not your reservation.")
            
            if res.status == Reservation.Status.RESERVED:
                if action == "pickup":
                    res.status = Reservation.Status.PICKED_UP
                    res.save(update_fields=["status"])
                    messages.success(request, f"Code {res.pickup_code} marked as Picked Up.")
                elif action == "cancel":
                    res.status = Reservation.Status.CANCELLED
                    res.save(update_fields=["status"])
                    PharmacyStock.objects.filter(id=res.stock_item.id).update(
                        available_units=F("available_units") + res.quantity
                    )
                    messages.info(
                        request, f"Code {res.pickup_code} cancelled; stock restored."
                    )
    return redirect("core:pharmacy_panel")

@login_required(login_url="core:login")
@role_required([UserProfile.Role.ADMIN])
def admin_panel(request):
    pending_clinics = Clinic.objects.filter(is_verified=False)
    verified_clinics = Clinic.objects.filter(is_verified=True)
    pending_stocks = PharmacyStock.objects.filter(is_verified=False)
    verified_stocks = PharmacyStock.objects.filter(is_verified=True)

    stats = {
        "total_clinics": Clinic.objects.count(),
        "total_bookings": TokenBooking.objects.count(),
        "total_stock_items": PharmacyStock.objects.count(),
        "total_reservations": Reservation.objects.count(),
    }
    return render(
        request,
        "core/admin_panel.html",
        {
            "pending_clinics": pending_clinics,
            "verified_clinics": verified_clinics,
            "pending_stocks": pending_stocks,
            "verified_stocks": verified_stocks,
            "stats": stats,
        },
    )

@login_required(login_url="core:login")
@role_required([UserProfile.Role.ADMIN])
def verify_entity(request, entity_type, entity_id):
    if request.method == "POST":
        if entity_type == "clinic":
            clinic = get_object_or_404(Clinic, id=entity_id)
            clinic.is_verified = True
            clinic.save(update_fields=["is_verified"])
            messages.success(request, f'Verified clinic "{clinic.name}".')
        elif entity_type == "stock":
            stock = get_object_or_404(PharmacyStock, id=entity_id)
            stock.is_verified = True
            stock.save(update_fields=["is_verified"])
            messages.success(request, f'Verified stock item "{stock.item_name}".')
    return redirect("core:admin_panel")


@login_required(login_url="core:login")
@role_required([UserProfile.Role.CLINIC, UserProfile.Role.ADMIN])
def clinic_display(request, clinic_id):
    clinic = get_object_or_404(Clinic, id=clinic_id)
    if not request.user.is_superuser and clinic.owner != request.user:
        messages.error(request, "You do not have permission to view this display.")
        return _redirect_by_role(request.user)

    waiting = clinic.bookings.filter(status="Waiting").order_by("-is_emergency", "token_number")[:4]
    emergency = waiting.filter(is_emergency=True).first()
    return render(
        request,
        "core/clinic_display.html",
        {"clinic": clinic, "waiting": waiting, "emergency": emergency},
    )

@login_required(login_url="core:login")
@role_required([UserProfile.Role.ADMIN])
def export_report_csv(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="mediqueue_report.csv"'
    writer = csv.writer(response)
    writer.writerow(["Type", "Name / Code", "Area / Store", "Status / Units"])

    for c in Clinic.objects.all():
        writer.writerow(["Clinic", c.name, c.area, f"Token #{c.current_token}"])
    for s in PharmacyStock.objects.all():
        writer.writerow(["Stock", s.item_name, s.store_name, s.available_units])
    for r in Reservation.objects.select_related("stock_item").all():
        writer.writerow(["Reservation", r.pickup_code, r.stock_item.store_name, r.status])

    return response