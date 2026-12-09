"""Testet e autentikimit dhe te menaxhimit te korriereve.

Ekzekutimi:  python manage.py test
Cdo test e ka ID-ne e vet (p.sh. T01), e njejta si ne tabelen e Raportit 4.
"""
from django.core.cache import cache
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import User

PASSWORD = "Test1234!"


def make_user(username, role, **extra):
    user = User(username=username, email=f"{username}@test.local", role=role, **extra)
    user.set_password(PASSWORD)
    user.save()
    return user


class LoginTests(APITestCase):
    def setUp(self):
        cache.clear()  # numeruesi i provave te login-it fillon nga zero
        self.admin = make_user("admin", User.Role.ADMIN, first_name="Ardita", last_name="Admin")

    def test_T01_login_me_kredenciale_te_sakta(self):
        res = self.client.post("/api/auth/login", {"username": "admin", "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertIn("token", res.data)
        self.assertEqual(res.data["user"]["role"], "ADMIN")
        self.assertNotIn("password", res.data["user"])

    def test_T02_login_me_password_te_gabuar(self):
        res = self.client.post("/api/auth/login", {"username": "admin", "password": "gabim"}, format="json")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.data["error"], "INVALID_CREDENTIALS")
        self.assertFalse(Token.objects.exists())  # nuk krijohet token

    def test_T03_login_me_fusha_bosh(self):
        res = self.client.post("/api/auth/login", {"username": "", "password": ""}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["error"], "VALIDATION_ERROR")

    def test_T04_korrieri_i_caktivizuar_nuk_hyn(self):
        make_user("korrier1", User.Role.COURIER, is_active=False)
        res = self.client.post("/api/auth/login", {"username": "korrier1", "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 401)

    def test_T05_pas_logout_token_nuk_vlen_me(self):
        token = self.client.post(
            "/api/auth/login", {"username": "admin", "password": PASSWORD}, format="json"
        ).data["token"]
        self.client.credentials(HTTP_AUTHORIZATION="Token " + token)
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 200)
        res = self.client.get("/api/auth/me")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.data["error"], "NOT_AUTHENTICATED")

    def test_T06_endpoint_i_mbrojtur_pa_token(self):
        res = self.client.get("/api/shipments")
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.data["success"], False)

    def test_T14_shume_prova_login_bllokohen(self):
        for _ in range(10):
            self.client.post("/api/auth/login", {"username": "admin", "password": "gabim"}, format="json")
        res = self.client.post("/api/auth/login", {"username": "admin", "password": PASSWORD}, format="json")
        self.assertEqual(res.status_code, 429)
        self.assertEqual(res.data["error"], "TOO_MANY_ATTEMPTS")

    def test_T07_password_ruhet_i_hashuar(self):
        stored = User.objects.get(username="admin").password
        self.assertNotEqual(stored, PASSWORD)
        self.assertTrue(stored.startswith("pbkdf2_sha256$"))


class CourierManagementTests(APITestCase):
    def setUp(self):
        self.admin = make_user("admin", User.Role.ADMIN)
        self.courier = make_user("korrier1", User.Role.COURIER, first_name="Arben", last_name="Gashi")
        self.client.force_authenticate(self.admin)

    def new_courier(self, **changes):
        data = {"username": "korrier9", "first_name": "Blerta", "last_name": "Krasniqi",
                "email": "blerta@test.local", "phone": "+38344111222", "password": "Sekret123!"}
        data.update(changes)
        return self.client.post("/api/couriers", data, format="json")

    def test_T08_admini_krijon_korrier(self):
        res = self.new_courier()
        self.assertEqual(res.status_code, 201)
        user = User.objects.get(username="korrier9")
        self.assertEqual(user.role, User.Role.COURIER)  # roli nuk vjen nga klienti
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
        res = self.client.patch(f"/api/couriers/{self.courier.id}", {"role": "ADMIN"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.courier.refresh_from_db()
        self.assertEqual(self.courier.role, User.Role.COURIER)

    def test_T12_korrieri_nuk_menaxhon_korrieret(self):
        self.client.force_authenticate(self.courier)
        self.assertEqual(self.client.get("/api/couriers").status_code, 403)
        self.assertEqual(self.new_courier().status_code, 403)

    def test_T13_admini_caktivizon_korrierin(self):
        res = self.client.patch(f"/api/couriers/{self.courier.id}", {"is_active": False}, format="json")
        self.assertEqual(res.status_code, 200)
        self.courier.refresh_from_db()
        self.assertFalse(self.courier.is_active)
