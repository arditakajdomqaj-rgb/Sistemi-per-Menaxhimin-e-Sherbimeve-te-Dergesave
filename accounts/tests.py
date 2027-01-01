"""Testet e autentikimit, korriereve dhe faqezimit."""

from datetime import timedelta

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.utils import timezone

from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase, APIClient

from shipments import services
from shipments.models import Shipment, ShipmentStatus

from .models import User


PASSWORD = "Test1234!"


def make_user(username, role, **extra):

    user = User(
        username=username,
        email=f"{username}@test.local",
        role=role,
        **extra
    )

    user.set_password(PASSWORD)
    user.save()

    return user


class LoginTests(APITestCase):

    def setUp(self):

        cache.clear()

        self.admin = make_user(
            "admin",
            User.Role.ADMIN,
            first_name="Ardita",
            last_name="Admin"
        )

    def test_T01_login_me_kredenciale_te_sakta(self):

        res = self.client.post(
            "/api/auth/login",
            {"username": "admin", "password": PASSWORD},
            format="json"
        )

        self.assertEqual(res.status_code, 200)
        self.assertIn("expires_at", res.data)
        self.assertNotIn("token", res.data)
        self.assertEqual(res.data["user"]["role"], "ADMIN")
        self.assertNotIn("password", res.data["user"])

        self.assertIn(
            settings.SESSION_COOKIE_NAME,
            res.cookies
        )

        cookie = res.cookies[settings.SESSION_COOKIE_NAME]

        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")

        self.assertEqual(
            self.client.get("/api/auth/me").status_code,
            200
        )

    def test_T02_login_me_password_te_gabuar(self):

        res = self.client.post(
            "/api/auth/login",
            {"username": "admin", "password": "gabim"},
            format="json"
        )

        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.data["error"], "INVALID_CREDENTIALS")

        self.assertNotIn(
            settings.SESSION_COOKIE_NAME,
            res.cookies
        )

    def test_T03_login_me_fusha_bosh(self):

        res = self.client.post(
            "/api/auth/login",
            {"username": "", "password": ""},
            format="json"
        )

        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["error"], "VALIDATION_ERROR")

    def test_T04_korrieri_i_caktivizuar_nuk_hyn(self):

        make_user(
            "korrier1",
            User.Role.COURIER,
            is_active=False
        )

        res = self.client.post(
            "/api/auth/login",
            {"username": "korrier1", "password": PASSWORD},
            format="json"
        )

        self.assertEqual(res.status_code, 401)

    def test_T05_pas_logout_sesioni_nuk_vlen_me(self):

        login = self.client.post(
            "/api/auth/login",
            {"username": "admin", "password": PASSWORD},
            format="json"
        )

        session_key = login.cookies[
            settings.SESSION_COOKIE_NAME
        ].value

        self.assertEqual(
            self.client.post("/api/auth/logout").status_code,
            200
        )

        self.assertFalse(
            Session.objects.filter(
                session_key=session_key
            ).exists()
        )

        old_client = APIClient()

        old_client.cookies[
            settings.SESSION_COOKIE_NAME
        ] = session_key

        res = old_client.get("/api/auth/me")

        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.data["error"], "NOT_AUTHENTICATED")

    def test_T06_endpoint_i_mbrojtur_pa_sesion(self):

        res = self.client.get("/api/shipments")

        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.data["success"], False)
        self.assertEqual(res.data["error"], "NOT_AUTHENTICATED")

    def test_T14_shume_prova_login_bllokohen(self):

        for _ in range(10):

            self.client.post(
                "/api/auth/login",
                {"username": "admin", "password": "gabim"},
                format="json"
            )

        res = self.client.post(
            "/api/auth/login",
            {"username": "admin", "password": PASSWORD},
            format="json"
        )

        self.assertEqual(res.status_code, 429)
        self.assertEqual(res.data["error"], "TOO_MANY_ATTEMPTS")

    def test_T07_password_ruhet_i_hashuar(self):

        stored = User.objects.get(
            username="admin"
        ).password

        self.assertNotEqual(stored, PASSWORD)
        self.assertTrue(stored.startswith("pbkdf2_sha256$"))


    # KERKESA 2 - SIGURIA E SESIONIT

    def test_sesioni_i_skaduar_refuzohet(self):

        login = self.client.post(
            "/api/auth/login",
            {"username": "admin", "password": PASSWORD},
            format="json"
        )

        session_key = login.cookies[
            settings.SESSION_COOKIE_NAME
        ].value

        Session.objects.filter(
            session_key=session_key
        ).update(
            expire_date=timezone.now() - timedelta(seconds=1)
        )

        res = self.client.get("/api/auth/me")

        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.data["error"], "NOT_AUTHENTICATED")

    def test_login_pa_csrf_refuzohet(self):

        client = APIClient(enforce_csrf_checks=True)

        res = client.post(
            "/api/auth/login",
            {"username": "admin", "password": PASSWORD},
            format="json"
        )

        self.assertEqual(res.status_code, 403)

    def test_login_dhe_logout_me_csrf(self):

        client = APIClient(enforce_csrf_checks=True)

        client.get("/login")

        csrf = client.cookies[
            settings.CSRF_COOKIE_NAME
        ].value

        res = client.post(
            "/api/auth/login",
            {"username": "admin", "password": PASSWORD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf
        )

        self.assertEqual(res.status_code, 200)

        res = client.post("/api/auth/logout")

        self.assertEqual(res.status_code, 403)

        csrf = client.cookies[
            settings.CSRF_COOKIE_NAME
        ].value

        res = client.post(
            "/api/auth/logout",
            HTTP_X_CSRFTOKEN=csrf
        )

        self.assertEqual(res.status_code, 200)

    def test_token_i_vjeter_refuzohet(self):

        token = Token.objects.create(user=self.admin)

        client = APIClient()

        client.credentials(
            HTTP_AUTHORIZATION="Token " + token.key
        )

        res = client.get("/api/auth/me")

        self.assertEqual(res.status_code, 403)


class CourierManagementTests(APITestCase):

    def setUp(self):

        self.admin = make_user(
            "admin",
            User.Role.ADMIN
        )

        self.courier = make_user(
            "korrier1",
            User.Role.COURIER,
            first_name="Arben",
            last_name="Gashi"
        )

        self.client.force_authenticate(self.admin)

    def new_courier(self, **changes):

        data = {
            "username": "korrier9",
            "first_name": "Blerta",
            "last_name": "Krasniqi",
            "email": "blerta@test.local",
            "phone": "+38344111222",
            "password": "Sekret123!"
        }

        data.update(changes)

        return self.client.post(
            "/api/couriers",
            data,
            format="json"
        )

    def test_T08_admini_krijon_korrier(self):

        res = self.new_courier()

        self.assertEqual(res.status_code, 201)

        user = User.objects.get(username="korrier9")

        self.assertEqual(user.role, User.Role.COURIER)
        self.assertTrue(user.check_password("Sekret123!"))
        self.assertNotIn("password", res.data)

    def test_T09_username_ekzistues_refuzohet(self):

        res = self.new_courier(username="korrier1")

        self.assertEqual(res.status_code, 400)
        self.assertIn("username", res.data["details"])

    def test_T10_password_me_i_shkurter_se_8_refuzohet(self):

        res = self.new_courier(password="123")

        self.assertEqual(res.status_code, 400)
        self.assertIn("password", res.data["details"])

    def test_T11_roli_nuk_mund_te_ndryshohet_nga_klienti(self):

        res = self.client.patch(
            f"/api/couriers/{self.courier.id}",
            {"role": "ADMIN"},
            format="json"
        )

        self.assertEqual(res.status_code, 200)

        self.courier.refresh_from_db()

        self.assertEqual(
            self.courier.role,
            User.Role.COURIER
        )

    def test_T12_korrieri_nuk_menaxhon_korrieret(self):

        self.client.force_authenticate(self.courier)

        self.assertEqual(
            self.client.get("/api/couriers").status_code,
            403
        )

        self.assertEqual(
            self.new_courier().status_code,
            403
        )

    def test_T13_admini_caktivizon_korrierin(self):

        res = self.client.patch(
            f"/api/couriers/{self.courier.id}",
            {"is_active": False},
            format="json"
        )

        self.assertEqual(res.status_code, 200)

        self.courier.refresh_from_db()

        self.assertFalse(self.courier.is_active)


    # KERKESA 9 - VALIDIMI I PASSWORD-IT DHE TELEFONIT

    def test_password_et_e_dobeta_refuzohen(self):

        passwords = [
            "12345678",
            "password",
            "korrier9"
        ]

        for password in passwords:

            with self.subTest(password=password):

                res = self.new_courier(
                    password=password
                )

                self.assertEqual(res.status_code, 400)

                self.assertIn(
                    "password",
                    res.data["details"]
                )

                self.assertFalse(
                    User.objects.filter(
                        username="korrier9"
                    ).exists()
                )

    def test_password_i_forte_dhe_telefoni_me_hapesira_pranohen(self):

        strong_password = "H7!vR2@qL9#x"

        phone = "+123 456 789 012 345"

        res = self.new_courier(
            password=strong_password,
            phone=phone
        )

        self.assertEqual(res.status_code, 201)

        user = User.objects.get(
            username="korrier9"
        )

        self.assertTrue(
            user.check_password(strong_password)
        )

        self.assertNotEqual(
            user.password,
            strong_password
        )

        self.assertEqual(user.phone, phone)
        self.assertNotIn("password", res.data)

    def test_numrat_e_pavlefshem_refuzohen(self):

        invalid_phones = [
            "1234567",
            "1 2 3 4 5 6 7",
            "1234567890123456",
            "044abc123",
            "++38344123456"
        ]

        for phone in invalid_phones:

            with self.subTest(phone=phone):

                res = self.new_courier(
                    phone=phone
                )

                self.assertEqual(res.status_code, 400)

                self.assertIn(
                    "phone",
                    res.data["details"]
                )

                self.assertFalse(
                    User.objects.filter(
                        username="korrier9"
                    ).exists()
                )

    def test_telefoni_i_pavlefshem_gjate_ndryshimit_refuzohet(self):

        old_phone = self.courier.phone

        res = self.client.patch(
            f"/api/couriers/{self.courier.id}",
            {"phone": "12 34 56"},
            format="json"
        )

        self.assertEqual(res.status_code, 400)

        self.assertIn(
            "phone",
            res.data["details"]
        )

        self.courier.refresh_from_db()

        self.assertEqual(
            self.courier.phone,
            old_phone
        )

    def test_telefoni_opsional_lejohet_bosh(self):

        res = self.new_courier(phone="")

        self.assertEqual(res.status_code, 201)

        user = User.objects.get(
            username="korrier9"
        )

        self.assertEqual(user.phone, "")


# KERKESA 6 - CAKTIVIZIMI I KORRIEREVE

class CourierDeactivationTests(APITestCase):

    def setUp(self):

        self.admin = make_user(
            "admin",
            User.Role.ADMIN
        )

        self.courier = make_user(
            "korrier1",
            User.Role.COURIER
        )

        self.other = make_user(
            "korrier2",
            User.Role.COURIER
        )

        self.client.force_authenticate(self.admin)

    def create_shipment(self, status):

        return Shipment.objects.create(
            created_by=self.admin,
            courier=self.courier,
            weight_kg=2,
            price=5,
            status=status
        )

    def deactivate(self):

        return self.client.patch(
            f"/api/couriers/{self.courier.id}",
            {"is_active": False},
            format="json"
        )

    def test_caktivizimi_me_dergesa_aktive_refuzohet(self):

        for status in (
            ShipmentStatus.ASSIGNED,
            ShipmentStatus.PICKED_UP,
            ShipmentStatus.IN_TRANSIT,
            ShipmentStatus.FAILED
        ):

            with self.subTest(status=status):

                shipment = self.create_shipment(status)

                res = self.deactivate()

                self.assertEqual(res.status_code, 409)

                self.assertEqual(
                    res.data["error"],
                    "COURIER_HAS_ACTIVE_SHIPMENTS"
                )

                self.courier.refresh_from_db()

                self.assertTrue(self.courier.is_active)

                shipment.delete()

    def test_caktivizimi_pas_transferimit_lejohet(self):

        shipment = self.create_shipment(
            ShipmentStatus.ASSIGNED
        )

        services.assign_courier(
            shipment,
            self.other.id,
            self.admin
        )

        res = self.deactivate()

        self.assertEqual(res.status_code, 200)

        self.courier.refresh_from_db()

        self.assertFalse(self.courier.is_active)

    def test_caktivizimi_me_dergesa_te_perfunduara_lejohet(self):

        self.create_shipment(ShipmentStatus.DELIVERED)

        self.create_shipment(ShipmentStatus.CANCELLED)

        res = self.deactivate()

        self.assertEqual(res.status_code, 200)

        self.courier.refresh_from_db()

        self.assertFalse(self.courier.is_active)


# KERKESA 7 - FAQEZIMI I KORRIEREVE

class CourierPaginationTests(APITestCase):

    def test_korrieret_lexohen_ne_te_gjitha_faqet(self):

        admin = make_user(
            "admin",
            User.Role.ADMIN
        )

        self.client.force_authenticate(admin)

        # Krijon 45 korriere testues

        User.objects.bulk_create([
            User(
                username=f"pagination_test_{i}",
                first_name="Test",
                last_name="Courier",
                email=f"pagination_test_{i}@test.local",
                role=User.Role.COURIER,
                password="!"
            )

            for i in range(1, 46)
        ])

        ids = []

        # Kontrollon tri faqet e API-se

        for page, expected_count in [
            (1, 20),
            (2, 20),
            (3, 5)
        ]:

            res = self.client.get(
                "/api/couriers",
                {"page": page}
            )

            self.assertEqual(res.status_code, 200)

            self.assertEqual(
                res.data["count"],
                45
            )

            self.assertEqual(
                len(res.data["results"]),
                expected_count
            )

            ids.extend(
                courier["id"]
                for courier in res.data["results"]
            )

            if page < 3:

                self.assertIsNotNone(
                    res.data["next"]
                )

            else:

                self.assertIsNone(
                    res.data["next"]
                )

        # Asnje korrier nuk duhet te mungoje

        self.assertEqual(len(ids), 45)

        # Asnje korrier nuk duhet te perseritet

        self.assertEqual(len(set(ids)), 45)

        # Renditja duhet te jete e qendrueshme

        self.assertEqual(ids, sorted(ids))

        expected_ids = set(
            User.objects.filter(
                role=User.Role.COURIER
            ).values_list("id", flat=True)
        )

        self.assertEqual(
            set(ids),
            expected_ids
        )