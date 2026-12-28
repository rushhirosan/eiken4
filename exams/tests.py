from django.test import TestCase, Client, override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.core.cache import cache
from unittest.mock import patch
from datetime import timedelta

from .models import (
    Question,
    Choice,
    UserProgress,
    UserAnswer,
    ReadingUserAnswer,
    Feedback,
    UserStreak,
    UserBadge,
)
from .forms import FeedbackForm, FEEDBACK_CONTENT_MAX_LENGTH
from questions.models import (
    ReadingPassage,
    ReadingQuestion,
    ReadingChoice,
    ListeningQuestion,
    ListeningChoice,
    ListeningUserAnswer,
)
from django.utils import timezone
from exams.provenance import PROVENANCE_BLOCKED, PROVENANCE_ORIGINAL

User = get_user_model()


class QuestionModelTest(TestCase):
    """Questionモデルのテスト"""
    
    def setUp(self):
        """テストデータの準備"""
        self.question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='grammar_fill',
            question_text='テスト問題文',
            explanation='テスト解説'
        )
    
    def test_resolved_audio_file_listening_conversation_fallback(self):
        """audio_file が空でも会話リスニングは規約パスを返す"""
        q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='listening_conversation',
            question_text='Q1',
            question_number=7,
            audio_file='',
        )
        self.assertEqual(q.resolved_audio_file(), 'audio/level4/part2/listening_conversation_question7.mp3')

    def test_resolved_audio_file_prefers_db_when_set(self):
        """audio_file があればその値を優先する"""
        custom = 'audio/custom/foo.mp3'
        q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='listening_conversation',
            question_text='Q',
            question_number=1,
            audio_file=custom,
        )
        self.assertEqual(q.resolved_audio_file(), custom)

    def test_resolved_audio_file_strips_whitespace_empty_means_fallback(self):
        """空白のみの audio_file は未設定とみなしてフォールバックする"""
        q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='listening_passage',
            question_text='P1',
            question_number=3,
            audio_file='   ',
        )
        self.assertEqual(q.resolved_audio_file(), 'audio/level4/part3/listening_passage_question3.mp3')

    def test_resolved_audio_file_listening_illustration_on_question_model(self):
        """共通 Question でイラスト型のとき part1 の規約パスを返す"""
        q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='listening_illustration',
            question_text='Ill',
            question_number=12,
            audio_file='',
        )
        self.assertEqual(q.resolved_audio_file(), 'audio/level4/part1/listening_illustration_question12.mp3')

    def test_question_creation(self):
        """Questionが正しく作成されるかテスト"""
        self.assertEqual(self.question.level, '4')
        self.assertEqual(self.question.question_type, 'grammar_fill')
        self.assertEqual(self.question.question_text, 'テスト問題文')
        self.assertTrue(isinstance(self.question, Question))
    
    def test_question_str(self):
        """Questionの__str__メソッドのテスト"""
        expected = '文法・語彙問題 - Grade 4'
        self.assertEqual(str(self.question), expected)
    
    def test_question_get_question_type_display(self):
        """問題タイプの表示名を取得できるかテスト"""
        self.assertEqual(self.question.get_question_type_display(), '文法・語彙問題')


class ChoiceModelTest(TestCase):
    """Choiceモデルのテスト"""
    
    def setUp(self):
        """テストデータの準備"""
        self.question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='grammar_fill',
            question_text='テスト問題'
        )
        self.choice = Choice.objects.create(
            question=self.question,
            choice_text='選択肢1',
            is_correct=True,
            order=1
        )
    
    def test_choice_creation(self):
        """Choiceが正しく作成されるかテスト"""
        self.assertEqual(self.choice.choice_text, '選択肢1')
        self.assertTrue(self.choice.is_correct)
        self.assertEqual(self.choice.question, self.question)
    
    def test_choice_str(self):
        """Choiceの__str__メソッドのテスト"""
        self.assertIn('選択肢1', str(self.choice))


class UserProgressModelTest(TestCase):
    """UserProgressモデルのテスト"""
    
    def setUp(self):
        """テストデータの準備"""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        self.progress = UserProgress.objects.create(
            user=self.user,
            level='4',
            question_type='grammar_fill',
            total_attempts=10,
            correct_answers=8
        )
    
    def test_progress_creation(self):
        """UserProgressが正しく作成されるかテスト"""
        self.assertEqual(self.progress.user, self.user)
        self.assertEqual(self.progress.level, '4')
        self.assertEqual(self.progress.total_attempts, 10)
        self.assertEqual(self.progress.correct_answers, 8)
        self.assertEqual(self.progress.accuracy_rate, 80.0)
    
    def test_progress_accuracy_calculation(self):
        """正答率の計算が正しいかテスト"""
        expected_accuracy = (8 / 10) * 100
        self.assertEqual(self.progress.accuracy_rate, expected_accuracy)


class ExamListViewTest(TestCase):
    """試験一覧ビューのテスト"""
    
    def setUp(self):
        """テストデータの準備"""
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123',
            preferred_exam_level='4',
        )
        self.url = reverse('exams:exam_list')
    
    def test_exam_list_view_requires_login(self):
        """試験一覧ページがログイン必須かテスト"""
        response = self.client.get(self.url)
        # ログイン必須なのでリダイレクト
        self.assertEqual(response.status_code, 302)
    
    def test_exam_list_view_accessible(self):
        """ログイン後の試験一覧ページにアクセスできるかテスト"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'exams/exam_list.html')

    def test_exam_list_redirects_new_user_to_choose_level(self):
        """級未設定の新規ユーザーは級選択へ誘導する"""
        self.user.preferred_exam_level = ''
        self.user.save(update_fields=['preferred_exam_level'])
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url)
        self.assertRedirects(response, reverse('exams:choose_exam_level'))
    
    def test_exam_list_defaults_to_preferred_level_4(self):
        """設定済みなら4級にフォーカスする"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url)
        self.assertContains(response, '現在の試験級')
        self.assertContains(response, '4級')
        self.assertContains(response, '級を変更')
        self.assertContains(response, 'name="level"')
        self.assertContains(response, '<option value="4" selected>4級</option>', html=True)
        self.assertNotContains(response, 'exam-level-tab')
        self.assertNotContains(response, 'exam-list-hero')
        self.assertContains(response, '長文はランダム10問に含まれません')
        self.assertNotContains(response, 'ライティングはランダム10問に含まれません')

    def test_exam_list_level_query_switches_focus(self):
        """?level= で級を切り替え、セッションとユーザーに保存する"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url, {'level': '3'})
        self.assertContains(response, 'id="level-panel-3"')
        self.assertContains(response, '<option value="3" selected>3級</option>', html=True)
        self.assertContains(response, 'ライティング問題')
        self.assertContains(response, '長文・ライティングはランダム10問に含まれません')
        self.assertEqual(self.client.session.get('preferred_exam_level'), '3')
        self.user.refresh_from_db()
        self.assertEqual(self.user.preferred_exam_level, '3')

        response = self.client.get(self.url)
        self.assertContains(response, 'id="level-panel-3"')
        self.assertContains(response, 'ライティング問題')
        self.assertNotContains(response, 'type=word_order')

    def test_exam_list_restores_preferred_level_after_relogin(self):
        """ログアウト後も、前回選んだ級を問題一覧に復元する"""
        self.client.login(username='testuser', password='testpass123')
        self.client.get(self.url, {'level': '5'})
        self.user.refresh_from_db()
        self.assertEqual(self.user.preferred_exam_level, '5')

        self.client.logout()
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url)
        self.assertContains(response, 'id="level-panel-5"')
        self.assertContains(response, '<option value="5" selected>5級</option>', html=True)
        self.assertEqual(self.client.session.get('preferred_exam_level'), '5')

    def test_exam_list_falls_back_to_recent_progress_level(self):
        """ユーザー設定が空でも、直近の学習級を問題一覧に使う"""
        self.user.preferred_exam_level = ''
        self.user.save(update_fields=['preferred_exam_level'])
        UserProgress.objects.create(
            user=self.user,
            level='3',
            question_type='grammar_fill',
            total_attempts=1,
            correct_answers=1,
            last_attempted=timezone.now(),
        )
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url)
        self.assertContains(response, 'id="level-panel-3"')
        self.assertEqual(self.client.session.get('preferred_exam_level'), '3')

    def test_exam_list_shows_daily_missions(self):
        """問題一覧に今日のミッションカードが表示される"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url)
        self.assertContains(response, '今日のミッション')
        self.assertContains(response, '今日3問解く')

    def test_exam_list_daily_goal_query_updates_session(self):
        """daily_goal クエリで目標問題数を級別セッションに保存する"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url, {'daily_goal': '10'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session.get('daily_mission_goal_4'), 10)
        self.assertContains(response, '今日10問解く')

    def test_exam_list_daily_goal_is_scoped_per_level(self):
        """級ごとにミッション目標を保持する"""
        self.client.login(username='testuser', password='testpass123')
        self.client.get(self.url, {'level': '4', 'daily_goal': '10'})
        self.client.get(self.url, {'level': '3', 'daily_goal': '5'})
        session = self.client.session
        self.assertEqual(session.get('daily_mission_goal_4'), 10)
        self.assertEqual(session.get('daily_mission_goal_3'), 5)

        response = self.client.get(self.url, {'level': '3'})
        self.assertContains(response, '今日5問解く')
        response = self.client.get(self.url, {'level': '4'})
        self.assertContains(response, '今日10問解く')

    def test_exam_list_shows_habit_status(self):
        """問題一覧にストリークとバッジ数のコンパクト表示がある"""
        UserStreak.objects.create(
            user=self.user,
            current_streak=4,
            longest_streak=4,
            last_active_date=timezone.localdate(),
        )
        UserBadge.objects.create(user=self.user, badge_id='first_reading')
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url)
        self.assertContains(response, '4日')
        self.assertContains(response, '集めたバッジ 1個')
        self.assertContains(response, 'badgeCollectionModal')
        self.assertContains(response, 'exam-habit-streak-btn')
        self.assertContains(response, '1日1問で連続記録')

    def test_exam_list_shows_grace_notice_during_streak_grace(self):
        """1日お休みした翌々日は連続キープの案内を表示する"""
        UserStreak.objects.create(
            user=self.user,
            current_streak=7,
            longest_streak=7,
            last_active_date=timezone.localdate() - timedelta(days=2),
        )
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url)
        self.assertContains(response, '今週あと1回、連続をキープできます')
        self.assertContains(response, '7日連続をキープ')
        html = response.content.decode()
        status_line = html.split('exam-habit-status-line', 1)[1].split('</div>', 1)[0]
        self.assertIn('exam-habit-grace-notice', status_line)
        self.assertNotIn('<p class="exam-habit-grace-notice', html)

    def test_exam_list_badge_modal_shows_unlock_hint_for_unearned(self):
        """未獲得バッジにも獲得条件を表示する"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url)
        self.assertContains(response, '累計50問に到達した')
        self.assertContains(response, 'まだ獲得していません')

    def test_question_list_sets_preferred_level(self):
        """問題一覧に入ると選択中の級がセッションに保存される"""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('exams:question_list_by_level', kwargs={'level': '3'})
        self.client.get(url, {'type': 'grammar_fill'})
        self.assertEqual(self.client.session.get('preferred_exam_level'), '3')

        response = self.client.get(self.url)
        self.assertContains(response, '3級')


