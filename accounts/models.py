from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


class User(AbstractUser):
    """Perdoruesi i sistemit: admin/menaxher ose korrier."""

    class Role(models.TextChoices):
        ADMIN = "ADMIN", "Admin / Menaxher"
        COURIER = "COURIER", "Korrier"

    email = models.EmailField(unique=True)

    phone = models.CharField(
        max_length=20,
        blank=True
    )

    role = models.CharField(
        max_length=10,
        choices=Role.choices,
        default=Role.COURIER
    )

    def has_active_shipments(self):
        """Kontrollon nese korrieri ka dergesa aktive."""

        from shipments.models import ShipmentStatus

        if not self.pk:
            return False

        return self.assigned_shipments.filter(
            status__in=[
                ShipmentStatus.ASSIGNED,
                ShipmentStatus.PICKED_UP,
                ShipmentStatus.IN_TRANSIT,
                ShipmentStatus.FAILED,
            ]
        ).exists()

    def clean(self):
        super().clean()

        if self.pk and (
            not self.is_active or self.role != self.Role.COURIER
        ):

            if self.has_active_shipments():

                field = "is_active" if not self.is_active else "role"

                raise ValidationError({
                    field:
                        "Korrieri ka dergesa aktive. "
                        "Transferoni ose perfundoni dergesat paraprakisht."
                })

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"