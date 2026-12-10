from datetime import timedelta
from secrets import randbelow

from django.db.models import F
from django.utils import timezone
from django.utils.crypto import salted_hmac

from .models import LoginWindow

WINDOW = timedelta(minutes=15)
IP_LIMIT = 30
EMAIL_PER_IP_LIMIT = 8


def _take_attempt(key, limit, now):
    key_hash = salted_hmac("diginorth.login", key, algorithm="sha256").hexdigest()
    window, _ = LoginWindow.objects.get_or_create(
        key=key_hash, defaults={"ends_at": now + WINDOW},
    )
    if window.ends_at <= now:
        LoginWindow.objects.filter(key=key_hash, ends_at__lte=now).update(
            ends_at=now + WINDOW, attempts=0,
        )
    return bool(
        LoginWindow.objects.filter(key=key_hash, attempts__lt=limit)
        .update(attempts=F("attempts") + 1)
    )


def allow_login_attempt(request, email=None):
    now = timezone.now()
    ip = request.META.get("REMOTE_ADDR", "unknown")
    if randbelow(128) == 0:
        LoginWindow.objects.filter(ends_at__lt=now - timedelta(days=1)).delete()
    return _take_attempt(f"ip:{ip}", IP_LIMIT, now) and (
        email is None or _take_attempt(f"email:{email.lower()}:{ip}", EMAIL_PER_IP_LIMIT, now)
    )
