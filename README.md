# MediQueue-CareConnect

**MediQueue (CareConnect)** is a smart healthcare queue management and emergency resource finder web application built with **Django** and **MySQL**. It helps patients avoid long clinic waiting times and quickly locate nearby medicines, blood groups, and medical equipment with 1-hour pickup holds.

---

## Project Overview

In local clinics and pharmacies, patients often face uncertain wait times and have to call multiple stores during emergencies. **MediQueue** solves this by connecting four stakeholders on a single role-based platform:

* **Patients** can track live clinic tokens in real time, book regular appointments, and reserve emergency stock for 1 hour.
* **Clinics / Doctors** can manage live queues, call the next patient, and prioritize emergency walk-ins.
* **Pharmacies & Blood Banks** can maintain live stock counts and handle incoming pickup reservations.
* **Admins** can verify clinics and pharmacies before they appear in public patient search.

---

## Key Features

* **Role-Based Dashboards:** Dedicated, permission-isolated interfaces for **Patient** (`/`), **Clinic / Doctor** (`/clinic/`), **Pharmacy & Blood Bank** (`/pharmacy/`), and **Admin** (`/admin-panel/`).
* **Live Queue Tracking:** Real-time token updates on the patient dashboard using **5-second AJAX polling** (`fetch()`), showing current token number, open/break status, average wait time, and waiting count without reloading the page.
* **Emergency Priority Tokens:** Clinics can insert urgent patients directly at the front of the waiting queue.
* **Emergency Medicine, Blood & Equipment Finder:** Search and filter verified inventory by **area**, **item type** (Medicine, Blood, Equipment), or **keyword**.
* **1-Hour Stock Reservations:** Patients can hold available items and receive a unique pickup code (e.g., `MQ-4821`) valid for 1 hour.
* **Admin Verification Workflow:** Newly registered clinics and pharmacies remain pending until approved by an admin.
* **Security & Ownership Guards:**
  * Strict role decorators (`role_required`) prevent unauthorized access across dashboards (`403 Forbidden`).
  * POST ownership checks (`_get_owned_clinic_or_404`, `_get_owned_stock_or_404`) ensure clinics and pharmacies can only modify their own data.
  * Sensitive credentials (`DJANGO_SECRET_KEY`, `DB_USER`, `DB_PASSWORD`) are isolated in a local `.env` file using `python-dotenv` and excluded from Git via `.gitignore`.

---

## Tech Stack

* **Backend:** Python 3.10, Django 5.2.20
* **Database:** MySQL (`mediqueue_db`) via PyMySQL
* **Frontend:** HTML5, CSS3, Bootstrap 5, JavaScript (`fetch` API)
* **Configuration & Security:** `python-dotenv`, Django Auth & Role-Based Access Control

---

## Project Structure

* `mediqueue_core/` — Django project settings, root URL routing, and environment variable loading.
* `core/` — Core application containing models (`UserProfile`, `Clinic`, `TokenBooking`, `PharmacyStock`, `Reservation`), views, URLs, migrations, and templates.
* `index.html` — Standalone interactive UI prototype showcasing the Ahmedabad demo scenario.
* `requirements.txt` — Python dependencies list.
