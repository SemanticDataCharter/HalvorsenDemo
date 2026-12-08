"""
Django app configuration for invoice_line.
"""
from django.apps import AppConfig


class Invoice_lineConfig(AppConfig):
    """App configuration for invoice_line."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'invoice_line'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import invoice_line.signals  # noqa: F401
