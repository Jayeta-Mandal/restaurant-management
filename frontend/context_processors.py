from django.conf import settings


def restaurant(request):
    return {'RESTAURANT_NAME': settings.RESTAURANT_NAME}