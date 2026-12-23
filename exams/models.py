from django.db import models
from accounts.models import CustomUser
from django.contrib.auth.models import User
from django.utils import timezone
from django.conf import settings

from exams.provenance import (
    PROVENANCE_BLOCKED,
    PROVENANCE_CHOICES,
    PROVENANCE_ORIGINAL,
    ProvenanceManager,
)

class Exam(models.Model):
    """試験モデル"""
    title = models.CharField(max_length=200, verbose_name='試験タイトル')
    description = models.TextField(blank=True, verbose_name='説明')
    exam_type = models.CharField(max_length=50, choices=[
        ('regular', '通常問題'),
        ('listening', 'リスニング問題'),
    ], default='regular')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title

    class Meta:
        ordering = ['-created_at']

class Question(models.Model):
    LEVELS = [
        ('5', 'Grade 5'),
        ('4', 'Grade 4'),
        ('3', 'Grade 3'),
        ('pre2', 'Pre-Grade 2'),
        ('2', 'Grade 2'),
        ('1', 'Grade 1'),
        ('pre1', 'Pre-Grade 1'),
    ]
    QUESTION_TYPES = [
        ('grammar_fill', '文法・語彙問題'),
        ('conversation_fill', '会話補充問題'),
        ('word_order', '語順選択問題'),
        ('reading_comprehension', '長文読解問題'),
        ('writing', 'ライティング問題'),
        ('speaking', 'スピーキング問題'),
        ('listening_conversation', 'リスニング第2部: 会話問題'),
        ('listening_illustration', 'リスニング第1部: イラスト問題'),
        ('listening_passage', 'リスニング第3部: 文章問題'),
    ]
    
    level = models.CharField(max_length=10, choices=LEVELS)
    question_type = models.CharField(max_length=50, choices=QUESTION_TYPES)
    question_text = models.TextField()
    listening_text = models.TextField(blank=True, null=True, help_text="リスニング問題の音声内容")
    explanation = models.TextField(blank=True, default='')
    writing_rubric = models.JSONField(
        null=True,
        blank=True,
        help_text='ライティング自己チェック用ルーブリック（登録時に問題文から抽出）',
    )
    speaking_data = models.JSONField(
        null=True,
        blank=True,
        help_text='スピーキング用（title / passage / questions）',
    )
    study_points = models.JSONField(
        null=True,
        blank=True,
        help_text='学習ポイント（category / title / keys のdict）。ノート・振り返り用',
    )
    passage = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, related_name='related_questions')
    identifier = models.CharField(max_length=10, blank=True, help_text='本文の識別子（a, bなど）または問題の識別子（a1, b1など）')
    audio_file = models.CharField(max_length=255, blank=True)  # 音声ファイルのパス
    image_file = models.CharField(max_length=255, blank=True)  # 画像ファイルのパス
    question_number = models.IntegerField(default=1)  # 問題番号
    provenance = models.CharField(
        max_length=20,
        choices=PROVENANCE_CHOICES,
        default=PROVENANCE_BLOCKED,
        db_index=True,
        help_text='公開は original のみ。既定は blocked（明示した新規自作だけ original）',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    image = models.ImageField(upload_to='question_images/', null=True, blank=True)

    objects = ProvenanceManager()

    def __str__(self):
        return f"{self.get_question_type_display()} - {self.get_level_display()}"

    def get_question_type_display(self):
        return dict(self.QUESTION_TYPES).get(self.question_type, self.question_type)

    def get_level_display(self):
        return dict(self.LEVELS).get(self.level, self.level)

    STUDY_POINT_BADGE_CLASSES = {
        '単語': 'bg-success',
        '熟語': 'bg-info text-dark',
        '文法': 'bg-primary',
        '会話': 'bg-secondary',
        '読解': 'bg-dark',
        'リスニング': 'bg-danger',
        'ライティング': 'bg-warning text-dark',
    }

    def study_point_badge_class(self):
        category = (self.study_points or {}).get('category', '')
        return self.STUDY_POINT_BADGE_CLASSES.get(category, 'bg-secondary')

    def resolved_audio_file(self):
        """静的ファイル用の相対パス。DB の audio_file が空のときは問題種別・番号から既定パスを返す。"""
        stored = (self.audio_file or '').strip()
        if stored:
            return stored
        qn = self.question_number
        if qn < 1:
            return ''
        from questions.level_paths import db_audio_path, listening_illustration_audio_part

        if self.question_type == 'listening_conversation':
            return db_audio_path(
                self.level, 'part2', f'listening_conversation_question{qn}.mp3'
            )
        if self.question_type == 'listening_passage':
            return db_audio_path(
                self.level, 'part3', f'listening_passage_question{qn}.mp3'
            )
        if self.question_type == 'listening_illustration':
            part = listening_illustration_audio_part(self.level, qn)
            return db_audio_path(
                self.level, part, f'listening_illustration_question{qn}.mp3'
            )
        return ''

class Choice(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name='choices')
    choice_text = models.CharField(max_length=200, verbose_name='選択肢')
    is_correct = models.BooleanField(default=False, verbose_name='正解')
    order = models.IntegerField(default=0, verbose_name='表示順')

    def __str__(self):
        return f"{self.question.question_text[:30]}... - {self.choice_text}"

class UserAnswer(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    selected_choice = models.ForeignKey(Choice, on_delete=models.CASCADE)
    is_correct = models.BooleanField()
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-answered_at']

    def __str__(self):
        return f"{self.user.username} - {self.question} - {self.selected_choice}"


class WritingUserAnswer(models.Model):
    """ライティング（自由英作文）の提出文。採点はせず参考解答と照らし合わせて自己学習。"""

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    response_text = models.TextField()
    feedback_json = models.JSONField(
        null=True,
        blank=True,
        help_text='Phase-1 自己チェック結果（語数・文数など）',
    )
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-answered_at']

    def __str__(self):
        return f"{self.user.username} - writing Q{self.question_id}"


class SpeakingUserAnswer(models.Model):
    """スピーキング練習の記録。採点はせず、参考解答と見比べる自己学習。"""

    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    question = models.ForeignKey(Question, on_delete=models.CASCADE)
    response_json = models.JSONField(
        null=True,
        blank=True,
        help_text='任意のテキスト回答 {"q1": "...", "q2": "...", "q3": "..."}',
    )
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-answered_at']

    def __str__(self):
        return f"{self.user.username} - speaking Q{self.question_id}"

class ReadingUserAnswer(models.Model):
    user = models.ForeignKey(CustomUser, on_delete=models.CASCADE)
    reading_question = models.ForeignKey('questions.ReadingQuestion', on_delete=models.CASCADE)
    selected_reading_choice = models.ForeignKey('questions.ReadingChoice', on_delete=models.CASCADE)
    is_correct = models.BooleanField()
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-answered_at']

    def __str__(self):
        return f"{self.user.username} - {self.reading_question} - {self.selected_reading_choice}"

class UserProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    level = models.CharField(max_length=10)  # IntegerFieldからCharFieldに変更
    question_type = models.CharField(max_length=50)
    total_attempts = models.IntegerField(default=0)
    correct_answers = models.IntegerField(default=0)
    last_attempted = models.DateTimeField(default=timezone.now)
    
    class Meta:
        unique_together = ('user', 'level', 'question_type')
    
    @property
    def accuracy_rate(self):
        if self.total_attempts == 0:
            return 0
        return round((self.correct_answers / self.total_attempts) * 100, 1)
    
    def update_progress(self, is_correct):
        self.total_attempts += 1
        if is_correct:
            self.correct_answers += 1
        self.last_attempted = timezone.now()
        self.save()

class DailyProgress(models.Model):
    """日々の学習進捗を記録するモデル"""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField(default=timezone.now)
    level = models.CharField(max_length=10)  # IntegerFieldからCharFieldに変更
    question_type = models.CharField(max_length=50)
    questions_attempted = models.IntegerField(default=0)
    correct_answers = models.IntegerField(default=0)
    
    class Meta:
        unique_together = ('user', 'date', 'level', 'question_type')
        ordering = ['-date']
    
    def __str__(self):
        return f"{self.user.username} - {self.date} - {self.question_type} - {self.questions_attempted}問"
    
    @property
    def accuracy_rate(self):
        if self.questions_attempted == 0:
            return 0
        return round((self.correct_answers / self.questions_attempted) * 100, 1)

class UserStreak(models.Model):
    """連続学習日数（やさしいストリーク）。"""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='streak',
    )
    current_streak = models.PositiveIntegerField(default=0)
    longest_streak = models.PositiveIntegerField(default=0)
    last_active_date = models.DateField(null=True, blank=True)
    freeze_week_start = models.DateField(
        null=True,
        blank=True,
        help_text='ストリーク維持チャンスを使った週（月曜始まり）',
    )

    def __str__(self):
        return f'{self.user.username} streak={self.current_streak}'


class UserBadge(models.Model):
    """行動ベースの獲得バッジ。"""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    badge_id = models.CharField(max_length=50)
    earned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'badge_id')
        ordering = ['earned_at']

    def __str__(self):
        return f'{self.user.username} - {self.badge_id}'


