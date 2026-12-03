from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import UserProfile


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    """所有新账号自动获得一个学生身份扩展。"""
    if created:
        UserProfile.objects.create(user=instance)