class ChooseExamLevelViewTest(TestCase):
    """初回級選択オンボーディングのテスト"""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='newlearner',
            email='newlearner@example.com',
            password='testpass123',
        )
        self.url = reverse('exams:choose_exam_level')

    def test_choose_level_requires_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_choose_level_shows_cards_for_new_user(self):
        self.client.login(username='newlearner', password='testpass123')
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'exams/choose_exam_level.html')
        self.assertContains(response, '受験する級を選んでください')
        self.assertContains(response, '5級で始める')
        self.assertContains(response, '4級で始める')
        self.assertContains(response, '3級で始める')
        self.assertContains(response, 'わからない・あとで決める')

    def test_choose_level_get_sets_preference_and_redirects(self):
        self.client.login(username='newlearner', password='testpass123')
        response = self.client.get(self.url, {'level': '5'})
        self.assertRedirects(response, reverse('exams:exam_list'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.preferred_exam_level, '5')
        self.assertEqual(self.client.session.get('preferred_exam_level'), '5')

        exam_list = self.client.get(reverse('exams:exam_list'))
        self.assertEqual(exam_list.status_code, 200)
        self.assertContains(exam_list, '<option value="5" selected>5級</option>', html=True)

    def test_choose_level_skip_defaults_to_level_4(self):
        self.client.login(username='newlearner', password='testpass123')
        response = self.client.post(self.url, {'skip': '1'})
        self.assertRedirects(response, reverse('exams:exam_list'))
        self.user.refresh_from_db()
        self.assertEqual(self.user.preferred_exam_level, '4')

    def test_choose_level_redirects_when_already_set(self):
        self.user.preferred_exam_level = '3'
        self.user.save(update_fields=['preferred_exam_level'])
        self.client.login(username='newlearner', password='testpass123')
        response = self.client.get(self.url)
        self.assertRedirects(response, reverse('exams:exam_list'))


class Level3RandomAndMockTests(TestCase):
    """3級のランダム10問・模擬試験まわりのテスト"""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='level3user',
            email='level3@example.com',
            password='testpass123',
        )
        self.client.login(username='level3user', password='testpass123')

    def test_random_categories_and_per_category_count_for_level3(self):
        from exams.views import (
            RANDOM_QUESTION_COUNT,
            _random_categories_for_level,
            _random_per_category_count,
        )

        categories = _random_categories_for_level('3')
        self.assertEqual(len(categories), 4)
        self.assertNotIn('word_order', [name for name, _ in categories])
        per = _random_per_category_count(len(categories))
        self.assertGreaterEqual(per * len(categories), RANDOM_QUESTION_COUNT)
        self.assertEqual(per, 3)

    def test_mock_exam_structure_level3_excludes_word_order(self):
        from exams.views import _get_mock_exam_structure

        structure = _get_mock_exam_structure('3')
        categories = [name for name, _, _ in structure]
        self.assertNotIn('word_order', categories)
        self.assertIn('reading_comprehension', categories)
        self.assertIn('listening_passage', categories)

    @patch('exams.views._build_exam_unlock_status')
    def test_random_quiz_level3_returns_ten_questions(self, mock_unlock):
        mock_unlock.return_value = {
            'random': {
                'is_unlocked': True,
                'ready_count': 3,
                'required_count': 3,
                'required_rate': 20,
            },
            'mock_exam': {
                'is_unlocked': False,
                'remaining_categories': [],
                'total_categories': 0,
            },
        }
        for qtype in (
            'grammar_fill',
            'conversation_fill',
            'listening_conversation',
        ):
            for i in range(3):
                q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                    question_text=f'{qtype}-{i}',
                    question_type=qtype,
                    level='3',
                    question_number=i + 1,
                    explanation='test',
                )
                Choice.objects.create(
                    question=q, choice_text='a', is_correct=True, order=1
                )
        for i in range(3):
            lq = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'li-{i}',
                image='images/test.png',
                audio='audio/test.mp3',
                correct_answer='1',
                level='3',
            )
            ListeningChoice.objects.create(
                question=lq, choice_text='A', is_correct=True, order=1
            )

        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '3'}),
            {'type': 'random'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['questions']), 10)

    @patch('exams.views._build_exam_unlock_status')
    def test_mock_exam_level3_title_shows_grade3(self, mock_unlock):
        mock_unlock.return_value = {
            'random': {
                'is_unlocked': True,
                'ready_count': 3,
                'required_count': 3,
                'required_rate': 20,
            },
            'mock_exam': {
                'is_unlocked': True,
                'remaining_categories': [],
                'total_categories': 6,
            },
        }
        for i in range(15):
            q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'g{i}',
                question_type='grammar_fill',
                level='3',
                question_number=i + 1,
                explanation='test',
            )
            Choice.objects.create(question=q, choice_text='a', is_correct=True, order=1)
        for i in range(5):
            q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'c{i}',
                question_type='conversation_fill',
                level='3',
                question_number=i + 1,
                explanation='test',
            )
            Choice.objects.create(question=q, choice_text='a', is_correct=True, order=1)
        for i in range(10):
            q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'lc{i}',
                question_type='listening_conversation',
                level='3',
                question_number=i + 1,
                explanation='test',
            )
            Choice.objects.create(question=q, choice_text='a', is_correct=True, order=1)
        for i in range(10):
            q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'lp{i}',
                question_type='listening_passage',
                level='3',
                question_number=i + 1,
                explanation='test',
            )
            Choice.objects.create(question=q, choice_text='a', is_correct=True, order=1)
        for i in range(10):
            lq = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'li{i}',
                image='images/test.png',
                audio='audio/test.mp3',
                correct_answer='1',
                level='3',
            )
            ListeningChoice.objects.create(
                question=lq, choice_text='A', is_correct=True, order=1
            )
        for ident in ('a', 'b', 'c'):
            passage = ReadingPassage.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                level='3', identifier=ident, text=f'passage {ident}'
            )
            rq = ReadingQuestion.objects.create(
                passage=passage,
                question_text='Q?',
                question_number=1,
            )
            ReadingChoice.objects.create(
                question=rq, choice_text='A', is_correct=True, order=1
            )

        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '3'}),
            {'type': 'mock_exam'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'exams/mock_exam.html')
        self.assertContains(response, '模擬試験問題（3級）')
        self.assertNotContains(response, '模擬試験問題（4級）')
        self.assertContains(response, 'mock-section-banner')
        self.assertContains(response, 'mock-timer-bar')
        self.assertContains(response, 'id="writingTime"')
        self.assertContains(response, 'id="listeningTime"')
        self.assertContains(response, 'data-writing-minutes="35"')
        self.assertContains(response, 'data-listening-minutes="30"')
        self.assertContains(response, '筆記（大問1-4）')
        self.assertContains(response, '第1部: リスニングイラスト問題')
        self.assertContains(response, 'listening-illustration-img-wrap')
        self.assertContains(response, 'question-card')
        # 空の card+header 見出しは使わない（base のグラデと重なるため）
        self.assertNotContains(
            response,
            'card border-primary mb-3',
        )


