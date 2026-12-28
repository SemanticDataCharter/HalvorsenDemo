"""Expose the demo version and the stack's party to every template."""
from django.conf import settings

STACKS = {
    'halvorsen': {'party': 'Halvorsen Foods', 'seal': 'HF', 'role': "The supplier's records"},
    'retailer': {'party': 'Kestrel Mercantile', 'seal': 'KM', 'role': "The retailer's records"},
}
OTHER = {'party': 'HalvorsenDemo', 'seal': 'HD', 'role': 'Governed Data Records'}


def app_version(request):
    return {'app_version': settings.APP_VERSION}


def stack(request):
    """The party whose records this stack holds; a stack under another name is not given one."""
    return {'stack': STACKS.get(settings.STACK_NAME, OTHER)}
