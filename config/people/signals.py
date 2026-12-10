from django.db.models.signals import post_save
from django.dispatch import receiver

from config.accounts.models import Role, RoleAssignment

from .models import Membership


@receiver(post_save, sender=RoleAssignment, dispatch_uid="people.ensure_member_record")
def ensure_member_record(sender, instance, raw, using, **kwargs):
    if not raw and instance.role == Role.MEMBER and instance.active:
        Membership.objects.using(using).get_or_create(identity_id=instance.identity_id, scope=instance.scope)

