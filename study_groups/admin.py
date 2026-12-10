from django.contrib import admin
from .models import StudyGroup, Category, GroupApply, GroupMember

@admin.register(StudyGroup)
class StudyGroupAdmin(admin.ModelAdmin):
    list_display = ['title','creator','max_num','status','created_at']

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name']

@admin.register(GroupApply)
class GroupApplyAdmin(admin.ModelAdmin):
    list_display = ['group','applicant','status','created_at']

@admin.register(GroupMember)
class GroupMemberAdmin(admin.ModelAdmin):
    list_display = ['group','user','role','joined_at']

