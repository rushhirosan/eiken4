from django.conf import settings


def google_analytics(request):
    """
    Google Analytics 4の測定IDをテンプレートに渡す
    """
    return {
        'GA_MEASUREMENT_ID': getattr(settings, 'GA_MEASUREMENT_ID', 'G-XXXXXXXXXX'),
    }


def site_brand(request):
    """公開ブランド名・ベースURL・商標注記。"""
    return {
        'SITE_BRAND_NAME': getattr(settings, 'SITE_BRAND_NAME', 'えいごごはん'),
        'SITE_BRAND_FULL_NAME': getattr(settings, 'SITE_BRAND_FULL_NAME', 'EigoGohan'),
        'PUBLIC_BASE_URL': getattr(settings, 'PUBLIC_BASE_URL', 'https://eigogohan.com'),
    }


def feedback_unread(request):
    """ログイン中ユーザーの未読フィードバック返信数。"""
    user = getattr(request, 'user', None)
    if not user or not user.is_authenticated:
        return {'feedback_unread_count': 0}

    from exams.models import Feedback

    unread_count = 0
    replies = Feedback.objects.filter(user=user).exclude(admin_reply='').exclude(replied_at=None)
    for item in replies.only('admin_reply', 'replied_at', 'reply_read_at'):
        if item.has_unread_reply:
            unread_count += 1
    return {'feedback_unread_count': unread_count}