class Level5ExamListTests(TestCase):
    """5級の試験一覧・模擬試験構成のテスト"""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='level5user',
            email='level5@example.com',
            password='testpass123',
        )
        self.url = reverse('exams:exam_list')
        self.client.login(username='level5user', password='testpass123')

    def test_exam_list_level5_shows_correct_types(self):
        response = self.client.get(self.url, {'level': '5'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="level-panel-5"')
        self.assertContains(response, '5級')
        self.assertContains(response, 'type=word_order')
        self.assertContains(response, 'type=listening_illustration_part3')
        self.assertContains(response, 'type=speaking')
        self.assertNotContains(response, 'type=reading_comprehension')
        self.assertNotContains(response, 'type=writing')
        self.assertEqual(self.client.session.get('preferred_exam_level'), '5')

    def test_speaking_practice_shows_level5_questions(self):
        Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text="Sam's Pet\n\nSam is 10 years old.",
            question_type='speaking',
            level='5',
            question_number=1,
            explanation='ref',
            speaking_data={
                'title': "Sam's Pet",
                'passage': 'Sam is 10 years old.',
                'illustration': '',
                'silent_seconds': 20,
                'turn_over_after': None,
                'questions': [
                    {'number': 1, 'prompt': 'How old is Sam?', 'kind': 'passage'},
                    {'number': 2, 'prompt': 'What color is Lisa?', 'kind': 'passage'},
                    {'number': 3, 'prompt': 'What animal do you like?', 'kind': 'personal'},
                ],
            },
        )
        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '5'}),
            {'type': 'speaking', 'status': 'unanswered', 'num_questions': '5'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '黙読をはじめる')
        self.assertContains(response, 'How old is Sam?')
        self.assertContains(response, '練習の流れ', count=1)
        self.assertContains(response, '黙読は20秒です。音読は残り時間が0になるまで待ち、そのあとカードの質問、最後に自分のことです。')
        self.assertContains(response, 'data-aloud-seconds="30"')
        self.assertContains(response, 'data-auto-advance="1"')
        self.assertContains(response, '声を出さずに読んでください')
        self.assertContains(response, '読み終わっても、残り時間があるあいだは待ちます')
        self.assertContains(response, '音読はここまでです')
        self.assertContains(response, '最後の質問は、あなた自身のことです')
        self.assertEqual(response.context['speaking_total_count'], 1)
        self.assertEqual(len(response.context['questions']), 1)
        self.assertNotContains(response, '表示できるスピーキング問題がありません')
        self.assertNotContains(response, 'この級のスピーキング問題はまだ登録されていません')
        self.assertNotContains(response, '残り時間が0になるまで次へは進めません')

    def test_parse_level4_speaking_yes_no_and_aloud_seconds(self):
        from questions.management.commands.register_speaking_questions import (
            _parse_speaking_block,
        )

        block = """
問題1:
【Title】
Park Picnic

【Passage】
Hana rides to the park every Saturday.

【Illustration】
公園。女の子がおにぎりを食べている。

【Questions】
1. [passage] When does Hana go to the park?
2. [passage] What color is Hana's bike?
3. [illustration] What is the girl eating?
4. [personal] Do you like going to the park?
   Yes: Please tell me more.
   No: What do you like to do on Saturday?

【参考解答】
1. Every Saturday.
2. It is blue.
3. She is eating a rice ball.
4. [Yes] I go every Saturday. / I play with my friend.
4. [No] I read books at home.
"""
        parsed = _parse_speaking_block(block, 1, '4')
        self.assertIsNotNone(parsed)
        data = parsed[2]
        self.assertEqual(data['aloud_seconds'], 30)
        self.assertIsNone(data['turn_over_after'])
        personal = data['questions'][3]
        self.assertEqual(personal['yes_prompt'], 'Please tell me more.')
        self.assertEqual(personal['no_prompt'], 'What do you like to do on Saturday?')
        self.assertEqual(personal['yes_samples'], ['I go every Saturday.', 'I play with my friend.'])
        self.assertEqual(personal['no_samples'], ['I read books at home.'])
        self.assertEqual(personal['sample_answers'], [])

        level5 = _parse_speaking_block(block, 1, '5')
        self.assertEqual(level5[2]['aloud_seconds'], 30)

    def test_level4_speaking_keeps_card_and_yes_no_followup(self):
        Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='Park Picnic\n\nHana rides a blue bike.',
            question_type='speaking',
            level='4',
            question_number=1,
            explanation='ref',
            speaking_data={
                'title': 'Park Picnic',
                'passage': 'Hana rides a blue bike to the park.',
                'illustration': '公園。女の子がおにぎりを食べている。',
                'silent_seconds': 20,
                'aloud_seconds': 30,
                'turn_over_after': None,
                'questions': [
                    {'number': 1, 'prompt': 'When does Hana go?', 'kind': 'passage'},
                    {'number': 2, 'prompt': 'What color is the bike?', 'kind': 'passage'},
                    {'number': 3, 'prompt': 'What is the girl eating?', 'kind': 'illustration'},
                    {
                        'number': 4,
                        'prompt': 'Do you like going to the park?',
                        'kind': 'personal',
                        'yes_prompt': 'Please tell me more.',
                        'no_prompt': 'What do you like to do on Saturday?',
                        'yes_samples': ['I go every Saturday.'],
                        'no_samples': ['I read books at home.'],
                    },
                ],
            },
        )
        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '4'}),
            {'type': 'speaking', 'status': 'all', 'num_questions': 'all'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-aloud-seconds="30"')
        self.assertContains(response, '残り時間が0になるまで次へは進めません')
        self.assertContains(response, 'No.4は Yes / No のあと、次の質問')
        html = response.content.decode()
        step3 = html.split('data-step="q-3"', 1)[1].split('data-step="q-4"', 1)[0]
        self.assertIn('Hana rides a blue bike to the park.', step3)
        self.assertIn('おにぎり', step3)
        step4 = html.split('data-step="q-4"', 1)[1].split('data-step="review"', 1)[0]
        self.assertNotIn('Hana rides a blue bike to the park.', step4)
        self.assertIn('Do you like going to the park?', step4)
        self.assertIn('>Yes<', step4)
        self.assertIn('>No<', step4)
        self.assertIn('Please tell me more.', step4)
        self.assertIn('What do you like to do on Saturday?', step4)

    def test_speaking_answer_results_is_light_without_full_reference_dump(self):
        from exams.models import SpeakingUserAnswer

        question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text="City Museum\n\nMany students visit.",
            question_type='speaking',
            level='3',
            question_number=1,
            explanation='long explanation dump',
            speaking_data={
                'title': 'City Museum',
                'passage': 'Many students visit the city museum.',
                'illustration': '博物館。案内係がパネルを指さしている。',
                'silent_seconds': 20,
                'turn_over_after': 3,
                'questions': [
                    {
                        'number': 1,
                        'prompt': 'What do students look at in the museum?',
                        'kind': 'passage',
                        'sample_answers': ['Old tools.'],
                    },
                    {
                        'number': 2,
                        'prompt': 'What is the girl doing?',
                        'kind': 'illustration',
                        'sample_answers': ['She is looking at old tools.'],
                    },
                ],
            },
        )
        SpeakingUserAnswer.objects.create(
            user=self.user,
            question=question,
            response_json={'q1': 'Old tools.', 'q2': ''},
        )
        session = self.client.session
        session[f'answered_questions_speaking_3'] = [question.id]
        session.save()

        response = self.client.get(
            reverse(
                'exams:answer_results',
                kwargs={'level': '3', 'question_type': 'speaking'},
            )
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '練習済み')
        self.assertContains(response, '記録しました')
        self.assertContains(response, "gtag('event', 'practice_complete'")
        self.assertContains(response, "params.level = '3'")
        self.assertContains(response, "params.question_type = 'speaking'")
        self.assertContains(response, 'あなたのメモ: Old tools.')
        self.assertContains(response, '参考: Old tools.')
        # Full practice-card dump should not reappear on results.
        self.assertNotContains(response, 'Many students visit the city museum.')
        self.assertNotContains(response, '博物館。案内係がパネルを指さしている。')
        self.assertNotContains(response, 'long explanation dump')
        self.assertNotContains(response, 'What is the girl doing?')
        memos = response.context['answers_with_questions'][0]['memo_compare']
        self.assertEqual(len(memos), 1)
        self.assertEqual(memos[0]['number'], 1)

    def test_exam_list_level5_random_scope_description(self):
        response = self.client.get(self.url, {'level': '5'})
        self.assertContains(response, '文法・会話・語順・リスニングから出題されます')
        self.assertNotContains(response, '長文はランダム10問に含まれません')

    def test_word_order_dedicated_renders_newlines(self):
        """語順選択メニューでは問題文の改行が <br> になる"""
        Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text=(
                '私は朝，歩いて学校へ行きます。\n'
                '① to ② school ③ walk ④ in\n'
                'I [1番目] ( ) [3番目] ( ) the morning.'
            ),
            question_type='word_order',
            level='5',
            question_number=1,
            explanation='test',
        )
        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '5'}),
            {'type': 'word_order', 'status': 'all', 'num_questions': 'all'},
        )
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn('私は朝，歩いて学校へ行きます。<br>', content)
        self.assertIn('① to ② school ③ walk ④ in<br>', content)

    @patch('exams.views._build_exam_unlock_status')
    def test_word_order_in_random_also_renders_newlines(self, mock_unlock):
        """ランダム10問でも語順選択は専用メニューと同じく改行表示する"""
        mock_unlock.return_value = {
            'random': {
                'is_unlocked': True,
                'ready_count': 3,
                'required_count': 3,
                'required_rate': 20,
            },
            'mock_exam': {
                'is_unlocked': False,
                'remaining_categories': [],
                'total_categories': 0,
            },
        }
        Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text=(
                '今日はとても暑いです。\n'
                '① it ② is ③ very hot ④ today\n'
                '[1番目] ( ) [3番目] ( ).'
            ),
            question_type='word_order',
            level='5',
            question_number=1,
            explanation='test',
        )
        # 合計10問以下にして sample で語順が落ちないようにする
        for qtype in ('grammar_fill', 'conversation_fill', 'listening_conversation'):
            Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'sample {qtype}',
                question_type=qtype,
                level='5',
                question_number=1,
                explanation='test',
            )
        from questions.models import ListeningChoice, ListeningQuestion

        lq = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='listening',
            image='images/test.png',
            audio='audio/test.mp3',
            correct_answer='1',
            level='5',
        )
        ListeningChoice.objects.create(
            question=lq, choice_text='A', is_correct=True, order=1
        )

        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '5'}),
            {'type': 'random'},
        )
        self.assertEqual(response.status_code, 200)
        content = response.content.decode()
        self.assertIn('今日はとても暑いです。<br>', content)
        self.assertIn('① it ② is ③ very hot ④ today<br>', content)

    @patch('exams.views._build_exam_unlock_status')
    def test_word_order_in_mock_exam_also_renders_newlines(self, mock_unlock):
        """5級模擬試験（question_list.html）でも語順の改行を維持する"""
        mock_unlock.return_value = {
            'random': {
                'is_unlocked': True,
                'ready_count': 3,
                'required_count': 3,
                'required_rate': 20,
            },
            'mock_exam': {
                'is_unlocked': True,
                'remaining_categories': [],
                'total_categories': 6,
            },
        }
        # 模擬試験の構成数に合わせて最低限の問題を用意
        for i in range(15):
            q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'g{i}',
                question_type='grammar_fill',
                level='5',
                question_number=i + 1,
                explanation='test',
            )
            Choice.objects.create(question=q, choice_text='a', is_correct=True, order=1)
        for i in range(5):
            q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'c{i}',
                question_type='conversation_fill',
                level='5',
                question_number=i + 1,
                explanation='test',
            )
            Choice.objects.create(question=q, choice_text='a', is_correct=True, order=1)
        for i in range(5):
            text = (
                '今日はとても暑いです。\n① it ② is ③ very hot ④ today\n[1番目] ( ) [3番目] ( ).'
                if i == 0
                else f'w{i}\n① a ② b ③ c ④ d\n[1番目] ( ) [3番目] ( ).'
            )
            q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=text,
                question_type='word_order',
                level='5',
                question_number=i + 1,
                explanation='test',
            )
            Choice.objects.create(question=q, choice_text='① — ②', is_correct=True, order=1)
        for i in range(5):
            q = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'lc{i}',
                question_type='listening_conversation',
                level='5',
                question_number=i + 1,
                explanation='test',
            )
            Choice.objects.create(question=q, choice_text='a', is_correct=True, order=1)
        from questions.models import ListeningChoice, ListeningQuestion

        for i in range(20):
            lq = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
                question_text=f'l{i}',
                image=f'images/level5/part1/listening_illustration_image{i + 1}.png',
                audio=f'audio/level5/part1/listening_illustration_question{i + 1}.mp3',
                correct_answer='1',
                level='5',
            )
            ListeningChoice.objects.create(
                question=lq, choice_text='A', is_correct=True, order=1
            )

        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '5'}),
            {'type': 'mock_exam'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'exams/mock_exam.html')
        self.assertContains(response, '模擬試験問題（5級）')
        self.assertContains(response, 'mock-timer-bar')
        self.assertContains(response, 'data-writing-minutes="25"')
        self.assertContains(response, 'data-listening-minutes="20"')
        self.assertContains(response, '筆記（大問1-3）')
        content = response.content.decode()
        self.assertIn('今日はとても暑いです。<br>', content)
        self.assertIn('① it ② is ③ very hot ④ today<br>', content)

    def test_mock_exam_time_limits_by_level(self):
        from exams.views import _mock_exam_time_limits

        self.assertEqual(_mock_exam_time_limits('5'), (25, 20))
        self.assertEqual(_mock_exam_time_limits('4'), (35, 30))
        self.assertEqual(_mock_exam_time_limits('3'), (35, 30))
        self.assertEqual(_mock_exam_time_limits('pre2'), (80, 25))

    def test_mock_exam_structure_is_50_questions_without_reading(self):
        from exams.views import _get_mock_exam_structure

        structure = _get_mock_exam_structure('5')
        total = sum(count for _, _, count in structure)
        categories = [name for name, _, _ in structure]
        self.assertEqual(total, 50)
        self.assertNotIn('reading_comprehension', categories)
        self.assertIn('listening_illustration_part3', categories)

    def test_mock_exam_structure_pre2_matches_full_practice_set(self):
        from exams.views import _get_mock_exam_structure

        structure = _get_mock_exam_structure('pre2')
        by_name = {name: count for name, _, count in structure}
        self.assertEqual(by_name['grammar_fill'], 15)
        self.assertEqual(by_name['conversation_fill'], 5)
        self.assertEqual(by_name['reading_comprehension'], 3)
        self.assertEqual(by_name['listening_illustration'], 10)
        self.assertEqual(by_name['listening_conversation'], 10)
        self.assertEqual(by_name['listening_passage'], 10)
        self.assertNotIn('word_order', by_name)
        # 選択式だけでも50問（長文の設問数は本文ごとの設問が加算される）
        self.assertEqual(
            by_name['grammar_fill']
            + by_name['conversation_fill']
            + by_name['listening_illustration']
            + by_name['listening_conversation']
            + by_name['listening_passage'],
            50,
        )

    def test_listening_illustration_audio_uses_part3_for_no101_plus(self):
        from questions.level_paths import db_audio_path, listening_illustration_audio_part

        # 第1部（会話応答）= No.1–100、第3部（イラスト一致）= No.101+
        self.assertEqual(listening_illustration_audio_part('5', 100), 'part1')
        self.assertEqual(listening_illustration_audio_part('5', 101), 'part3')
        self.assertEqual(
            db_audio_path('5', 'part3', 'listening_illustration_question101.mp3'),
            'audio/level5/part3/listening_illustration_question101.mp3',
        )
        self.assertEqual(listening_illustration_audio_part('4', 105), 'part1')

    def test_clear_progress_only_clears_level5(self):
        q5 = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='5',
            question_type='grammar_fill',
            question_text='5級',
        )
        q4 = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='grammar_fill',
            question_text='4級',
        )
        choice5 = Choice.objects.create(
            question=q5,
            choice_text='A',
            is_correct=True,
            order=1,
        )
        UserProgress.objects.create(
            user=self.user,
            level='5',
            question_type='grammar_fill',
            total_attempts=1,
            correct_answers=1,
        )
        UserProgress.objects.create(
            user=self.user,
            level='4',
            question_type='grammar_fill',
            total_attempts=2,
            correct_answers=1,
        )
        UserAnswer.objects.create(
            user=self.user,
            question=q5,
            selected_choice=choice5,
            is_correct=True,
        )
        url = reverse('exams:clear_progress')
        response = self.client.post(url, {'level': '5'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            UserProgress.objects.filter(user=self.user, level='5').exists()
        )
        self.assertTrue(
            UserProgress.objects.filter(user=self.user, level='4').exists()
        )


class ProgressViewTest(TestCase):
    """進捗ページビューのテスト"""
    
    def setUp(self):
        """テストデータの準備"""
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        self.url = reverse('exams:progress')
    
    def test_progress_view_requires_login(self):
        """進捗ページがログイン必須かテスト"""
        response = self.client.get(self.url)
        # リダイレクトされる（ログインページへ）
        self.assertEqual(response.status_code, 302)
    
    def test_progress_view_with_login(self):
        """ログイン後の進捗ページアクセステスト"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'exams/progress.html')

    def test_progress_rate_ignores_blocked_answers(self):
        """取り組み率の分子は公開中 original のみ。blocked への回答は数えない。"""
        self.client.login(username='testuser', password='testpass123')
        original = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='5',
            question_type='grammar_fill',
            question_text='original',
        )
        blocked = Question.objects.create(
            provenance=PROVENANCE_BLOCKED,
            level='5',
            question_type='grammar_fill',
            question_text='blocked',
        )
        original_choice = Choice.objects.create(
            question=original, choice_text='A', is_correct=True, order=1,
        )
        blocked_choice = Choice.objects.create(
            question=blocked, choice_text='B', is_correct=True, order=1,
        )
        UserAnswer.objects.create(
            user=self.user,
            question=blocked,
            selected_choice=blocked_choice,
            is_correct=True,
        )

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        grammar = response.context['progress_data']['5']['grammar_fill']
        self.assertEqual(grammar['answered_questions'], 0)
        self.assertEqual(grammar['total_questions'], 1)
        self.assertEqual(grammar['progress_rate'], 0)

        UserAnswer.objects.create(
            user=self.user,
            question=original,
            selected_choice=original_choice,
            is_correct=True,
        )
        response = self.client.get(self.url)
        grammar = response.context['progress_data']['5']['grammar_fill']
        self.assertEqual(grammar['answered_questions'], 1)
        self.assertEqual(grammar['total_questions'], 1)
        self.assertEqual(grammar['progress_rate'], 100)

    def test_progress_level3_hides_word_order(self):
        """3級の進捗表示に語順選択問題を含めない"""
        self.client.login(username='testuser', password='testpass123')
        Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='3',
            question_type='grammar_fill',
            question_text='3級テスト',
        )
        response = self.client.get(self.url)
        self.assertContains(response, '3級')
        self.assertNotContains(response, '<td>語順選択問題</td>')
        self.assertNotContains(response, '<i class="fas fa-sort me-2"></i>語順選択問題')

    def test_clear_progress_only_clears_requested_level(self):
        """進捗クリアは指定級のみ削除し、他級とリスニング回答は残さない/残す"""
        self.client.login(username='testuser', password='testpass123')
        q4 = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='grammar_fill',
            question_text='4級',
        )
        q3 = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='3',
            question_type='grammar_fill',
            question_text='3級',
        )
        choice = Choice.objects.create(
            question=q4,
            choice_text='A',
            is_correct=True,
            order=1,
        )
        UserProgress.objects.create(
            user=self.user,
            level='4',
            question_type='grammar_fill',
            total_attempts=1,
            correct_answers=1,
        )
        UserProgress.objects.create(
            user=self.user,
            level='3',
            question_type='grammar_fill',
            total_attempts=2,
            correct_answers=1,
        )
        UserAnswer.objects.create(
            user=self.user,
            question=q4,
            selected_choice=choice,
            is_correct=True,
        )
        UserAnswer.objects.create(
            user=self.user,
            question=q3,
            selected_choice=Choice.objects.create(
                question=q3,
                choice_text='B',
                is_correct=True,
                order=1,
            ),
            is_correct=True,
        )
        listening_q3 = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='Level3 listening',
            image='images/l3.png',
            audio='audio/l3.mp3',
            correct_answer='1',
            explanation='',
            level='3',
        )
        ListeningUserAnswer.objects.create(
            user=self.user,
            question=listening_q3,
            selected_answer='1',
            is_correct=True,
        )

        response = self.client.post(
            reverse('exams:clear_progress'),
            {'level': '3'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            UserProgress.objects.filter(user=self.user, level='3').exists()
        )
        self.assertTrue(
            UserProgress.objects.filter(user=self.user, level='4').exists()
        )
        self.assertFalse(
            UserAnswer.objects.filter(user=self.user, question__level='3').exists()
        )
        self.assertTrue(
            UserAnswer.objects.filter(user=self.user, question__level='4').exists()
        )
        self.assertFalse(
            ListeningUserAnswer.objects.filter(
                user=self.user,
                question__level='3',
            ).exists()
        )

        follow = self.client.get(response.url)
        self.assertContains(follow, '3級の学習進捗をクリアしました')

    def test_clear_progress_rejects_invalid_level(self):
        """不正な級指定では進捗を削除しない"""
        self.client.login(username='testuser', password='testpass123')
        Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='grammar_fill',
            question_text='4級',
        )
        UserProgress.objects.create(
            user=self.user,
            level='4',
            question_type='grammar_fill',
            total_attempts=1,
            correct_answers=1,
        )

        response = self.client.post(
            reverse('exams:clear_progress'),
            {'level': '99'},
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            UserProgress.objects.filter(user=self.user, level='4').exists()
        )


class UserAnswerModelTest(TestCase):
    """UserAnswerモデルのテスト"""
    
    def setUp(self):
        """テストデータの準備"""
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        self.question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='grammar_fill',
            question_text='テスト問題'
        )
        self.choice = Choice.objects.create(
            question=self.question,
            choice_text='選択肢1',
            is_correct=True
        )
        self.user_answer = UserAnswer.objects.create(
            user=self.user,
            question=self.question,
            selected_choice=self.choice,
            is_correct=True,
            answered_at=timezone.now()
        )
    
    def test_user_answer_creation(self):
        """UserAnswerが正しく作成されるかテスト"""
        self.assertEqual(self.user_answer.user, self.user)
        self.assertEqual(self.user_answer.question, self.question)
        self.assertEqual(self.user_answer.selected_choice, self.choice)
        self.assertTrue(self.user_answer.is_correct)
        self.assertIsNotNone(self.user_answer.answered_at)
    
    def test_user_answer_str(self):
        """UserAnswerの__str__メソッドのテスト"""
        self.assertIn('testuser', str(self.user_answer))
        self.assertIn('選択肢1', str(self.user_answer))


class QuestionListViewTest(TestCase):
    """問題一覧ビューのテスト"""
    
    def setUp(self):
        """テストデータの準備"""
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        self.question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='grammar_fill',
            question_text='テスト問題'
        )
    
    def test_question_list_requires_login(self):
        """問題一覧ページがログイン必須かテスト"""
        url = reverse('exams:question_list_by_level', kwargs={'level': '4'})
        response = self.client.get(url)
        # リダイレクトされる
        self.assertEqual(response.status_code, 302)
    
    def test_question_list_with_login(self):
        """ログイン後の問題一覧ページアクセステスト"""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('exams:question_list_by_level', kwargs={'level': '4'})
        response = self.client.get(url + '?type=grammar_fill')
        self.assertEqual(response.status_code, 200)


class ReadingComprehensionBehaviorTest(TestCase):
    """長文読解のフィルターと進捗のテスト"""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='reading_user',
            email='reading@example.com',
            password='testpass123'
        )
        self.client.login(username='reading_user', password='testpass123')

        # progress_view の level 一覧は Question モデル由来のため、最低1件作成しておく
        Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,level='4', question_type='grammar_fill', question_text='dummy')

        self.passage_a = ReadingPassage.objects.create(
            provenance=PROVENANCE_ORIGINAL,level='4', identifier='a', text='本文A')
        self.passage_b = ReadingPassage.objects.create(
            provenance=PROVENANCE_ORIGINAL,level='4', identifier='b', text='本文B')

        self.a_q1 = ReadingQuestion.objects.create(passage=self.passage_a, question_text='A-1', question_number=1)
        self.a_q2 = ReadingQuestion.objects.create(passage=self.passage_a, question_text='A-2', question_number=2)
        self.b_q1 = ReadingQuestion.objects.create(passage=self.passage_b, question_text='B-1', question_number=1)
        self.b_q2 = ReadingQuestion.objects.create(passage=self.passage_b, question_text='B-2', question_number=2)

        self.a_q1_correct = ReadingChoice.objects.create(question=self.a_q1, choice_text='A1正解', is_correct=True, order=1)
        self.a_q2_correct = ReadingChoice.objects.create(question=self.a_q2, choice_text='A2正解', is_correct=True, order=1)
        self.b_q1_correct = ReadingChoice.objects.create(question=self.b_q1, choice_text='B1正解', is_correct=True, order=1)
        self.b_q2_correct = ReadingChoice.objects.create(question=self.b_q2, choice_text='B2正解', is_correct=True, order=1)

        self.a_q1_wrong = ReadingChoice.objects.create(question=self.a_q1, choice_text='A1誤答', is_correct=False, order=2)
        self.a_q2_wrong = ReadingChoice.objects.create(question=self.a_q2, choice_text='A2誤答', is_correct=False, order=2)
        self.b_q1_wrong = ReadingChoice.objects.create(question=self.b_q1, choice_text='B1誤答', is_correct=False, order=2)
        self.b_q2_wrong = ReadingChoice.objects.create(question=self.b_q2, choice_text='B2誤答', is_correct=False, order=2)

    def test_reading_correct_filter_returns_only_all_correct_passages(self):
        ReadingUserAnswer.objects.create(
            user=self.user,
            reading_question=self.a_q1,
            selected_reading_choice=self.a_q1_correct,
            is_correct=True,
            answered_at=timezone.now(),
        )
        ReadingUserAnswer.objects.create(
            user=self.user,
            reading_question=self.a_q2,
            selected_reading_choice=self.a_q2_correct,
            is_correct=True,
            answered_at=timezone.now(),
        )
        ReadingUserAnswer.objects.create(
            user=self.user,
            reading_question=self.b_q1,
            selected_reading_choice=self.b_q1_correct,
            is_correct=True,
            answered_at=timezone.now(),
        )
        ReadingUserAnswer.objects.create(
            user=self.user,
            reading_question=self.b_q2,
            selected_reading_choice=self.b_q2_wrong,
            is_correct=False,
            answered_at=timezone.now(),
        )

        url = reverse('exams:question_list_by_level', kwargs={'level': '4'})
        response = self.client.get(url, {'type': 'reading_comprehension', 'status': 'correct'})

        self.assertEqual(response.status_code, 200)
        passages = response.context['passages']
        self.assertEqual(len(passages), 1)
        self.assertEqual(passages[0]['passage'].id, self.passage_a.id)

    def test_reading_progress_counts_completed_passages(self):
        ReadingUserAnswer.objects.create(
            user=self.user,
            reading_question=self.a_q1,
            selected_reading_choice=self.a_q1_correct,
            is_correct=True,
            answered_at=timezone.now(),
        )
        ReadingUserAnswer.objects.create(
            user=self.user,
            reading_question=self.a_q2,
            selected_reading_choice=self.a_q2_correct,
            is_correct=True,
            answered_at=timezone.now(),
        )
        # 本文Bは未完了（1問のみ回答）
        ReadingUserAnswer.objects.create(
            user=self.user,
            reading_question=self.b_q1,
            selected_reading_choice=self.b_q1_correct,
            is_correct=True,
            answered_at=timezone.now(),
        )

        response = self.client.get(reverse('exams:progress'))
        self.assertEqual(response.status_code, 200)

        reading_progress = response.context['progress_data']['4']['reading_comprehension']
        self.assertEqual(reading_progress['answered_questions'], 1)
        self.assertEqual(reading_progress['total_questions'], 2)


class ListeningIllustrationScoringTest(TestCase):
    """リスニング第1部の採点ロジックのテスト"""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='listening_user',
            email='listening@example.com',
            password='testpass123'
        )
        self.client.login(username='listening_user', password='testpass123')

        self.question = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='Do you have apple juice?',
            image='images/test.png',
            audio='audio/test.mp3',
            correct_answer='1',
            explanation='テスト解説',
            level='4'
        )
        self.choice1 = ListeningChoice.objects.create(
            question=self.question,
            choice_text='Sorry, we only have orange juice.',
            is_correct=True,
            order=1
        )
        self.choice2 = ListeningChoice.objects.create(
            question=self.question,
            choice_text='Yes, I can play soccer.',
            is_correct=False,
            order=2
        )

    def test_submit_answers_scores_by_choice_text_value(self):
        """フォーム値が choice_text の場合でも正しく採点される"""
        response = self.client.post(
            reverse('exams:submit_answers', kwargs={'level': '4'}),
            {
                'question_type': 'listening_illustration',
                'num_questions': '5',
                f'answer_lq_{self.question.id}': self.choice1.choice_text,
            }
        )

        self.assertEqual(response.status_code, 302)
        saved = ListeningUserAnswer.objects.get(user=self.user, question=self.question)
        self.assertEqual(saved.selected_answer, self.choice1.choice_text)
        self.assertTrue(saved.is_correct)

    def test_submit_answers_scores_by_display_index_even_when_order_is_non_sequential(self):
        """表示番号(1,2,3)が送信されても正しく採点される"""
        question = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='Where are you going?',
            image='images/test2.png',
            audio='audio/test2.mp3',
            correct_answer='2',
            explanation='テスト解説2',
            level='4'
        )
        ListeningChoice.objects.create(
            question=question,
            choice_text='To the library.',
            is_correct=False,
            order=10
        )
        ListeningChoice.objects.create(
            question=question,
            choice_text='To the station.',
            is_correct=True,
            order=20
        )
        ListeningChoice.objects.create(
            question=question,
            choice_text='To my school.',
            is_correct=False,
            order=30
        )

        response = self.client.post(
            reverse('exams:submit_answers', kwargs={'level': '4'}),
            {
                'question_type': 'listening_illustration',
                'num_questions': 'all',
                f'answer_lq_{question.id}': '2',
            }
        )

        self.assertEqual(response.status_code, 302)
        saved = ListeningUserAnswer.objects.get(user=self.user, question=question)
        self.assertTrue(saved.is_correct)

    def test_random_submit_replaces_existing_listening_answer(self):
        """ランダム10問で既答のイラスト問題を再提出しても UniqueViolation にならない"""
        ListeningUserAnswer.objects.create(
            user=self.user,
            question=self.question,
            selected_answer=self.choice2.choice_text,
            is_correct=False,
        )

        response = self.client.post(
            reverse('exams:submit_answers', kwargs={'level': '4'}),
            {
                'question_type': 'random',
                'num_questions': '10',
                f'answer_lq_{self.question.id}': self.choice1.choice_text,
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            ListeningUserAnswer.objects.filter(
                user=self.user, question=self.question
            ).count(),
            1,
        )
        saved = ListeningUserAnswer.objects.get(user=self.user, question=self.question)
        self.assertEqual(saved.selected_answer, self.choice1.choice_text)
        self.assertTrue(saved.is_correct)

    def test_random_results_show_listening_illustration_media(self):
        """ランダム結果でイラスト問題の画像・音声・正解が表示される"""
        response = self.client.post(
            reverse('exams:submit_answers', kwargs={'level': '4'}),
            {
                'question_type': 'random',
                'num_questions': '10',
                f'answer_lq_{self.question.id}': self.choice2.choice_text,
            },
        )
        self.assertEqual(response.status_code, 302)

        results = self.client.get(
            reverse('exams:answer_results', kwargs={'level': '4', 'question_type': 'random'})
        )
        self.assertEqual(results.status_code, 200)
        self.assertContains(results, self.question.image)
        self.assertContains(results, self.question.audio)
        self.assertContains(results, '不正解です。')
        self.assertContains(results, '選択肢1')
        self.assertNotContains(results, '正解が見つかりませんでした')
        self.assertContains(results, 'あなたの回答')
        self.assertContains(results, self.choice2.choice_text)

    def test_random_submit_replaces_existing_listening_answer_level5(self):
        """5級ランダムでも既答イラストの再提出で500にならない"""
        level5_question = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='What are you painting?',
            image='images/level5/part1/listening_illustration_image1.png',
            audio='audio/level5/part1/listening_illustration_question1.mp3',
            correct_answer='1',
            level='5',
        )
        correct = ListeningChoice.objects.create(
            question=level5_question,
            choice_text='A picture of a cat.',
            is_correct=True,
            order=1,
        )
        ListeningChoice.objects.create(
            question=level5_question,
            choice_text='Here’s your pencil.',
            is_correct=False,
            order=2,
        )
        ListeningUserAnswer.objects.create(
            user=self.user,
            question=level5_question,
            selected_answer='Here’s your pencil.',
            is_correct=False,
        )

        response = self.client.post(
            reverse('exams:submit_answers', kwargs={'level': '5'}),
            {
                'question_type': 'random',
                'num_questions': '10',
                f'answer_lq_{level5_question.id}': correct.choice_text,
            },
        )

        self.assertEqual(response.status_code, 302)
        saved = ListeningUserAnswer.objects.get(user=self.user, question=level5_question)
        self.assertTrue(saved.is_correct)

    def test_listening_illustration_uses_shared_question_list_template(self):
        """イラスト問題は question_list.html を使い2列レイアウトを維持する（デグレ防止）"""
        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '4'}),
            {
                'type': 'listening_illustration',
                'status': 'unanswered',
                'num_questions': '5',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'exams/question_list.html')
        content = response.content.decode()
        self.assertIn('リスニング第1部: イラスト問題', content)
        self.assertIn('question-list-row', content)
        self.assertIn(f'name="answer_lq_{self.question.id}"', content)
        self.assertNotIn('type="radio" name="question_', content)
        self.assertLess(content.find('for="status"'), content.find('for="num_questions"'))

    def test_pre2_listening_illustration_shows_script_only_on_results(self):
        """準2級第1部は試験中は音声のみ。結果画面に放送文を出す。"""
        script = (
            'M: The guest has not arrived.\n'
            'W: The talk is supposed to start at two.\n'
            'M: Shall I call the teacher?'
        )
        question = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='',
            listening_text=script,
            image='',
            audio='audio/levelpre2/part1/listening_illustration_question12.mp3',
            correct_answer='2',
            explanation='最後は Shall I call the teacher? です。',
            level='pre2',
        )
        for order, correct in ((1, False), (2, True), (3, False)):
            ListeningChoice.objects.create(
                question=question,
                choice_text=str(order),
                is_correct=correct,
                order=order,
            )

        listing = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': 'pre2'}),
            {
                'type': 'listening_illustration',
                'status': 'unanswered',
                'num_questions': '5',
            },
        )
        self.assertEqual(listing.status_code, 200)
        self.assertContains(listing, f'name="answer_lq_{question.id}"')
        self.assertNotContains(listing, 'Shall I call the teacher?')
        self.assertNotContains(listing, 'The guest has not arrived.')

        submitted = self.client.post(
            reverse('exams:submit_answers', kwargs={'level': 'pre2'}),
            {
                'question_type': 'listening_illustration',
                'num_questions': '5',
                f'answer_lq_{question.id}': '2',
            },
        )
        self.assertEqual(submitted.status_code, 302)

        results = self.client.get(
            reverse(
                'exams:answer_results',
                kwargs={'level': 'pre2', 'question_type': 'listening_illustration'},
            )
        )
        self.assertEqual(results.status_code, 200)
        self.assertContains(results, 'The guest has not arrived.')
        self.assertContains(results, 'Shall I call the teacher?')
        self.assertContains(results, '正解です')

    def test_listening_passage_results_do_not_duplicate_broadcast_script(self):
        """文章問題の解答で、放送文が listening_text と question_text に二重でも一回だけ出す。"""
        script = (
            'W: Students who need a new bus pass photo must come to the office '
            'on Tuesday or Thursday. Monday is for lost passes, not for photos.'
        )
        question_only = 'What should a student bring if the old pass was lost?'
        question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='pre2',
            question_type='listening_passage',
            question_number=99,
            listening_text=script,
            question_text=f'{script}\n{question_only}',
            explanation='メモを持っていく。',
            audio_file='audio/levelpre2/part3/listening_passage_question1.mp3',
        )
        correct = Choice.objects.create(
            question=question,
            choice_text='A note from Monday\'s desk.',
            is_correct=True,
            order=1,
        )
        Choice.objects.create(
            question=question,
            choice_text='The old bus pass.',
            is_correct=False,
            order=2,
        )

        submitted = self.client.post(
            reverse('exams:submit_answers', kwargs={'level': 'pre2'}),
            {
                'question_type': 'listening_passage',
                'num_questions': '5',
                f'answer_q_{question.id}': str(correct.id),
            },
        )
        self.assertEqual(submitted.status_code, 302)

        results = self.client.get(
            reverse(
                'exams:answer_results',
                kwargs={'level': 'pre2', 'question_type': 'listening_passage'},
            )
        )
        self.assertEqual(results.status_code, 200)
        content = results.content.decode()
        self.assertEqual(content.count('Students who need a new bus pass photo'), 1)
        self.assertIn(question_only, content)

    def test_listening_illustration_part3_uses_shared_question_list_template(self):
        """5級イラスト一致も question_list.html を使う（デグレ防止）"""
        part3_question = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='Which picture matches?',
            image='images/level5/part1/listening_illustration_image101.png',
            audio='audio/level5/part3/listening_illustration_question101.mp3',
            correct_answer='1',
            level='5',
        )
        ListeningChoice.objects.create(
            question=part3_question,
            choice_text='The teacher is closing the door.',
            is_correct=True,
            order=1,
        )
        ListeningChoice.objects.create(
            question=part3_question,
            choice_text='The teacher is making a door.',
            is_correct=False,
            order=2,
        )

        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '5'}),
            {
                'type': 'listening_illustration_part3',
                'status': 'unanswered',
                'num_questions': '5',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'exams/question_list.html')
        content = response.content.decode()
        self.assertIn('question-list-row', content)
        self.assertIn(f'name="answer_lq_{part3_question.id}"', content)
        self.assertLess(content.find('for="status"'), content.find('for="num_questions"'))

    def test_random_rejects_cross_level_listening_answer(self):
        """4級ランダム提出で5級 ListeningQuestion は保存されない"""
        level5 = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='What time is the big soccer game?',
            image='images/level5/part1/listening_illustration_image21.png',
            audio='audio/level5/part1/listening_illustration_question21.mp3',
            correct_answer='3',
            explanation='放送文：What time is the big soccer game?',
            level='5',
        )
        ListeningChoice.objects.create(
            question=level5, choice_text='1', is_correct=False, order=1
        )
        ListeningChoice.objects.create(
            question=level5, choice_text='2', is_correct=False, order=2
        )
        ListeningChoice.objects.create(
            question=level5, choice_text='3', is_correct=True, order=3
        )

        response = self.client.post(
            reverse('exams:submit_answers', kwargs={'level': '4'}),
            {
                'question_type': 'random',
                'num_questions': '10',
                f'answer_lq_{level5.id}': '3',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(
            ListeningUserAnswer.objects.filter(
                user=self.user, question=level5
            ).exists()
        )

    def test_random_typed_keys_score_question_and_listening_independently(self):
        """型付きキーなら Question / ListeningQuestion を同時提出しても正しく採点する"""
        grammar = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='She () to school.',
            question_type='grammar_fill',
            level='4',
            question_number=9001,
            explanation='goes',
        )
        # 別テーブルでも PK が一致しうる（本番で起きていた誤採点の前提）
        self.assertEqual(grammar.id, self.question.id)
        correct_choice = Choice.objects.create(
            question=grammar, choice_text='goes', is_correct=True, order=1
        )
        Choice.objects.create(
            question=grammar, choice_text='go', is_correct=False, order=2
        )

        response = self.client.post(
            reverse('exams:submit_answers', kwargs={'level': '4'}),
            {
                'question_type': 'random',
                'num_questions': '10',
                f'answer_q_{grammar.id}': str(correct_choice.id),
                f'answer_lq_{self.question.id}': self.choice1.choice_text,
                # 旧形式の裸 id はランダムでは無視（誤採点の温床だった）
                f'answer_{self.question.id}': str(correct_choice.id),
            },
        )
        self.assertEqual(response.status_code, 302)

        grammar_answer = UserAnswer.objects.get(user=self.user, question=grammar)
        self.assertTrue(grammar_answer.is_correct)
        self.assertEqual(grammar_answer.selected_choice_id, correct_choice.id)

        listening_answer = ListeningUserAnswer.objects.get(
            user=self.user, question=self.question
        )
        self.assertTrue(listening_answer.is_correct)
        self.assertEqual(listening_answer.selected_answer, self.choice1.choice_text)

        results = self.client.get(
            reverse(
                'exams:answer_results',
                kwargs={'level': '4', 'question_type': 'random'},
            )
        )
        self.assertEqual(results.status_code, 200)
        self.assertContains(results, '正解です')
        self.assertContains(results, self.choice1.choice_text)
        self.assertNotContains(results, 'What time is the big soccer game?')

    def test_random_quiz_only_includes_selected_level_questions(self):
        """ランダム出題プールは選択級のみ（他級 ListeningQuestion を混ぜない）"""
        from unittest.mock import patch

        ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='level5 only',
            image='images/level5/part1/listening_illustration_image99.png',
            audio='audio/level5/part1/listening_illustration_question99.mp3',
            correct_answer='1',
            level='5',
        )
        unlock = {
            'random': {'is_unlocked': True, 'remaining_categories': []},
            'mock_exam': {'is_unlocked': False, 'remaining_categories': []},
        }
        with patch('exams.views._build_exam_unlock_status', return_value=unlock):
            response = self.client.get(
                reverse('exams:question_list_by_level', kwargs={'level': '4'}),
                {'type': 'random'},
            )
        self.assertEqual(response.status_code, 200)
        for item in response.context['questions']:
            self.assertEqual(str(item['question'].level), '4')
            if item.get('category') == 'listening_illustration':
                self.assertNotIn('level5', item['question'].image or '')
                self.assertNotIn('level5', item['question'].audio or '')

    def test_listening_illustration_unanswered_filter_excludes_answered_questions(self):
        """未回答フィルターで回答済み問題が再出題されない"""
        unanswered_question = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='How is the weather?',
            image='images/test3.png',
            audio='audio/test3.mp3',
            correct_answer='1',
            explanation='テスト解説3',
            level='4'
        )
        ListeningChoice.objects.create(question=unanswered_question, choice_text='Sunny.', is_correct=True, order=1)
        ListeningChoice.objects.create(question=unanswered_question, choice_text='Monday.', is_correct=False, order=2)
        ListeningChoice.objects.create(question=unanswered_question, choice_text='At home.', is_correct=False, order=3)

        ListeningUserAnswer.objects.create(
            user=self.user,
            question=self.question,
            selected_answer=self.choice1.choice_text,
            is_correct=True,
            answered_at=timezone.now(),
        )

        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '4'}),
            {
                'type': 'listening_illustration',
                'status': 'unanswered',
                'num_questions': 'all',
            }
        )

        self.assertEqual(response.status_code, 200)
        displayed_question_ids = [item['question'].id for item in response.context['questions']]
        self.assertNotIn(self.question.id, displayed_question_ids)
        self.assertIn(unanswered_question.id, displayed_question_ids)


class EmptySubmissionTest(TestCase):
    """問題0件のまま回答提出できないことのテスト"""

    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='empty_submit_user',
            email='empty@example.com',
            password='testpass123',
        )
        self.client.login(username='empty_submit_user', password='testpass123')

        self.question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='conversation_fill',
            question_text='A: Hello.\nB: (  )',
            question_number=1,
        )
        self.choice = Choice.objects.create(
            question=self.question,
            choice_text='Hi.',
            is_correct=True,
            order=1,
        )
        UserAnswer.objects.create(
            user=self.user,
            question=self.question,
            selected_choice=self.choice,
            is_correct=True,
            answered_at=timezone.now(),
        )

    def test_unanswered_filter_shows_no_questions_when_all_answered(self):
        response = self.client.get(
            reverse('exams:question_list_by_level', kwargs={'level': '4'}),
            {
                'type': 'conversation_fill',
                'status': 'unanswered',
                'num_questions': '5',
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['questions']), 0)

    def test_submit_without_answers_redirects_to_question_list(self):
        response = self.client.post(
            reverse('exams:submit_answers', kwargs={'level': '4'}),
            {
                'question_type': 'conversation_fill',
                'num_questions': '5',
                'status': 'unanswered',
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn('type=conversation_fill', response.url)
        self.assertNotIn('answer_results', response.url)

    def test_submit_without_answers_does_not_create_session_results(self):
        self.client.post(
            reverse('exams:submit_answers', kwargs={'level': '4'}),
            {
                'question_type': 'conversation_fill',
                'num_questions': '5',
                'status': 'unanswered',
            },
        )
        session = self.client.session
        self.assertNotIn('answered_questions_conversation_fill_4', session)


class FeedbackFormTest(TestCase):
    """フィードバックフォームのバリデーション"""

    def test_content_max_length(self):
        form = FeedbackForm(data={
            'feedback_type': 'bug',
            'title': 'タイトル',
            'content': 'x' * (FEEDBACK_CONTENT_MAX_LENGTH + 1),
            'email': '',
            'website': '',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('content', form.errors)

    def test_honeypot_rejects_submission(self):
        form = FeedbackForm(data={
            'feedback_type': 'bug',
            'title': 'タイトル',
            'content': '内容',
            'email': '',
            'website': 'http://spam.example/',
        })
        self.assertFalse(form.is_valid())
        self.assertIn('website', form.errors)


@override_settings(
    CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}},
)
class FeedbackViewTest(TestCase):
    """フィードバック送信ビュー"""

    def setUp(self):
        cache.clear()
        self.client = Client()
        self.user = User.objects.create_user(username='feedback_user', password='testpass123')
        self.client.login(username='feedback_user', password='testpass123')
        self.url = reverse('exams:feedback_form')
        self.payload = {
            'feedback_type': 'bug',
            'title': 'テスト',
            'content': 'テスト内容',
            'email': '',
            'website': '',
        }

    def test_submit_success(self):
        with patch('exams.views.notify_feedback_created') as mock_notify:
            response = self.client.post(self.url, self.payload)
            feedback = Feedback.objects.get(user=self.user)
            self.assertRedirects(
                response,
                reverse('exams:feedback_detail', args=[feedback.id]),
            )
            self.assertEqual(Feedback.objects.filter(user=self.user).count(), 1)
            mock_notify.assert_called_once()
            self.assertEqual(mock_notify.call_args.kwargs['username'], 'feedback_user')
            self.assertEqual(mock_notify.call_args.kwargs['title'], 'テスト')

    def test_form_lists_only_own_feedback(self):
        own = Feedback.objects.create(
            user=self.user,
            feedback_type='bug',
            title='自分の報告',
            content='自分の内容',
        )
        other = User.objects.create_user(username='other_feedback_user', password='testpass123')
        Feedback.objects.create(
            user=other,
            feedback_type='feature',
            title='他人の要望',
            content='他人の内容',
        )

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '送信履歴')
        self.assertContains(response, 'タップすると、内容と対応状況を確認できます。')
        self.assertContains(
            response,
            'お聞かせください。バグの報告や機能の要望など、どんなことでもお気軽にお送りください。送った内容は運営だけが見ます。',
        )
        self.assertNotContains(response, 'ください。 バグ')
        self.assertContains(response, '自分の報告')
        self.assertContains(response, '受付済み')
        self.assertNotContains(response, '他人の要望')
        self.assertContains(response, reverse('exams:feedback_detail', args=[own.id]))

    def test_detail_shows_own_feedback_and_reply(self):
        feedback = Feedback.objects.create(
            user=self.user,
            feedback_type='improvement',
            title='文字が小さい',
            content='結果画面の文字が小さいです。',
            admin_reply='ご連絡ありがとうございます。表示を直しました。',
            replied_at=timezone.now(),
            is_resolved=True,
        )

        response = self.client.get(reverse('exams:feedback_detail', args=[feedback.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '文字が小さい')
        self.assertContains(response, '結果画面の文字が小さいです。')
        self.assertContains(response, 'ご連絡ありがとうございます。表示を直しました。')
        self.assertContains(response, '対応済み')
        feedback.refresh_from_db()
        self.assertIsNotNone(feedback.reply_read_at)
        self.assertFalse(feedback.has_unread_reply)

    def test_detail_hides_other_users_feedback(self):
        other = User.objects.create_user(username='hidden_feedback_user', password='testpass123')
        feedback = Feedback.objects.create(
            user=other,
            feedback_type='bug',
            title='他人のバグ',
            content='見えてはいけない',
        )

        response = self.client.get(reverse('exams:feedback_detail', args=[feedback.id]))
        self.assertEqual(response.status_code, 404)

    def test_success_url_redirects_to_form(self):
        response = self.client.get(reverse('exams:feedback_success'))
        self.assertRedirects(response, reverse('exams:feedback_form'))

    def test_unauthenticated_detail_redirects_to_login(self):
        feedback = Feedback.objects.create(
            user=self.user,
            feedback_type='other',
            title='ログイン確認',
            content='内容',
        )
        self.client.logout()
        response = self.client.get(reverse('exams:feedback_detail', args=[feedback.id]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('login'), response.url)

    @patch('exams.views.get_client_ip', return_value='127.0.0.1')
    def test_rate_limit_blocks_excess_submissions(self, _mock_ip):
        for _ in range(5):
            response = self.client.post(self.url, self.payload)
            self.assertEqual(response.status_code, 302)

        response = self.client.post(self.url, self.payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Feedback.objects.filter(user=self.user).count(), 5)
        messages = list(response.context['messages'])
        self.assertTrue(any('上限' in str(m) for m in messages))
        self.assertContains(response, 'テスト')


class WritingPromptHtmlFilterTest(TestCase):
    """writing_prompt_html テンプレートフィルター"""

    def test_underline_preserved_and_script_escaped(self):
        from exams.templatetags.custom_filters import writing_prompt_html

        html = writing_prompt_html('A <u>B</u> C <script>x</script>')
        self.assertIn('writing-q-underline', html)
        self.assertIn('>B</span>', html)
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)

    def test_unclosed_u_is_closed(self):
        from exams.templatetags.custom_filters import writing_prompt_html

        html = writing_prompt_html('<u>open')
        compact = html.replace('\n', '')
        self.assertIn('writing-q-underline', compact)
        self.assertIn('>open</span>', compact)

    def test_email_answer_box_is_only_rendered_from_marker(self):
        from exams.templatetags.custom_filters import writing_prompt_html

        plain = writing_prompt_html('Hi, Sam!\nThank you for your e-mail.\n\n\nBest wishes,')
        self.assertEqual(plain.count('writing-email-answer-box'), 1)
        self.assertIn('Best wishes,', plain)

        boxed = writing_prompt_html(
            '[[email-form-start]]\n\n'
            'Hi, Sam!\n'
            'Thank you for your e-mail.\n\n'
            '[[email-answer-box]]\n\n'
            'Best wishes,\n\n'
            '[[email-form-end]]'
        )
        self.assertIn('writing-email-form', boxed)
        self.assertEqual(boxed.count('writing-email-answer-box'), 1)
        self.assertIn('この枠の位置に入ります', boxed)
        self.assertIn('Hi, Sam!', boxed)
        self.assertLess(boxed.find('Hi, Sam!'), boxed.find('この枠の位置に入ります'))
        self.assertLess(boxed.find('この枠の位置に入ります'), boxed.find('Best wishes,'))
        self.assertNotIn('[[email-answer-box]]', boxed)

    def test_grade3_reply_skeleton_gets_one_box_without_marker(self):
        from exams.templatetags.custom_filters import writing_prompt_html

        prompt = (
            'Hi,\n'
            'Thank you for your e-mail.\n'
            'I hear you joined the chess club at school.\n'
            'Your friend,\n'
            'Alex\n\n'
            'Hi, Alex!\n'
            'Thank you for your e-mail.\n\n\n'
            'Best wishes,'
        )
        html = writing_prompt_html(prompt)
        self.assertEqual(html.count('writing-email-answer-box'), 1)
        self.assertLess(html.find('Hi, Alex!'), html.find('この枠の位置に入ります'))
        self.assertLess(html.find('この枠の位置に入ります'), html.find('Best wishes,'))
        self.assertIn('chess club', html)

        opinion = 'QUESTION\nDo you think students should join club activities?'
        self.assertNotIn('writing-email-answer-box', writing_prompt_html(opinion))


class GamificationTest(TestCase):
    """Gamification helper tests."""

    def test_build_session_achievements_perfect_score(self):
        from exams.gamification import build_session_achievements

        unlock_status = {
            'random': {'is_unlocked': False},
            'mock_exam': {'is_unlocked': False, 'remaining_categories': []},
        }
        messages = build_session_achievements(
            user=None,
            level='4',
            question_type='grammar_fill',
            correct_count=5,
            total_count=5,
            unlock_status=unlock_status,
            session_count=5,
        )
        self.assertTrue(any('ぜんぶ正解' in m['text'] for m in messages))
        self.assertLessEqual(len(messages), 3)

    def test_build_session_achievements_speaking_not_scored(self):
        from exams.gamification import ACHIEVEMENT_COPY, build_session_achievements

        unlock_status = {
            'random': {'is_unlocked': False},
            'mock_exam': {
                'is_unlocked': False,
                'remaining_categories': [
                    {
                        'question_type': 'grammar_fill',
                        'display_name': '文法・語彙問題',
                        'remaining_rate': 30,
                    },
                ],
            },
        }
        messages = build_session_achievements(
            user=None,
            level='5',
            question_type='speaking',
            correct_count=5,
            total_count=5,
            unlock_status=unlock_status,
            session_count=5,
        )
        texts = [m['text'] for m in messages]
        self.assertIn(ACHIEVEMENT_COPY['speaking_done'], texts)
        self.assertFalse(any('ぜんぶ正解' in t for t in texts))
        self.assertTrue(any('模擬試験まであと30%' in t for t in texts))

    def test_build_session_achievements_low_score_still_encourages(self):
        from exams.gamification import ACHIEVEMENT_COPY, build_session_achievements

        unlock_status = {
            'random': {'is_unlocked': False},
            'mock_exam': {'is_unlocked': False, 'remaining_categories': []},
        }
        messages = build_session_achievements(
            user=None,
            level='4',
            question_type='grammar_fill',
            correct_count=1,
            total_count=5,
            unlock_status=unlock_status,
            session_count=5,
        )
        self.assertTrue(
            any(ACHIEVEMENT_COPY['score_low'] in m['text'] for m in messages)
        )

    def test_build_session_achievements_unlock_random(self):
        from exams.gamification import build_session_achievements

        unlock_status = {
            'random': {'is_unlocked': True},
            'mock_exam': {'is_unlocked': False, 'remaining_categories': []},
        }
        messages = build_session_achievements(
            user=None,
            level='4',
            question_type='grammar_fill',
            correct_count=2,
            total_count=5,
            unlock_status=unlock_status,
            pre_unlock={'random': False, 'mock_exam': False},
            session_count=5,
        )
        self.assertTrue(any('ランダム10問' in m['text'] for m in messages))
        self.assertTrue(any('長文はランダム10問に含まれません' in m['text'] for m in messages))

    def test_random_scope_description_by_level(self):
        from exams.gamification import random_scope_description, random_unlock_help_text

        self.assertIn('語順', random_scope_description('4'))
        self.assertIn('長文はランダム10問に含まれません', random_scope_description('4'))
        self.assertNotIn('ライティング', random_scope_description('4'))
        self.assertIn('長文・ライティングはランダム10問に含まれません', random_scope_description('3'))
        self.assertNotIn('読解・リスニング', random_unlock_help_text())

    def test_build_adventure_summary(self):
        from exams.gamification import build_adventure_summary

        unlock_status = {
            'random': {
                'is_unlocked': False,
                'ready_count': 1,
                'required_count': 3,
                'required_rate': 20,
            },
            'mock_exam': {
                'is_unlocked': False,
                'required_rate': 80,
                'remaining_categories': [
                    {
                        'display_name': '文法・語彙問題',
                        'remaining_rate': 37,
                        'progress_rate': 43,
                    }
                ],
            },
            'foundation_progress': [
                {'question_type': 'grammar_fill', 'progress_rate': 43},
            ],
        }
        summary = build_adventure_summary(unlock_status)
        self.assertFalse(summary['random_unlocked'])
        self.assertEqual(summary['random_ready_count'], 1)
        self.assertEqual(summary['nearest_remaining']['display_name'], '文法・語彙問題')
        self.assertEqual(len(summary['nearest_remaining_items']), 1)

    def test_build_adventure_summary_nearest_remaining_ties(self):
        from exams.gamification import build_adventure_summary

        unlock_status = {
            'random': {
                'is_unlocked': False,
                'ready_count': 0,
                'required_count': 3,
                'required_rate': 20,
            },
            'mock_exam': {
                'is_unlocked': False,
                'required_rate': 80,
                'remaining_categories': [
                    {
                        'display_name': 'リスニング第1部',
                        'remaining_rate': 5,
                        'progress_rate': 75,
                    },
                    {
                        'display_name': '会話補充問題',
                        'remaining_rate': 30,
                        'progress_rate': 50,
                    },
                    {
                        'display_name': 'リスニング第3部',
                        'remaining_rate': 5,
                        'progress_rate': 75,
                    },
                ],
            },
            'foundation_progress': [
                {'question_type': 'listening_illustration', 'progress_rate': 75},
                {'question_type': 'conversation_fill', 'progress_rate': 50},
                {'question_type': 'listening_passage', 'progress_rate': 75},
            ],
        }
        summary = build_adventure_summary(unlock_status)
        self.assertEqual(len(summary['nearest_remaining_items']), 2)
        names = [item['display_name'] for item in summary['nearest_remaining_items']]
        self.assertIn('リスニング第1部', names)
        self.assertIn('リスニング第3部', names)

    def test_enrich_foundation_progress(self):
        from exams.gamification import enrich_foundation_progress

        enriched = enrich_foundation_progress([
            {'question_type': 'grammar_fill', 'progress_rate': 43, 'display_name': '文法'},
        ])
        self.assertEqual(enriched[0]['remaining_to_mock'], 37)
        self.assertTrue(enriched[0]['meets_random_threshold'])

    def test_enrich_foundation_progress_writing_excluded_from_mock(self):
        from exams.gamification import enrich_foundation_progress

        enriched = enrich_foundation_progress([
            {
                'question_type': 'writing',
                'progress_rate': 0,
                'display_name': 'ライティング',
                'counts_toward_mock': False,
            },
        ])
        self.assertIsNone(enriched[0]['remaining_to_mock'])
        self.assertFalse(enriched[0]['counts_toward_mock'])

    def test_build_daily_missions_includes_daily_goal_and_categories(self):
        from exams.gamification import build_daily_missions

        unlock_status = {
            'mock_exam': {
                'is_unlocked': False,
                'remaining_categories': [
                    {
                        'question_type': 'grammar_fill',
                        'display_name': '文法・語彙問題',
                        'remaining_rate': 80,
                        'progress_rate': 0,
                        'total_questions': 100,
                    },
                    {
                        'question_type': 'conversation_fill',
                        'display_name': '会話補充問題',
                        'remaining_rate': 80,
                        'progress_rate': 0,
                        'total_questions': 50,
                    },
                ],
            },
        }
        foundation_progress_by_type = {
            'grammar_fill': {'question_type': 'grammar_fill', 'display_name': '文法・語彙問題'},
            'conversation_fill': {'question_type': 'conversation_fill', 'display_name': '会話補充問題'},
        }
        missions = build_daily_missions(
            user=None,
            level='4',
            unlock_status=unlock_status,
            foundation_progress_by_type=foundation_progress_by_type,
            daily_goal=3,
        )
        self.assertEqual(missions['daily_goal'], 3)
        self.assertEqual(missions['daily_goal_options'], [3, 5, 10])
        self.assertFalse(missions['all_complete'])
        self.assertEqual(missions['items'][0]['label'], '今日3問解く')
        self.assertEqual(missions['items'][0]['progress_text'], '0/3')
        self.assertEqual(missions['items'][1]['label'], '文法・語彙問題を進めよう')
        self.assertIn('模擬まで', missions['items'][1]['progress_text'])
        self.assertIn('grammar_fill', missions['items'][1]['url'])
        self.assertEqual(missions['items'][2]['label'], '会話補充を3問')
        self.assertEqual(missions['items'][2]['progress_text'], '0/3')

    def test_build_daily_missions_skips_fully_completed_untouched_today(self):
        from exams.gamification import build_daily_missions

        unlock_status = {
            'mock_exam': {
                'is_unlocked': True,
                'remaining_categories': [],
            },
        }
        foundation_progress_by_type = {
            'grammar_fill': {
                'question_type': 'grammar_fill',
                'display_name': '文法・語彙問題',
                'progress_rate': 100,
            },
            'conversation_fill': {
                'question_type': 'conversation_fill',
                'display_name': '会話補充問題',
                'progress_rate': 100,
            },
            'word_order': {
                'question_type': 'word_order',
                'display_name': '語順選択問題',
                'progress_rate': 50,
            },
        }
        missions = build_daily_missions(
            user=None,
            level='4',
            unlock_status=unlock_status,
            foundation_progress_by_type=foundation_progress_by_type,
            daily_goal=5,
        )
        labels = [item['label'] for item in missions['items']]
        self.assertNotIn('会話補充を3問', labels)
        self.assertEqual(missions['items'][-1]['label'], '語順選択を3問')
        self.assertEqual(missions['items'][-1]['kind'], 'untouched_today')

    def test_normalize_daily_mission_goal_defaults_invalid(self):
        from exams.gamification import normalize_daily_mission_goal

        self.assertEqual(normalize_daily_mission_goal(5), 5)
        self.assertEqual(normalize_daily_mission_goal('10'), 10)
        self.assertEqual(normalize_daily_mission_goal(7), 3)
        self.assertEqual(normalize_daily_mission_goal(None), 3)

    def test_record_streak_activity_increments_on_consecutive_day(self):
        from exams.gamification import record_streak_activity

        user = User.objects.create_user(username='streakuser', password='pass')
        yesterday = timezone.localdate() - timedelta(days=1)
        UserStreak.objects.create(
            user=user,
            current_streak=2,
            longest_streak=2,
            last_active_date=yesterday,
        )
        streak, incremented = record_streak_activity(user)
        self.assertTrue(incremented)
        self.assertEqual(streak.current_streak, 3)
        self.assertEqual(streak.last_active_date, timezone.localdate())

        _, incremented_again = record_streak_activity(user)
        self.assertFalse(incremented_again)

    def test_record_streak_activity_uses_weekly_freeze_once(self):
        from exams.gamification import record_streak_activity

        user = User.objects.create_user(username='freezeuser', password='pass')
        two_days_ago = timezone.localdate() - timedelta(days=2)
        UserStreak.objects.create(
            user=user,
            current_streak=5,
            longest_streak=5,
            last_active_date=two_days_ago,
        )
        streak, incremented = record_streak_activity(user)
        self.assertTrue(incremented)
        self.assertEqual(streak.current_streak, 6)
        self.assertIsNotNone(streak.freeze_week_start)

    def test_build_session_achievements_shows_streak_on_first_session_today(self):
        from exams.gamification import build_session_achievements

        unlock_status = {
            'random': {'is_unlocked': False},
            'mock_exam': {'is_unlocked': False, 'remaining_categories': []},
        }
        messages = build_session_achievements(
            user=None,
            level='4',
            question_type='grammar_fill',
            correct_count=2,
            total_count=3,
            unlock_status=unlock_status,
            session_count=3,
            streak_incremented=True,
            streak_count=2,
        )
        self.assertTrue(any('2日連続' in m['text'] for m in messages))

    def test_build_session_achievements_shows_mock_near_when_remaining_within_threshold(self):
        from exams.gamification import build_session_achievements

        unlock_status = {
            'random': {'is_unlocked': False},
            'mock_exam': {
                'is_unlocked': False,
                'remaining_categories': [
                    {
                        'display_name': '文法・語彙問題',
                        'remaining_rate': 55,
                        'progress_rate': 25,
                        'question_type': 'grammar_fill',
                    },
                ],
            },
        }
        messages = build_session_achievements(
            user=None,
            level='4',
            question_type='grammar_fill',
            correct_count=1,
            total_count=5,
            unlock_status=unlock_status,
            session_count=5,
        )
        self.assertTrue(any('模擬試験まであと55%' in m['text'] for m in messages))
        self.assertFalse(any('あと少し' in m['text'] for m in messages))

    def test_build_session_achievements_mock_near_prefers_current_question_type(self):
        from exams.gamification import build_session_achievements

        unlock_status = {
            'random': {'is_unlocked': False},
            'mock_exam': {
                'is_unlocked': False,
                'remaining_categories': [
                    {
                        'display_name': '文法・語彙問題',
                        'remaining_rate': 60,
                        'progress_rate': 20,
                        'question_type': 'grammar_fill',
                    },
                    {
                        'display_name': '会話補充問題',
                        'remaining_rate': 55,
                        'progress_rate': 25,
                        'question_type': 'conversation_fill',
                    },
                ],
            },
        }
        messages = build_session_achievements(
            user=None,
            level='4',
            question_type='grammar_fill',
            correct_count=5,
            total_count=5,
            unlock_status=unlock_status,
            session_count=5,
        )
        mock_messages = [m['text'] for m in messages if '模擬試験まで' in m['text']]
        self.assertEqual(len(mock_messages), 1)
        self.assertIn('文法・語彙問題', mock_messages[0])
        self.assertIn('あと60%', mock_messages[0])
        self.assertNotIn('会話補充問題', mock_messages[0])

    def test_format_mock_remaining_message_tiers(self):
        from exams.gamification import format_mock_remaining_message

        self.assertEqual(
            format_mock_remaining_message(10, '会話補充問題'),
            'あと少し！模擬試験まであと10%（会話補充問題）',
        )
        self.assertEqual(
            format_mock_remaining_message(30, '文法・語彙問題'),
            'この調子！模擬試験まであと30%（文法・語彙問題）',
        )
        self.assertEqual(
            format_mock_remaining_message(70, '会話補充問題'),
            '模擬試験まであと70%（会話補充問題）',
        )

    def test_get_daily_mission_goal_legacy_session_key_for_level_4(self):
        from exams.gamification import get_daily_mission_goal

        class FakeSession(dict):
            modified = False

        session = FakeSession({'daily_mission_goal': 10})
        request = type('R', (), {'session': session})()
        self.assertEqual(get_daily_mission_goal(request, level='4'), 10)
        self.assertEqual(get_daily_mission_goal(request, level='3'), 3)

    def test_build_session_achievements_shows_mission_complete(self):
        from exams.gamification import ACHIEVEMENT_COPY, build_session_achievements

        user = User.objects.create_user(username='missionuser', password='pass')
        question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='4',
            question_type='grammar_fill',
            question_text='Mission test',
        )
        choice = Choice.objects.create(
            question=question,
            choice_text='A',
            is_correct=True,
            order=1,
        )
        now = timezone.now()
        for _ in range(3):
            UserAnswer.objects.create(
                user=user,
                question=question,
                selected_choice=choice,
                is_correct=True,
                answered_at=now,
            )

        unlock_status = {
            'random': {'is_unlocked': False},
            'mock_exam': {'is_unlocked': False, 'remaining_categories': []},
        }
        messages = build_session_achievements(
            user=user,
            level='4',
            question_type='grammar_fill',
            correct_count=1,
            total_count=1,
            unlock_status=unlock_status,
            session_count=1,
            daily_goal=3,
        )
        self.assertTrue(
            any(ACHIEVEMENT_COPY['mission_complete'] in m['text'] for m in messages)
        )

    def test_build_streak_summary_hides_streak_after_long_gap(self):
        from exams.gamification import build_streak_summary

        user = User.objects.create_user(username='gapuser', password='pass')
        UserStreak.objects.create(
            user=user,
            current_streak=8,
            longest_streak=8,
            last_active_date=timezone.localdate() - timedelta(days=4),
        )
        summary = build_streak_summary(user)
        self.assertEqual(summary['current_streak'], 0)
        self.assertIn('スタート', summary['hint'])

    def test_build_streak_summary_hides_streak_during_grace_period(self):
        from exams.gamification import build_streak_summary

        user = User.objects.create_user(username='graceuser', password='pass')
        UserStreak.objects.create(
            user=user,
            current_streak=7,
            longest_streak=7,
            last_active_date=timezone.localdate() - timedelta(days=2),
        )
        summary = build_streak_summary(user)
        self.assertEqual(summary['current_streak'], 0)
        self.assertIn('7日連続をキープ', summary['hint'])
        self.assertFalse(summary['studied_today'])
        self.assertTrue(summary['grace_available'])
        self.assertEqual(summary['grace_notice'], '今週あと1回、連続をキープできます')
        self.assertIn('お休み', summary['rule_tooltip'])

    def test_build_streak_summary_grace_unavailable_after_weekly_use(self):
        from exams.gamification import build_streak_summary, _week_start

        user = User.objects.create_user(username='usedgrace', password='pass')
        today = timezone.localdate()
        UserStreak.objects.create(
            user=user,
            current_streak=5,
            longest_streak=5,
            last_active_date=today - timedelta(days=2),
            freeze_week_start=_week_start(today),
        )
        summary = build_streak_summary(user)
        self.assertFalse(summary['grace_available'])
        self.assertIsNone(summary['grace_notice'])
        self.assertIn('スタート', summary['hint'])

    def test_award_new_badges_grants_first_reading_once(self):
        from exams.gamification import award_new_badges

        user = User.objects.create_user(username='badgeuser', password='pass')
        earned = award_new_badges(user, question_type='reading_comprehension')
        self.assertEqual(len(earned), 1)
        self.assertEqual(earned[0]['id'], 'first_reading')
        self.assertFalse(
            award_new_badges(user, question_type='reading_comprehension')
        )

    def test_build_badge_collection_marks_earned_badges(self):
        from exams.gamification import build_badge_collection

        user = User.objects.create_user(username='collectionuser', password='pass')
        UserBadge.objects.create(user=user, badge_id='total_50')
        collection = build_badge_collection(user)
        self.assertEqual(collection['earned_count'], 1)
        earned_item = next(item for item in collection['items'] if item['id'] == 'total_50')
        self.assertTrue(earned_item['earned'])

    def test_build_badge_collection_excludes_writing_for_level_4(self):
        from exams.gamification import BADGE_DEFINITIONS, build_badge_collection

        user = User.objects.create_user(username='badgeleveluser', password='pass')
        collection = build_badge_collection(user, level='4')
        badge_ids = [item['id'] for item in collection['items']]
        self.assertNotIn('first_writing', badge_ids)
        self.assertEqual(collection['total_count'], len(BADGE_DEFINITIONS) - 1)

    def test_build_badge_collection_includes_writing_for_level_3(self):
        from exams.gamification import build_badge_collection

        user = User.objects.create_user(username='badgelevel3user', password='pass')
        collection = build_badge_collection(user, level='3')
        badge_ids = [item['id'] for item in collection['items']]
        self.assertIn('first_writing', badge_ids)


class WritingFeedbackTests(TestCase):
    """Phase-1 writing self-check (exams/writing_feedback.py)."""

    def test_parse_rubric_email_reply(self):
        from exams.writing_feedback import parse_writing_rubric

        text = (
            'James の 2 つの質問（下線部）に答えること。\n'
            '●語数の目安は 15～25 語です。'
        )
        rubric = parse_writing_rubric(text)
        self.assertEqual(rubric['kind'], 'email_reply')
        self.assertEqual(rubric['word_min'], 15)
        self.assertEqual(rubric['word_max'], 25)
        self.assertTrue(rubric['count_body_only'])

    def test_parse_rubric_opinion(self):
        from exams.writing_feedback import parse_writing_rubric

        text = '2 つの英文で書きなさい。語数の目安は 25～35語。'
        rubric = parse_writing_rubric(text)
        self.assertEqual(rubric['kind'], 'opinion')
        self.assertEqual(rubric['sentence_min'], 2)

    def test_extract_email_body_excludes_greeting(self):
        from exams.writing_feedback import count_english_words, extract_email_body

        text = (
            'Hi, James!\n'
            'Thank you for your e-mail.\n\n'
            'I planted the potatoes this March. I am growing about twenty carrots.\n\n'
            'Best wishes,\n'
        )
        body = extract_email_body(text)
        self.assertIn('planted', body)
        self.assertNotIn('Hi', body.split()[0])
        self.assertEqual(count_english_words(body), 12)

    def test_analyze_email_reply_word_count_ok(self):
        from exams.writing_feedback import analyze_writing_response

        rubric = {
            'kind': 'email_reply',
            'word_min': 15,
            'word_max': 25,
            'count_body_only': True,
        }
        text = (
            'Hi, James!\n'
            'Thank you for your e-mail.\n\n'
            'I planted them last March. I am growing about twenty carrots in my garden now.\n\n'
            'Best wishes,\n'
        )
        result = analyze_writing_response(text, rubric)
        messages = [item['message'] for item in result['items']]
        self.assertTrue(any('語数:' in msg and '✅' not in msg for msg in messages))
        self.assertTrue(any(item['level'] == 'ok' and '語数:' in item['message'] for item in result['items']))

    def test_analyze_opinion_warns_short_sentences(self):
        from exams.writing_feedback import analyze_writing_response

        rubric = {
            'kind': 'opinion',
            'word_min': 25,
            'word_max': 35,
            'sentence_min': 2,
            'sentence_max': 3,
            'count_body_only': False,
        }
        text = 'English is more interesting for me because I like reading books.'
        result = analyze_writing_response(text, rubric)
        self.assertTrue(
            any(item['level'] == 'warn' and '文数' in item['message'] for item in result['items'])
        )

    def test_analyze_opinion_ok_on_three_sentences(self):
        from exams.writing_feedback import analyze_writing_response

        rubric = {
            'kind': 'opinion',
            'word_min': 25,
            'word_max': 35,
            'sentence_min': 2,
            'sentence_max': 3,
            'count_body_only': False,
        }
        text = (
            'English is more interesting for me. '
            'First, I enjoy learning new words. '
            'Second, I can talk with people from other countries.'
        )
        result = analyze_writing_response(text, rubric)
        sentence_items = [
            item for item in result['items']
            if item['message'].startswith('文数:')
        ]
        self.assertEqual(len(sentence_items), 1)
        self.assertEqual(sentence_items[0]['level'], 'ok')

    def test_analyze_opinion_info_on_four_sentences(self):
        from exams.writing_feedback import analyze_writing_response

        rubric = {
            'kind': 'opinion',
            'word_min': 25,
            'word_max': 35,
            'sentence_min': 2,
            'sentence_max': 3,
            'count_body_only': False,
        }
        text = (
            'English is more interesting for me. '
            'I have two reasons. '
            'First, I enjoy learning new words. '
            'Second, I can communicate with people from different countries.'
        )
        result = analyze_writing_response(text, rubric)
        sentence_items = [
            item for item in result['items']
            if item['message'].startswith('文数:')
        ]
        self.assertEqual(len(sentence_items), 1)
        self.assertEqual(sentence_items[0]['level'], 'info')

    def test_analyze_opinion_info_on_five_sentences(self):
        from exams.writing_feedback import analyze_writing_response

        rubric = {
            'kind': 'opinion',
            'word_min': 50,
            'word_max': 60,
            'sentence_min': 2,
            'sentence_max': 3,
            'count_body_only': False,
        }
        text = (
            'I think every school should keep a small garden. '
            'First, students can learn how food grows. '
            'They see that plants need water. '
            'Second, a garden gives classes a quiet job. '
            'A short weeding time is enough.'
        )
        result = analyze_writing_response(text, rubric)
        sentence_items = [
            item for item in result['items']
            if item['message'].startswith('文数:')
        ]
        self.assertEqual(len(sentence_items), 1)
        self.assertEqual(sentence_items[0]['level'], 'info')

    def test_analyze_opinion_warns_on_six_sentences(self):
        from exams.writing_feedback import analyze_writing_response

        rubric = {
            'kind': 'opinion',
            'word_min': 50,
            'word_max': 60,
            'sentence_min': 2,
            'sentence_max': 3,
            'count_body_only': False,
        }
        text = (
            'I think every school should keep a small garden. '
            'I have two reasons. '
            'First, students can learn how food grows. '
            'They see that plants need water. '
            'Second, a garden gives classes a quiet job. '
            'A short weeding time is enough.'
        )
        result = analyze_writing_response(text, rubric)
        self.assertTrue(
            any(item['level'] == 'warn' and '文数' in item['message'] for item in result['items'])
        )

    def test_parse_opinion_sentence_max_is_three(self):
        from exams.writing_feedback import parse_writing_rubric

        text = (
            '次の QUESTION について、あなたの意見とその理由を2つ英文で書きなさい。\n'
            '●語数の目安は50～60語です。\n'
            'QUESTION\nDo you think every school should keep a small garden?'
        )
        rubric = parse_writing_rubric(text)
        self.assertEqual(rubric['kind'], 'opinion')
        self.assertEqual(rubric['sentence_min'], 2)
        self.assertEqual(rubric['sentence_max'], 3)

    def test_build_exam_unlock_excludes_writing_from_mock_level3(self):
        from exams.models import Question
        from exams.views import _build_exam_unlock_status

        Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            question_text='2 つの英文で書きなさい。語数の目安は 25～35語。',
            level='3',
            question_type='writing',
            question_number=99,
        )
        unlock_status = _build_exam_unlock_status(user=None, level='3')
        writing = next(
            item for item in unlock_status['foundation_progress']
            if item['question_type'] == 'writing'
        )
        self.assertFalse(writing['counts_toward_mock'])
        remaining_types = {
            item['question_type']
            for item in unlock_status['mock_exam']['remaining_categories']
        }
        self.assertNotIn('writing', remaining_types)

    def test_get_writing_rubric_falls_back_to_question_text(self):
        from exams.models import Question
        from exams.writing_feedback import get_writing_rubric

        question = Question(
            question_text='2 つの英文で書きなさい。語数の目安は 25～35語。',
            question_type='writing',
            level='3',
        )
        rubric = get_writing_rubric(question)
        self.assertEqual(rubric['kind'], 'opinion')


class StudyPointSummaryTest(TestCase):
    """「今回のまとめ」の is_correct 表示（採点あり/なし）"""

    def setUp(self):
        self.study_points = {
            'category': 'ライティング',
            'title': 'should の意見はメリットを理由にする',
            'keys': ['I think students should 〜.'],
        }

    def test_build_study_point_summary_preserves_none_for_ungraded(self):
        from exams.views import _build_study_point_summary

        question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='3',
            question_type='writing',
            question_text='Write your opinion.',
            study_points=self.study_points,
        )
        context = {
            'answers_with_questions': [
                {'question': question, 'is_correct': None},
            ],
        }
        summary = _build_study_point_summary(context)
        self.assertEqual(len(summary), 1)
        self.assertIsNone(summary[0]['is_correct'])
        self.assertFalse(any(item['is_correct'] is not None for item in summary))

    def test_build_study_point_summary_keeps_false_for_wrong_answers(self):
        from exams.views import _build_study_point_summary

        question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='3',
            question_type='grammar_fill',
            question_text='Fill in the blank.',
            study_points={
                'category': '文法',
                'title': 'テスト',
                'keys': [],
            },
        )
        context = {
            'answers_with_questions': [
                {'question': question, 'is_correct': False},
            ],
        }
        summary = _build_study_point_summary(context)
        self.assertEqual(len(summary), 1)
        self.assertIs(summary[0]['is_correct'], False)

    def test_build_study_point_summary_keeps_true_for_correct_answers(self):
        from exams.views import _build_study_point_summary

        question = Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='3',
            question_type='grammar_fill',
            question_text='Fill in the blank.',
            study_points={
                'category': '文法',
                'title': 'テスト',
                'keys': [],
            },
        )
        context = {
            'answers_with_questions': [
                {'question': question, 'is_correct': True},
            ],
        }
        summary = _build_study_point_summary(context)
        self.assertEqual(len(summary), 1)
        self.assertIs(summary[0]['is_correct'], True)


class ListeningStudyPointSyncTest(TestCase):
    def test_update_listening_conversation_syncs_study_points(self):
        from questions.explanation_sync import update_listening_conversation

        block = """No.1:
W: Hi.
Question No.1:
Where?

1. A
2. B
3. C
4. D

【正解1】
1. A

【解説1】
説明です。

【ポイント1】
種別: リスニング
見出し: Where 〜? は場所
・at / in / to
・時間は場所ではない
"""
        Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='3',
            question_type='listening_conversation',
            question_number=1,
            question_text='Where?',
            explanation='old',
        )
        with patch('questions.explanation_sync._read_file', return_value=block):
            updated = update_listening_conversation(
                '3', False, log=lambda m: None, warn=lambda m: None, original=True
            )
        self.assertEqual(updated, 1)
        q = Question.objects.get(question_type='listening_conversation', question_number=1)
        self.assertEqual(q.study_points['category'], 'リスニング')
        self.assertEqual(q.study_points['title'], 'Where 〜? は場所')

    def test_listening_question_study_point_badge_class(self):
        from questions.models import ListeningQuestion

        lq = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='3',
            question_text='',
            image='images/level3/part1/listening_illustration_image1.png',
            audio='audio/level3/part1/listening_illustration_question1.mp3',
            correct_answer='1',
            study_points={'category': 'リスニング', 'title': 'test', 'keys': []},
        )
        self.assertEqual(lq.study_point_badge_class(), 'bg-danger')


class ListeningStudyPointSyncTest(TestCase):
    def test_update_listening_conversation_syncs_study_points(self):
        from questions.explanation_sync import update_listening_conversation

        block = """No.1:
W: Hi.
Question No.1:
Where?

1. A
2. B
3. C
4. D

【正解1】
1. A

【解説1】
説明です。

【ポイント1】
種別: リスニング
見出し: Where 〜? は場所
・at / in / to
・時間は場所ではない
"""
        Question.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='3',
            question_type='listening_conversation',
            question_number=1,
            question_text='Where?',
            explanation='old',
        )
        with patch('questions.explanation_sync._read_file', return_value=block):
            updated = update_listening_conversation(
                '3', False, log=lambda m: None, warn=lambda m: None, original=True
            )
        self.assertEqual(updated, 1)
        q = Question.objects.get(question_type='listening_conversation', question_number=1)
        self.assertEqual(q.study_points['category'], 'リスニング')
        self.assertEqual(q.study_points['title'], 'Where 〜? は場所')

    def test_listening_question_study_point_badge_class(self):
        from questions.models import ListeningQuestion

        lq = ListeningQuestion.objects.create(
            provenance=PROVENANCE_ORIGINAL,
            level='3',
            question_text='',
            image='images/level3/part1/listening_illustration_image1.png',
            audio='audio/level3/part1/listening_illustration_question1.mp3',
            correct_answer='1',
            study_points={'category': 'リスニング', 'title': 'test', 'keys': []},
        )
        self.assertEqual(lq.study_point_badge_class(), 'bg-danger')