class Feedback(models.Model):
    """ユーザーからのフィードバックを保存するモデル"""
    FEEDBACK_TYPES = [
        ('bug', 'バグ報告'),
        ('feature', '機能要望'),
        ('improvement', '改善提案'),
        ('other', 'その他'),
    ]
    
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    feedback_type = models.CharField(max_length=20, choices=FEEDBACK_TYPES, verbose_name='フィードバック種別')
    title = models.CharField(max_length=200, verbose_name='タイトル')
    content = models.TextField(verbose_name='内容', max_length=5000)
    email = models.EmailField(verbose_name='メールアドレス', null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='作成日時')
    is_resolved = models.BooleanField(default=False, verbose_name='解決済み')
    admin_reply = models.TextField(verbose_name='運営からの返信', blank=True, max_length=5000)
    replied_at = models.DateTimeField(verbose_name='返信日時', null=True, blank=True)
    reply_read_at = models.DateTimeField(verbose_name='返信既読日時', null=True, blank=True)
    
    class Meta:
        verbose_name = 'フィードバック'
        verbose_name_plural = 'フィードバック'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.get_feedback_type_display()} - {self.title}"

    @property
    def status_label(self):
        return '対応済み' if self.is_resolved else '受付済み'

    @property
    def has_admin_reply(self):
        return bool((self.admin_reply or '').strip())

    @property
    def has_unread_reply(self):
        if not self.has_admin_reply or not self.replied_at:
            return False
        if self.reply_read_at is None:
            return True
        return self.reply_read_at < self.replied_at
