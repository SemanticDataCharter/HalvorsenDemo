"""
Django app configuration for transport_handling_unit.
"""
from django.apps import AppConfig


class Transport_handling_unitConfig(AppConfig):
    """App configuration for transport_handling_unit."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'transport_handling_unit'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import transport_handling_unit.signals  # noqa: F401
