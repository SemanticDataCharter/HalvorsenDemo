"""
Django app configuration for order_line.
"""
from django.apps import AppConfig


class Order_lineConfig(AppConfig):
    """App configuration for order_line."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'order_line'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import order_line.signals  # noqa: F401
