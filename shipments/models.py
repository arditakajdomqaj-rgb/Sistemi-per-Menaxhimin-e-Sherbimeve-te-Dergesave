"""Modelet e te dhenave per dergesat dhe historikun e statuseve."""

import secrets
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class ShipmentStatus(models.TextChoices):
    CREATED = "CREATED", "Krijuar"
    ASSIGNED = "ASSIGNED", "Caktuar"
    PICKED_UP = "PICKED_UP", "Marre"
    IN_TRANSIT = "IN_TRANSIT", "Ne rruge"
    DELIVERED = "DELIVERED", "Dorezuar"
    FAILED = "FAILED", "Deshtuar"
    CANCELLED = "CANCELLED", "Anuluar"


# Rrjedha e lejuar e statuseve
ALLOWED_TRANSITIONS = {
    ShipmentStatus.CREATED: [
        ShipmentStatus.ASSIGNED,
        ShipmentStatus.CANCELLED
    ],
    ShipmentStatus.ASSIGNED: [
        ShipmentStatus.PICKED_UP,
        ShipmentStatus.CANCELLED
    ],
    ShipmentStatus.PICKED_UP: [
        ShipmentStatus.IN_TRANSIT,
        ShipmentStatus.CANCELLED
    ],
    ShipmentStatus.IN_TRANSIT: [
        ShipmentStatus.DELIVERED,
        ShipmentStatus.FAILED
    ],
    ShipmentStatus.FAILED: [
        ShipmentStatus.ASSIGNED,
        ShipmentStatus.CANCELLED
    ],
    ShipmentStatus.DELIVERED: [],
    ShipmentStatus.CANCELLED: [],
}


def generate_tracking_code():
    """Gjeneron kod unik me 32 karaktere te rastesishme."""

    while True:
        random_code = secrets.token_hex(16).upper()

        code = f"DRG-{timezone.now().year}-{random_code}"

        if not Shipment.objects.filter(tracking_code=code).exists():
            return code


class Shipment(models.Model):
    """Nje dergese qe regjistrohet nga admini."""

    tracking_code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        default=generate_tracking_code,
        editable=False
    )

    sender_name = models.CharField(max_length=100)
    sender_phone = models.CharField(max_length=20)

    receiver_name = models.CharField(max_length=100)
    receiver_phone = models.CharField(max_length=20)

    pickup_address = models.CharField(max_length=255)
    delivery_address = models.CharField(max_length=255)

    city = models.CharField(max_length=60)

    weight_kg = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))]
    )

    price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))]
    )

    status = models.CharField(
        max_length=15,
        choices=ShipmentStatus.choices,
        default=ShipmentStatus.CREATED
    )

    courier = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_shipments",
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_shipments",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["city"])
        ]

        # Kufizimet ne nivel te databazes
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    weight_kg__gte=Decimal("0.01")
                ),
                name="shipment_weight_positive"
            ),

            models.CheckConstraint(
                condition=models.Q(
                    price__gte=Decimal("0")
                ),
                name="shipment_price_non_negative"
            ),

            models.CheckConstraint(
                condition=(
                    ~models.Q(
                        status__in=[
                            ShipmentStatus.ASSIGNED,
                            ShipmentStatus.PICKED_UP,
                            ShipmentStatus.IN_TRANSIT,
                            ShipmentStatus.FAILED,
                        ]
                    )
                    | models.Q(courier__isnull=False)
                ),
                name="shipment_active_requires_courier"
            ),
        ]

    def can_change_to(self, new_status):
        return new_status in ALLOWED_TRANSITIONS.get(self.status, [])

    def __str__(self):
        return f"{self.tracking_code} - {self.get_status_display()}"


class StatusHistory(models.Model):
    """Regjistron ndryshimet e statuseve te dergesave."""

    shipment = models.ForeignKey(
        Shipment,
        on_delete=models.CASCADE,
        related_name="history"
    )

    status = models.CharField(
        max_length=15,
        choices=ShipmentStatus.choices
    )

    note = models.TextField(blank=True)

    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True
    )

    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["changed_at"]

    def __str__(self):
        return f"{self.shipment.tracking_code}: {self.status}"