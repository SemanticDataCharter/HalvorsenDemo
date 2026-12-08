"""
Django app configuration for order_response_header.
"""
from django.apps import AppConfig


class Order_response_headerConfig(AppConfig):
    """App configuration for order_response_header."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'order_response_header'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import order_response_header.signals  # noqa: F401
