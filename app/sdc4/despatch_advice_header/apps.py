"""
Django app configuration for despatch_advice_header.
"""
from django.apps import AppConfig


class Despatch_advice_headerConfig(AppConfig):
    """App configuration for despatch_advice_header."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'despatch_advice_header'

    def ready(self):
        """
        Import signals when app is ready.

        This ensures that signal handlers are registered when Django starts.
        """
        import despatch_advice_header.signals  # noqa: F401
