from django.contrib import admin

from .models import Shipment, StatusHistory


class StatusHistoryInline(admin.TabularInline):
    model = StatusHistory
    extra = 0
    can_delete = False

    # Historiku mund te shikohet, por jo te ndryshohet
    readonly_fields = (
        "status",
        "note",
        "changed_by",
        "changed_at"
    )

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):

    list_display = (
        "tracking_code",
        "receiver_name",
        "city",
        "status",
        "courier",
        "created_at"
    )

    list_filter = ("status", "city", "courier")

    search_fields = ("tracking_code", "receiver_name")

    inlines = [StatusHistoryInline]

    # Django Admin perdoret vetem per shikimin e dergesave
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False