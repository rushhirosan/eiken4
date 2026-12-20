import json
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe

from eiken_project.guide_topics import (
    get_guide_topic,
    guide_topics_for_level,
    is_cross_level_guide,
    iter_cross_level_guide_topics,
    iter_guide_topics,
)
from eiken_project.next_learning import (
    decorated_next_learning_by_level,
    resources_page_sections,
)
from eiken_project.site_updates import iter_site_updates
from eiken_project.try_samples import (
    get_try_samples,
    is_try_level,
    level_label,
    try_level_availability,
)

CANONICAL_ORIGIN = 'https://eigogohan.com'
_CANONICAL_REDIRECT_HOSTS = frozenset({
    'eigogohan.com',
    'www.eigogohan.com',
    'eiken-practice.com',
    'www.eiken-practice.com',
    'eiken-app.fly.dev',
})


def landing(request):
    """公開ランディングページ（ログイン済みユーザーは試験一覧へ）"""
    if request.user.is_authenticated:
        return redirect('exams:exam_list')
    return render(request, 'landing.html')


def robots_txt(request):
    """ルートで robots.txt を配信"""
    path = Path(settings.BASE_DIR) / 'static' / 'robots.txt'
    return HttpResponse(path.read_text(encoding='utf-8'), content_type='text/plain')


def favicon_ico(request):
    """ブラウザが自動で取りに来る /favicon.ico を配信"""
    path = Path(settings.BASE_DIR) / 'static' / 'favicon.ico'
    if not path.exists():
        raise Http404()
    response = FileResponse(path.open('rb'), content_type='image/x-icon')
    response['Cache-Control'] = 'public, max-age=604800'
    return response


def llms_txt(request):
    """AI向けサイト概要（llms.txt）を配信"""
    path = Path(settings.BASE_DIR) / 'static' / 'llms.txt'
    return HttpResponse(path.read_text(encoding='utf-8'), content_type='text/plain; charset=utf-8')


def about(request):
    """公開のサービス概要・FAQページ"""
    return render(request, 'about.html')


def updates(request):
    """公開の最近の更新メモ（問題追加などの短い記録）"""
    return render(
        request,
        'updates.html',
        {
            'updates': iter_site_updates(),
        },
    )


def guides(request):
    """公開の級別学習ガイド（5級・4級・3級・準2級）"""
    show_next_learning = getattr(settings, 'SHOW_NEXT_LEARNING', False)
    context = {
        'show_next_learning': show_next_learning,
        'guide_topics_by_level': {
            '5': guide_topics_for_level('5'),
            '4': guide_topics_for_level('4'),
            '3': guide_topics_for_level('3'),
            'pre2': guide_topics_for_level('pre2'),
        },
        'cross_level_guides': iter_cross_level_guide_topics(),
    }
    if show_next_learning:
        if request.user.is_authenticated:
            primary_url = reverse('exams:exam_list')
            primary_label = 'このサイトで練習を続ける'
        else:
            primary_url = reverse('signup')
            primary_label = 'このサイトで練習を始める'
        context.update({
            'next_learning_by_level': decorated_next_learning_by_level(),
            'next_learning_primary_url': primary_url,
            'next_learning_primary_label': primary_label,
        })
    return render(request, 'guides.html', context)


