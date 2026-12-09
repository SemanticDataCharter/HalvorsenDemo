"""
Django app configuration for invoice_header.
"""
from django.apps import AppConfig


class Invoice_headerConfig(AppConfig):
    """App configuration for invoice_header."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'invoice_header'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import invoice_header.signals  # noqa: F401
