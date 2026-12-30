from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.admin.utils import unquote
from django.db import transaction

from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):

    fieldsets = UserAdmin.fieldsets + (
        ("Roli", {"fields": ("role", "phone")}),
    )

    list_display = (
        "username",
        "email",
        "role",
        "is_active"
    )

    list_filter = (
        "role",
        "is_active"
    )

    @transaction.atomic
    def changeform_view(
        self,
        request,
        object_id=None,
        form_url="",
        extra_context=None
    ):

        # Bllokon perdoruesin gjate perditesimit ne Django Admin
        if request.method == "POST" and object_id is not None:

            user = self.get_object(
                request,
                unquote(object_id)
            )

            if user is not None:

                User.objects.select_for_update().filter(
                    pk=user.pk
                ).first()

        return super().changeform_view(
            request,
            object_id,
            form_url,
            extra_context
        )