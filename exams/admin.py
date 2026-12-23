from django.contrib import admin
from django.utils import timezone
from .models import (
    Question,
    Choice,
    UserAnswer,
    ReadingUserAnswer,
    Feedback,
    WritingUserAnswer,
    SpeakingUserAnswer,
    UserStreak,
    UserBadge,
)

class ChoiceInline(admin.TabularInline):
    model = Choice
    extra = 4

@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ('question_text', 'level', 'question_type', 'provenance', 'created_at')
    list_filter = ('level', 'question_type', 'provenance', 'created_at')
    search_fields = ('question_text',)
    inlines = [ChoiceInline]

@admin.register(Choice)
class ChoiceAdmin(admin.ModelAdmin):
    list_display = ('question', 'choice_text', 'is_correct')
    list_filter = ('is_correct',)
    search_fields = ('choice_text',)

@admin.register(UserAnswer)
class UserAnswerAdmin(admin.ModelAdmin):
    list_display = ('user', 'question', 'selected_choice', 'is_correct', 'answered_at')
    list_filter = ('user', 'answered_at', 'is_correct')
    search_fields = ('user__username', 'question__question_text')

@admin.register(ReadingUserAnswer)
class ReadingUserAnswerAdmin(admin.ModelAdmin):
    list_display = ('user', 'reading_question', 'selected_reading_choice', 'is_correct', 'answered_at')
    list_filter = ('user', 'answered_at', 'is_correct')
    search_fields = ('user__username', 'reading_question__question_text')


@admin.register(WritingUserAnswer)
class WritingUserAnswerAdmin(admin.ModelAdmin):
    list_display = ('user', 'question', 'answered_at')
    list_filter = ('user', 'answered_at')
    search_fields = ('user__username', 'response_text', 'question__question_text')


@admin.register(SpeakingUserAnswer)
class SpeakingUserAnswerAdmin(admin.ModelAdmin):
    list_display = ('user', 'question', 'answered_at')
    list_filter = ('user', 'answered_at')
    search_fields = ('user__username', 'question__question_text')


@admin.register(UserStreak)
class UserStreakAdmin(admin.ModelAdmin):
    list_display = ('user', 'current_streak', 'longest_streak', 'last_active_date')
    search_fields = ('user__username',)


@admin.register(UserBadge)
class UserBadgeAdmin(admin.ModelAdmin):
    list_display = ('user', 'badge_id', 'earned_at')
    list_filter = ('badge_id',)
    search_fields = ('user__username',)


@admin.register(Feedback)
class FeedbackAdmin(admin.ModelAdmin):
    list_display = ('feedback_type', 'title', 'user', 'email', 'created_at', 'is_resolved', 'replied_at')
    list_filter = ('feedback_type', 'is_resolved', 'created_at')
    search_fields = ('title', 'content', 'admin_reply', 'user__username', 'email')
    readonly_fields = ('created_at', 'replied_at', 'reply_read_at')
    list_editable = ('is_resolved',)
    
    fieldsets = (
        ('基本情報', {
            'fields': ('feedback_type', 'title', 'user', 'email')
        }),
        ('内容', {
            'fields': ('content',)
        }),
        ('管理', {
            'fields': ('is_resolved', 'admin_reply', 'replied_at', 'reply_read_at', 'created_at')
        }),
    )

    def save_model(self, request, obj, form, change):
        reply = (obj.admin_reply or '').strip()
        obj.admin_reply = reply
        if reply:
            if (not change) or ('admin_reply' in form.changed_data) or not obj.replied_at:
                obj.replied_at = timezone.now()
                obj.reply_read_at = None
        else:
            obj.replied_at = None
            obj.reply_read_at = None
        super().save_model(request, obj, form, change)