def guide_topic(request, slug: str):
    """級×パートの公開ガイド詳細（SEO用）"""
    topic = get_guide_topic(slug)
    if topic is None:
        raise Http404('ガイドが見つかりません。')

    related_topics = []
    for related_slug in topic['related_slugs']:
        related = get_guide_topic(related_slug)
        if related is not None:
            related_topics.append(related)

    cross_level = is_cross_level_guide(topic['slug'])
    if request.user.is_authenticated:
        if cross_level:
            cta_url = reverse('exams:exam_list')
            cta_label = '練習を続ける'
        else:
            cta_url = f"{reverse('exams:exam_list')}?level={topic['level']}"
            cta_label = f"{topic['level_label']}の練習を続ける"
    else:
        cta_url = reverse('signup')
        if cross_level:
            cta_label = '無料で練習を始める'
        else:
            cta_label = f"{topic['level_label']}の本格練習を始める（無料登録）"

    if cross_level:
        try_url = reverse('try_index')
        try_label = '級別のお試し（登録なし）'
        breadcrumb_leaf = topic['topic_label']
    else:
        try_url = reverse('try_level', kwargs={'level': topic['level']})
        # お試しにスピーキング・ライティングは含まれないので、級のみの文言にする
        if topic.get('topic_key') in ('speaking', 'writing'):
            try_label = f"{topic['level_label']}を今すぐ試す（登録なし）"
        else:
            try_label = (
                f"{topic['level_label']}の{topic['topic_label']}を今すぐ試す（登録なし）"
            )
        breadcrumb_leaf = f"{topic['level_label']} {topic['topic_label']}"

    page_url = f"{CANONICAL_ORIGIN}/guides/{topic['slug']}/"
    article_json_ld = {
        '@context': 'https://schema.org',
        '@type': 'Article',
        'headline': topic['h1'],
        'description': topic['meta_description'],
        'inLanguage': 'ja',
        'mainEntityOfPage': page_url,
        'author': {'@type': 'Organization', 'name': 'えいごごはん'},
        'publisher': {
            '@type': 'Organization',
            'name': 'えいごごはん',
            'url': CANONICAL_ORIGIN,
        },
    }
    breadcrumb_json_ld = {
        '@context': 'https://schema.org',
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {
                '@type': 'ListItem',
                'position': 1,
                'name': 'トップ',
                'item': f'{CANONICAL_ORIGIN}/',
            },
            {
                '@type': 'ListItem',
                'position': 2,
                'name': '学習の進め方',
                'item': f'{CANONICAL_ORIGIN}/guides/',
            },
            {
                '@type': 'ListItem',
                'position': 3,
                'name': breadcrumb_leaf,
                'item': page_url,
            },
        ],
    }
    faq_json_ld = {
        '@context': 'https://schema.org',
        '@type': 'FAQPage',
        'mainEntity': [
            {
                '@type': 'Question',
                'name': faq['question'],
                'acceptedAnswer': {
                    '@type': 'Answer',
                    'text': faq['answer'],
                },
            }
            for faq in topic['faqs']
        ],
    }

    return render(
        request,
        'guide_topic.html',
        {
            'topic': topic,
            'related_topics': related_topics,
            'cta_url': cta_url,
            'cta_label': cta_label,
            'try_url': try_url,
            'try_label': try_label,
            'article_json_ld': mark_safe(json.dumps(article_json_ld, ensure_ascii=False)),
            'breadcrumb_json_ld': mark_safe(json.dumps(breadcrumb_json_ld, ensure_ascii=False)),
            'faq_json_ld': mark_safe(json.dumps(faq_json_ld, ensure_ascii=False)),
        },
    )


def resources(request):
    """級別の学習リソース一覧（Phase B）。ローカル確認用フラグがオフなら 404。"""
    if not getattr(settings, 'SHOW_NEXT_LEARNING', False):
        raise Http404('学習リソースページは現在公開していません。')

    if request.user.is_authenticated:
        primary_url = reverse('exams:exam_list')
        primary_label = 'このサイトで練習を続ける'
    else:
        primary_url = reverse('signup')
        primary_label = 'このサイトで練習を始める'

    return render(
        request,
        'resources.html',
        {
            'sections': resources_page_sections(),
            'primary_internal_url': primary_url,
            'primary_internal_label': primary_label,
            'show_next_learning': True,
        },
    )


def privacy_policy(request):
    """プライバシーポリシー（アフィリエイト表記の表示可否を渡す）"""
    return render(
        request,
        'privacy_policy.html',
        {
            'show_next_learning': getattr(settings, 'SHOW_NEXT_LEARNING', False),
        },
    )


def slashless_canonical_redirect(target_path: str):
    """末尾スラッシュ無し → 正規 URL への 301。

    本番ホストでは絶対 URL（GSC Redirect error 対策）。
    ローカルは相対 Location のまま（本番ドメインへ飛ばさない）。
    """

    def _view(request):
        host = request.META.get('HTTP_HOST', '').split(':')[0].lower()
        if host in _CANONICAL_REDIRECT_HOSTS:
            return HttpResponsePermanentRedirect(f'{CANONICAL_ORIGIN}{target_path}')
        return HttpResponsePermanentRedirect(target_path)

    return _view


