"""Testet e dergesave, statuseve, sigurise dhe konkurrences."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier

from django.core.cache import cache
from django.db import IntegrityError, connections, transaction
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.urls import reverse

from rest_framework.test import APITestCase

from accounts.models import User
from config.exceptions import ApiError

from . import services
from .models import ALLOWED_TRANSITIONS, Shipment, ShipmentStatus, StatusHistory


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


def shipment_data(**changes):
    data = {
        "sender_name": "Dafina Shala",
        "sender_phone": "+38344123456",
        "receiver_name": "Ilir Morina",
        "receiver_phone": "+38349654321",
        "pickup_address": "Rr. Agim Ramadani 12, Prishtina",
        "delivery_address": "Rr. Mbreteresha Teute 5",
        "city": "Peja",
        "weight_kg": "2.50",
        "price": "3.00",
    }

    data.update(changes)
    return data


class BaseShipmentTest(APITestCase):

    def setUp(self):
        self.admin = make_user("admin", User.Role.ADMIN)

        self.courier = make_user(
            "korrier1",
            User.Role.COURIER,
            first_name="Arben",
            last_name="Gashi"
        )

        self.other = make_user(
            "korrier2",
            User.Role.COURIER,
            first_name="Liridon",
            last_name="Hoxha"
        )

        self.client.force_authenticate(self.admin)

        res = self.client.post(
            "/api/shipments",
            shipment_data(),
            format="json"
        )

        self.shipment = Shipment.objects.get(pk=res.data["id"])

    def as_user(self, user):
        self.client.force_authenticate(user)

    def assign(self, shipment=None, courier=None):
        shipment = shipment or self.shipment

        self.as_user(self.admin)

        return self.client.patch(
            f"/api/shipments/{shipment.id}/assign",
            {"courier_id": (courier or self.courier).id},
            format="json"
        )

    def set_status(self, status, note="", shipment=None, user=None):
        self.as_user(user or self.courier)

        return self.client.patch(
            f"/api/shipments/{(shipment or self.shipment).id}/status",
            {"status": status, "note": note},
            format="json"
        )


class CreateShipmentTests(BaseShipmentTest):

    def test_T15_krijimi_i_dergeses(self):
        res = self.client.post(
            "/api/shipments",
            shipment_data(),
            format="json"
        )

        self.assertEqual(res.status_code, 201)

        self.assertRegex(
            res.data["tracking_code"],
            r"^DRG-\d{4}-[0-9A-F]{32}$"
        )

        self.assertEqual(res.data["status"], "CREATED")

        history = StatusHistory.objects.filter(
            shipment_id=res.data["id"]
        )

        self.assertEqual(
            [h.status for h in history],
            ["CREATED"]
        )

        self.assertEqual(history[0].changed_by, self.admin)

    def test_T16_fushat_e_detyrueshme_mungojne(self):
        res = self.client.post(
            "/api/shipments",
            {},
            format="json"
        )

        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["error"], "VALIDATION_ERROR")

        for field in (
            "sender_name",
            "receiver_phone",
            "city",
            "weight_kg",
            "price"
        ):
            self.assertIn(field, res.data["details"])

    def test_T17_telefon_i_pavlefshem(self):
        res = self.client.post(
            "/api/shipments",
            shipment_data(receiver_phone="abc123"),
            format="json"
        )

        self.assertEqual(res.status_code, 400)
        self.assertIn("receiver_phone", res.data["details"])

    def test_T18_pesha_zero_dhe_cmimi_negativ(self):
        res = self.client.post(
            "/api/shipments",
            shipment_data(weight_kg="0", price="-1"),
            format="json"
        )

        self.assertEqual(res.status_code, 400)
        self.assertIn("weight_kg", res.data["details"])
        self.assertIn("price", res.data["details"])

    def test_T19_klienti_nuk_mund_te_vendose_statusin_ose_kodin(self):
        res = self.client.post(
            "/api/shipments",
            shipment_data(
                status="DELIVERED",
                tracking_code="DRG-2026-AAAAAA"
            ),
            format="json"
        )

        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["status"], "CREATED")

        self.assertNotEqual(
            res.data["tracking_code"],
            "DRG-2026-AAAAAA"
        )

    def test_T20_korrieri_nuk_krijon_dergesa(self):
        self.as_user(self.courier)

        res = self.client.post(
            "/api/shipments",
            shipment_data(),
            format="json"
        )

        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.data["error"], "PERMISSION_DENIED")

    def test_T21_kodet_e_gjurmimit_jane_unike(self):
        codes = {
            Shipment.objects.create(
                created_by=self.admin,
                weight_kg=1,
                price=1
            ).tracking_code

            for _ in range(50)
        }

        self.assertEqual(len(codes), 50)


class PermissionTests(BaseShipmentTest):

    def test_T22_korrieri_sheh_vetem_dergesat_e_veta(self):
        self.assign()

        other_shipment = Shipment.objects.create(
            created_by=self.admin,
            weight_kg=1,
            price=1,
            courier=self.other,
            status=ShipmentStatus.ASSIGNED
        )

        self.as_user(self.courier)

        ids = [
            s["id"]
            for s in self.client.get("/api/shipments").data["results"]
        ]

        self.assertIn(self.shipment.id, ids)
        self.assertNotIn(other_shipment.id, ids)

    def test_T23_korrieri_nuk_hap_dergesen_e_tjetrit(self):
        self.assign(courier=self.other)
        self.as_user(self.courier)

        res = self.client.get(
            f"/api/shipments/{self.shipment.id}"
        )

        self.assertEqual(res.status_code, 403)

    def test_T24_korrieri_nuk_ndryshon_statusin_e_dergeses_se_tjetrit(self):
        self.assign(courier=self.other)

        res = self.set_status(
            "PICKED_UP",
            user=self.courier
        )

        self.assertEqual(res.status_code, 403)

        self.shipment.refresh_from_db()

        self.assertEqual(
            self.shipment.status,
            ShipmentStatus.ASSIGNED
        )

    def test_T25_korrieri_nuk_ndryshon_ose_anulon_dergesen(self):
        self.assign()
        self.as_user(self.courier)

        self.assertEqual(
            self.client.patch(
                f"/api/shipments/{self.shipment.id}",
                {"price": "0"},
                format="json"
            ).status_code,
            403
        )

        self.assertEqual(
            self.client.delete(
                f"/api/shipments/{self.shipment.id}"
            ).status_code,
            403
        )

    def test_T26_statistikat_vetem_per_adminin(self):
        self.assertEqual(
            self.client.get("/api/stats").status_code,
            200
        )

        self.as_user(self.courier)

        self.assertEqual(
            self.client.get("/api/stats").status_code,
            403
        )


class StatusFlowTests(BaseShipmentTest):

    def test_T27_rrjedha_e_plote_deri_te_dorezimi(self):
        self.assertEqual(self.assign().status_code, 200)

        for status in (
            "PICKED_UP",
            "IN_TRANSIT",
            "DELIVERED"
        ):
            res = self.set_status(status)
            self.assertEqual(res.status_code, 200, status)

        self.shipment.refresh_from_db()

        self.assertEqual(
            self.shipment.status,
            ShipmentStatus.DELIVERED
        )

        statuses = list(
            self.shipment.history.values_list(
                "status", flat=True
            )
        )

        self.assertEqual(
            statuses,
            [
                "CREATED",
                "ASSIGNED",
                "PICKED_UP",
                "IN_TRANSIT",
                "DELIVERED"
            ]
        )

    def test_T28_kalimi_i_nje_hapi_refuzohet(self):
        self.assign()

        res = self.set_status("DELIVERED")

        self.assertEqual(res.status_code, 400)

        self.assertEqual(
            res.data["error"],
            "INVALID_STATUS_TRANSITION"
        )

        self.assertEqual(self.shipment.history.count(), 2)

    def test_T29_failed_pa_arsye_refuzohet(self):
        self.assign()
        self.set_status("PICKED_UP")
        self.set_status("IN_TRANSIT")

        res = self.set_status("FAILED")

        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["error"], "NOTE_REQUIRED")

        res = self.set_status(
            "FAILED",
            note="Marresi nuk u pergjigj"
        )

        self.assertEqual(res.status_code, 200)

    def test_T30_korrieri_nuk_anulon_permes_statusit(self):
        self.assign()

        res = self.set_status("CANCELLED")

        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["error"], "INVALID_STATUS")

    def test_T31_status_qe_nuk_ekziston(self):
        self.assign()

        res = self.set_status("LOST")

        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["error"], "INVALID_STATUS")

    def test_T32_dergesa_e_dorezuar_nuk_ndryshon_me(self):
        self.assign()

        for status in (
            "PICKED_UP",
            "IN_TRANSIT",
            "DELIVERED"
        ):
            self.set_status(status)

        self.assertEqual(
            self.set_status("IN_TRANSIT").status_code,
            400
        )

        self.as_user(self.admin)

        res = self.client.delete(
            f"/api/shipments/{self.shipment.id}"
        )

        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.data["error"], "CANNOT_CANCEL")

    def test_T33_tabela_e_rregullave_te_statuseve(self):
        for current in ShipmentStatus.values:
            for new in ShipmentStatus.values:
                s = Shipment(status=current)

                self.assertEqual(
                    s.can_change_to(new),
                    new in ALLOWED_TRANSITIONS[current],
                    f"{current}->{new}"
                )

        self.assertEqual(
            ALLOWED_TRANSITIONS[ShipmentStatus.DELIVERED],
            []
        )

        self.assertEqual(
            ALLOWED_TRANSITIONS[ShipmentStatus.CANCELLED],
            []
        )

    def test_T34_next_statuses_perputhet_me_rregullat(self):
        res = self.client.get(
            f"/api/shipments/{self.shipment.id}"
        )

        self.assertEqual(
            res.data["next_statuses"],
            ["ASSIGNED", "CANCELLED"]
        )


class AssignAndEditTests(BaseShipmentTest):

    def test_T35_caktimi_te_korrieri_i_caktivizuar(self):
        self.courier.is_active = False
        self.courier.save()

        res = self.assign()

        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["error"], "INVALID_COURIER")

    def test_T36_caktimi_te_nje_admini(self):
        res = self.assign(courier=self.admin)

        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.data["error"], "INVALID_COURIER")

    def test_T37_ndryshimi_lejohet_para_marrjes(self):
        res = self.client.patch(
            f"/api/shipments/{self.shipment.id}",
            {"price": "4.50"},
            format="json"
        )

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["price"], "4.50")

    def test_T38_ndryshimi_bllokohet_pas_marrjes(self):
        self.assign()
        self.set_status("PICKED_UP")
        self.as_user(self.admin)

        res = self.client.patch(
            f"/api/shipments/{self.shipment.id}",
            {"price": "9.00"},
            format="json"
        )

        self.assertEqual(res.status_code, 409)
        self.assertEqual(res.data["error"], "SHIPMENT_LOCKED")

    def test_T39_anulimi_ruan_dergesen_dhe_historikun(self):
        res = self.client.delete(
            f"/api/shipments/{self.shipment.id}",
            {"note": "Klienti anuloi"},
            format="json"
        )

        self.assertEqual(res.status_code, 200)

        self.shipment.refresh_from_db()

        self.assertEqual(
            self.shipment.status,
            ShipmentStatus.CANCELLED
        )

        self.assertEqual(
            self.shipment.history.last().note,
            "Klienti anuloi"
        )


class FilterTests(BaseShipmentTest):

    def test_T40_filtri_sipas_statusit_dhe_qytetit(self):
        Shipment.objects.create(
            created_by=self.admin,
            weight_kg=1,
            price=1,
            city="Prizren"
        )

        res = self.client.get(
            "/api/shipments",
            {"city": "peja", "status": "created"}
        )

        self.assertEqual(res.data["count"], 1)

        self.assertEqual(
            res.data["results"][0]["id"],
            self.shipment.id
        )

    def test_T41_filtra_me_vlera_te_gabuara(self):
        for params in (
            {"date_from": "12-2026"},
            {"courier": "abc"},
            {"status": "XYZ"}
        ):
            res = self.client.get(
                "/api/shipments",
                params
            )

            self.assertEqual(res.status_code, 400, params)
            self.assertEqual(res.data["error"], "INVALID_FILTER")

    def test_T42_kerkimi_sipas_kodit(self):
        res = self.client.get(
            "/api/shipments",
            {"search": self.shipment.tracking_code.lower()}
        )

        self.assertEqual(res.data["count"], 1)


class TrackingTests(BaseShipmentTest):

    def setUp(self):
        super().setUp()
        cache.clear()

    def track(self, code):
        self.client.force_authenticate(None)

        return self.client.get(f"/api/track/{code}")

    def test_T43_gjurmimi_publik_pa_login(self):
        res = self.track(self.shipment.tracking_code)

        self.assertEqual(res.status_code, 200)

        self.assertEqual(
            set(res.data),
            {
                "tracking_code",
                "status",
                "city",
                "created_at",
                "history"
            }
        )

    def test_T44_kodi_me_shkronja_te_vogla(self):
        res = self.track(
            self.shipment.tracking_code.lower()
        )

        self.assertEqual(res.status_code, 200)

    def test_T45_kod_i_panjohur(self):
        res = self.track("DRG-2026-000000")

        self.assertEqual(res.status_code, 404)

        self.assertEqual(
            res.data["error"],
            "SHIPMENT_NOT_FOUND"
        )

    def test_T46_gjurmimi_nuk_ekspozon_te_dhena_personale(self):
        self.assign()

        res = self.track(self.shipment.tracking_code)
        body = str(res.data)

        for private in (
            "Dafina",
            "Ilir",
            "+38344123456",
            "+38349654321",
            "Agim Ramadani",
            "Mbreteresha",
            "Arben",
            "Gashi",
            "admin"
        ):
            self.assertNotIn(private, body)

        for item in res.data["history"]:
            self.assertEqual(
                set(item),
                {"status", "note", "changed_at"}
            )

    # KERKESA 3 - Privatesia e shenimeve

    def test_shenimet_private_nuk_shfaqen_publikisht(self):
        self.assign()
        self.set_status("PICKED_UP")
        self.set_status("IN_TRANSIT")

        private_note = "Telefon privat +38344111222"

        res = self.set_status(
            "FAILED",
            note=private_note
        )

        self.assertEqual(res.status_code, 200)

        self.assertEqual(
            self.shipment.history.last().note,
            private_note
        )

        public_res = self.track(
            self.shipment.tracking_code
        )

        self.assertEqual(public_res.status_code, 200)
        self.assertNotIn(private_note, str(public_res.data))
        self.assertNotIn("+38344111222", str(public_res.data))

        self.assertEqual(
            public_res.data["history"][-1]["note"],
            "Delivery attempt unsuccessful"
        )

        self.as_user(self.admin)

        internal_res = self.client.get(
            f"/api/shipments/{self.shipment.id}"
        )

        self.assertIn(private_note, str(internal_res.data))

    def test_kodet_e_vjetra_vazhdojne_te_funksionojne(self):
        old_code = "DRG-2026-ABC123"

        Shipment.objects.filter(
            pk=self.shipment.id
        ).update(
            tracking_code=old_code
        )

        res = self.track(old_code)

        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["tracking_code"], old_code)

    def test_kufizimi_i_kerkesave_te_gjurmimit(self):
        for i in range(20):
            res = self.track(f"DRG-2026-{i:06X}")
            self.assertEqual(res.status_code, 404)

        res = self.track(self.shipment.tracking_code)

        self.assertEqual(res.status_code, 429)

        self.assertEqual(
            res.data["error"],
            "TOO_MANY_ATTEMPTS"
        )

        self.assertIn("Retry-After", res)

        res = self.client.get(
            f"/api/track/{self.shipment.tracking_code}",
            REMOTE_ADDR="198.51.100.20"
        )

        self.assertEqual(res.status_code, 200)


# KERKESA 4 - Kontrolli i statusit te vjeter

class StaleStatusTests(BaseShipmentTest):

    def test_statusi_i_vjeter_nuk_perdoret(self):
        self.assign()

        first = Shipment.objects.get(
            pk=self.shipment.pk
        )

        second = Shipment.objects.get(
            pk=self.shipment.pk
        )

        services.change_status(
            first,
            ShipmentStatus.PICKED_UP,
            self.courier
        )

        with self.assertRaises(ApiError) as error:
            services.change_status(
                second,
                ShipmentStatus.PICKED_UP,
                self.courier
            )

        self.assertEqual(
            error.exception.error,
            "INVALID_STATUS_TRANSITION"
        )

        self.assertEqual(
            self.shipment.history.filter(
                status=ShipmentStatus.PICKED_UP
            ).count(),
            1
        )


# KERKESA 4 - Ndryshimet e njekohesishme

class ConcurrentStatusTests(TransactionTestCase):

    @skipUnlessDBFeature("has_select_for_update")
    def test_ndryshimi_i_njekohesishem_i_statusit(self):
        admin = make_user(
            "admin",
            User.Role.ADMIN
        )

        courier = make_user(
            "korrier1",
            User.Role.COURIER
        )

        shipment = services.create_shipment(
            shipment_data(),
            admin
        )

        services.assign_courier(
            shipment,
            courier.id,
            admin
        )

        barrier = Barrier(2, timeout=10)

        def change_status(user_id):
            try:
                user = User.objects.get(pk=user_id)

                current = Shipment.objects.get(
                    pk=shipment.pk
                )

                barrier.wait()

                services.change_status(
                    current,
                    ShipmentStatus.PICKED_UP,
                    user
                )

                return "SUCCESS"

            except ApiError as error:
                return error.error

            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(
                change_status,
                admin.id
            )

            second = executor.submit(
                change_status,
                courier.id
            )

            results = [
                first.result(timeout=30),
                second.result(timeout=30)
            ]

        self.assertCountEqual(
            results,
            ["SUCCESS", "INVALID_STATUS_TRANSITION"]
        )

        shipment.refresh_from_db()

        self.assertEqual(
            shipment.status,
            ShipmentStatus.PICKED_UP
        )

        self.assertEqual(
            shipment.history.filter(
                status=ShipmentStatus.PICKED_UP
            ).count(),
            1
        )


# KERKESA 5 - Ricaktimi i korrierit

class ReassignmentTests(BaseShipmentTest):

    def test_ricaktimi_i_korrierit_lejohet(self):
        self.assign(courier=self.courier)

        res = self.assign(courier=self.other)

        self.assertEqual(res.status_code, 200)

        self.shipment.refresh_from_db()

        self.assertEqual(
            self.shipment.courier,
            self.other
        )

        self.assertEqual(
            self.shipment.status,
            ShipmentStatus.ASSIGNED
        )

        history = self.shipment.history.last()

        self.assertEqual(
            history.note,
            "Reassigned from Arben Gashi to Liridon Hoxha"
        )

        self.assertEqual(history.changed_by, self.admin)

    def test_ricaktimi_pas_marrjes_refuzohet(self):
        self.assign()
        self.set_status("PICKED_UP")

        res = self.assign(courier=self.other)

        self.assertEqual(res.status_code, 400)

        self.assertEqual(
            res.data["error"],
            "INVALID_STATUS_TRANSITION"
        )

        self.shipment.refresh_from_db()

        self.assertEqual(
            self.shipment.courier,
            self.courier
        )

    def test_korrieri_i_vjeter_humb_qasjen(self):
        self.assign(courier=self.courier)
        self.assign(courier=self.other)

        res = self.set_status(
            "PICKED_UP",
            user=self.courier
        )

        self.assertEqual(res.status_code, 403)

        # Korrieri i ri mund ta ndryshoje statusin
        res = self.set_status(
            "PICKED_UP",
            user=self.other
        )

        self.assertEqual(res.status_code, 200)

    def test_i_njejti_korrier_nuk_krijon_historik_te_dyfishte(self):
        self.assign(courier=self.courier)

        count = self.shipment.history.count()

        res = self.assign(courier=self.courier)

        self.assertEqual(res.status_code, 200)

        self.assertEqual(
            self.shipment.history.count(),
            count
        )

    def test_korrieri_nuk_mund_te_beje_ricaktim(self):
        self.assign()
        self.as_user(self.courier)

        res = self.client.patch(
            f"/api/shipments/{self.shipment.id}/assign",
            {"courier_id": self.other.id},
            format="json"
        )

        self.assertEqual(res.status_code, 403)


# KERKESA 8 - Kufizimet e databazes dhe Django Admin

class ShipmentConstraintTests(TestCase):

    def setUp(self):
        self.admin = make_user(
            "constraint_admin",
            User.Role.ADMIN,
            is_staff=True,
            is_superuser=True
        )

        self.courier = make_user(
            "constraint_courier",
            User.Role.COURIER
        )

        self.shipment = Shipment.objects.create(
            **shipment_data(),
            created_by=self.admin
        )

    # Pesha zero dhe negative nuk lejohen
    def test_invalid_weight_rejected(self):
        for weight in [Decimal("0"), Decimal("-1")]:
            with self.subTest(weight=weight):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        Shipment.objects.filter(
                            pk=self.shipment.pk
                        ).update(weight_kg=weight)

    # Cmimi negativ nuk lejohet
    def test_negative_price_rejected(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Shipment.objects.filter(
                    pk=self.shipment.pk
                ).update(price=Decimal("-5.00"))

    # Statuset aktive kerkojne korrier
    def test_active_status_requires_courier(self):
        statuses = [
            ShipmentStatus.ASSIGNED,
            ShipmentStatus.PICKED_UP,
            ShipmentStatus.IN_TRANSIT,
            ShipmentStatus.FAILED
        ]

        for shipment_status in statuses:
            with self.subTest(status=shipment_status):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        Shipment.objects.filter(
                            pk=self.shipment.pk
                        ).update(
                            status=shipment_status,
                            courier=None
                        )

    # Dergesa aktive me korrier lejohet
    def test_active_shipment_with_courier_allowed(self):
        Shipment.objects.filter(
            pk=self.shipment.pk
        ).update(
            status=ShipmentStatus.ASSIGNED,
            courier=self.courier
        )

        self.shipment.refresh_from_db()

        self.assertEqual(
            self.shipment.status,
            ShipmentStatus.ASSIGNED
        )

        self.assertEqual(
            self.shipment.courier,
            self.courier
        )

    # Dergesa e krijuar dhe statuset perfundimtare
    # lejohen pa korrier ne nivel te databazes
    def test_created_shipment_without_courier_allowed(self):
        self.assertEqual(
            self.shipment.status,
            ShipmentStatus.CREATED
        )

        self.assertIsNone(self.shipment.courier)

        for shipment_status in (
            ShipmentStatus.DELIVERED,
            ShipmentStatus.CANCELLED
        ):
            with self.subTest(status=shipment_status):
                Shipment.objects.filter(
                    pk=self.shipment.pk
                ).update(
                    status=shipment_status,
                    courier=None,
                    price=Decimal("0.00"),
                    weight_kg=Decimal("0.01")
                )

                self.shipment.refresh_from_db()

                self.assertEqual(
                    self.shipment.status,
                    shipment_status
                )

                self.assertIsNone(self.shipment.courier)

    # Historiku mund te shikohet ne Django Admin
    def test_admin_can_view_shipment_history(self):
        StatusHistory.objects.create(
            shipment=self.shipment,
            status=ShipmentStatus.CREATED,
            note="Shipment registered",
            changed_by=self.admin
        )

        self.client.force_login(self.admin)

        url = reverse(
            "admin:shipments_shipment_change",
            args=[self.shipment.pk]
        )

        response = self.client.get(url)

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            "Shipment registered"
        )

        self.assertNotContains(
            response,
            'name="_save"'
        )

    # Django Admin nuk lejon ndryshime manuale
    def test_admin_cannot_modify_shipment(self):
        history = StatusHistory.objects.create(
            shipment=self.shipment,
            status=ShipmentStatus.CREATED,
            note="Shipment registered",
            changed_by=self.admin
        )

        self.client.force_login(self.admin)

        change_url = reverse(
            "admin:shipments_shipment_change",
            args=[self.shipment.pk]
        )

        delete_url = reverse(
            "admin:shipments_shipment_delete",
            args=[self.shipment.pk]
        )

        add_url = reverse(
            "admin:shipments_shipment_add"
        )

        response = self.client.post(
            change_url,
            {
                "status": ShipmentStatus.DELIVERED,
                "history-TOTAL_FORMS": "1",
                "history-INITIAL_FORMS": "1",
                "history-0-id": str(history.pk),
                "history-0-status": ShipmentStatus.DELIVERED,
                "history-0-note": "Modified note",
                "history-0-DELETE": "on"
            }
        )

        self.assertEqual(response.status_code, 403)

        self.assertEqual(
            self.client.post(delete_url).status_code,
            403
        )

        self.assertEqual(
            self.client.get(add_url).status_code,
            403
        )

        self.shipment.refresh_from_db()
        history.refresh_from_db()

        self.assertEqual(
            self.shipment.status,
            ShipmentStatus.CREATED
        )

        self.assertEqual(
            history.status,
            ShipmentStatus.CREATED
        )

        self.assertEqual(
            history.note,
            "Shipment registered"
        )

        self.assertEqual(
            self.shipment.history.count(),
            1
        )

        # KERKESA 9 - VALIDIMI I TELEFONAVE TE DERGESAVE

class ShipmentPhoneValidationTests(BaseShipmentTest):

    def test_telefonat_me_me_pak_se_8_shifra_refuzohen(self):

        for field in ("sender_phone", "receiver_phone"):

            with self.subTest(field=field):

                res = self.client.post(
                    "/api/shipments",
                    shipment_data(**{
                        field: "1 2 3 4 5 6 7"
                    }),
                    format="json"
                )

                self.assertEqual(res.status_code, 400)

                self.assertIn(
                    field,
                    res.data["details"]
                )

    def test_telefonat_me_hapesira_pranohen(self):

        res = self.client.post(
            "/api/shipments",
            shipment_data(
                sender_phone="+123 456 789 012 345",
                receiver_phone="+383 49 123 456"
            ),
            format="json"
        )

        self.assertEqual(res.status_code, 201)

    def test_telefoni_i_pavlefshem_gjate_ndryshimit_refuzohet(self):

        res = self.client.patch(
            f"/api/shipments/{self.shipment.id}",
            {"receiver_phone": "1234567890123456"},
            format="json"
        )

        self.assertEqual(res.status_code, 400)

        self.assertIn(
            "receiver_phone",
            res.data["details"]
        )