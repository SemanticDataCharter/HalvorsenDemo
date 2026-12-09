"""
Django app configuration for remittance_advice_line.
"""
from django.apps import AppConfig


class Remittance_advice_lineConfig(AppConfig):
    """App configuration for remittance_advice_line."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'remittance_advice_line'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import remittance_advice_line.signals  # noqa: F401
