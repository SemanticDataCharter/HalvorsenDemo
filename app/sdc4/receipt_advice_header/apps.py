"""
Django app configuration for receipt_advice_header.
"""
from django.apps import AppConfig


class Receipt_advice_headerConfig(AppConfig):
    """App configuration for receipt_advice_header."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'receipt_advice_header'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import receipt_advice_header.signals  # noqa: F401