def guide_topic_slashless_redirect(request, slug: str):
    """級×パートガイドの末尾スラッシュ無し URL を正規 URL へ 301。"""
    target_path = f'/guides/{slug}/'
    host = request.META.get('HTTP_HOST', '').split(':')[0].lower()
    if host in _CANONICAL_REDIRECT_HOSTS:
        return HttpResponsePermanentRedirect(f'{CANONICAL_ORIGIN}{target_path}')
    return HttpResponsePermanentRedirect(target_path)


def try_index(request):
    """ログイン前お試しハブ（級選択）。"""
    return render(
        request,
        'try_index.html',
        {
            'levels': try_level_availability(),
        },
    )


def try_level(request, level: str):
    """級別お試し（文法 + リスニング）。回答は DB に保存しない。"""
    level = str(level)
    if not is_try_level(level):
        raise Http404('対応していない級です。')

    samples = get_try_samples(level)
    results = None
    score = None

    if request.method == 'POST' and samples:
        results = []
        correct_count = 0
        for sample in samples:
            field = f'answer_{sample.key}'
            raw = (request.POST.get(field) or '').strip()
            selected = None
            is_correct = False
            if raw.isdigit():
                selected_id = int(raw)
                selected = next((c for c in sample.choices if c.pk == selected_id), None)
                if selected is not None and sample.correct_choice_id is not None:
                    is_correct = selected.pk == sample.correct_choice_id
            if is_correct:
                correct_count += 1
            results.append({
                'sample': sample,
                'selected': selected,
                'is_correct': is_correct,
                'answered': selected is not None,
            })
        score = {
            'correct': correct_count,
            'total': len(samples),
        }

    if request.user.is_authenticated:
        cta_url = f"{reverse('exams:exam_list')}?level={level}"
        cta_label = f'{level_label(level)}の練習を続ける'
    else:
        cta_url = reverse('signup')
        cta_label = '無料登録して続きを練習する'

    related_guides = [t for t in iter_guide_topics() if t['level'] == level]
    label = level_label(level)
    if level == 'pre2':
        try_meta_description = (
            '英検®準2級の練習サイトをお試し。文法・リスニング・長文を登録なしで無料体験。'
            'オリジナル問題でブラウザ練習できます。'
        )
        try_og_description = '登録なしで英検®準2級の練習サイトを体験。文法・リスニング・長文対応。'
    elif level in ('4', '3'):
        try_meta_description = (
            f'アカウント不要。英検®{label}の文法・リスニング・長文を登録なし・無料で1問からお試し。'
            'ブラウザですぐ体験できます。'
        )
        try_og_description = (
            f'アカウント不要。英検®{label}の文法・リスニング・長文を登録なしで1問から。'
        )
    else:
        try_meta_description = (
            f'アカウント不要。英検®{label}の文法・リスニングを登録なし・無料で1問からお試し。'
            'オリジナル練習です。'
        )
        try_og_description = (
            f'アカウント不要。英検®{label}の文法とリスニングを登録なしで1問から。'
        )

    return render(
        request,
        'try_level.html',
        {
            'level': level,
            'level_label': label,
            'samples': samples,
            'results': results,
            'score': score,
            'cta_url': cta_url,
            'cta_label': cta_label,
            'show_form': results is None and bool(samples),
            'related_guides': related_guides,
            'try_meta_description': try_meta_description,
            'try_og_description': try_og_description,
        },
    )


def try_level_slashless_redirect(request, level: str):
    target_path = f'/try/{level}/'
    host = request.META.get('HTTP_HOST', '').split(':')[0].lower()
    if host in _CANONICAL_REDIRECT_HOSTS:
        return HttpResponsePermanentRedirect(f'{CANONICAL_ORIGIN}{target_path}')
    return HttpResponsePermanentRedirect(target_path)
