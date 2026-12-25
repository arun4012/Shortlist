import { DatePipe } from '@angular/common';
import {
  Component,
  ElementRef,
  OnInit,
  computed,
  inject,
  input,
  signal,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { MatCardModule } from '@angular/material/card';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatExpansionModule } from '@angular/material/expansion';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';

import {
  AnalysisResultSummary,
  CriterionFeedback,
  InterviewEvaluationOutput,
  InterviewSessionRead,
  InterviewSessionSummary,
  QuestionCategory,
  ResumeRead,
} from '../../../core/models/analyzer.model';
import { JobApplication } from '../../../core/models/job-application.model';
import { AnalyzerApiService } from '../../../core/services/analyzer-api.service';
import { extractApiErrorMessage } from '../../../core/services/api-error.util';
import { FeedbackBanner } from '../../../shared/feedback-banner/feedback-banner';
import { normalizeUtcTimestamp } from '../../../shared/job-validators';
import {
  formatEnumLabel,
  getScoreBadgeClass,
  safeScrollIntoView,
} from '../../../shared/status-badge.util';

interface CriterionRow {
  label: string;
  data: CriterionFeedback;
}

const ALL_CATEGORIES: ReadonlyArray<{ value: QuestionCategory; label: string }> = [
  { value: 'technical', label: 'Technical' },
  { value: 'behavioural', label: 'Behavioural' },
  { value: 'scenario', label: 'Scenario' },
  { value: 'skill_gap', label: 'Skill gap' },
];

@Component({
  selector: 'app-interview-prep-panel',
  imports: [
    DatePipe,
    FormsModule,
    MatButtonModule,
    MatButtonToggleModule,
    MatCardModule,
    MatCheckboxModule,
    MatExpansionModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    MatSelectModule,
    FeedbackBanner,
  ],
  templateUrl: './interview-prep-panel.html',
  styleUrl: './interview-prep-panel.scss',
})
export class InterviewPrepPanel implements OnInit {
  private readonly analyzerApi = inject(AnalyzerApiService);
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);

  readonly resumes = input<ResumeRead[]>([]);
  readonly jobs = input<JobApplication[]>([]);
  readonly jobsTotal = input(0);
  readonly analysisHistory = input<AnalysisResultSummary[]>([]);

  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;
  protected readonly formatEnumLabel = formatEnumLabel;
  protected readonly getScoreBadgeClass = getScoreBadgeClass;
  protected readonly allCategories = ALL_CATEGORIES;

  protected readonly jdSourceMode = signal<'saved' | 'paste'>('saved');
  protected readonly selectedJobId = signal<number | null>(null);
  protected readonly pastedJd = signal('');
  protected readonly selectedResumeId = signal<number | null>(null);
  protected readonly selectedAnalysisId = signal<number | null>(null);
  protected readonly questionCount = signal(6);
  protected readonly selectedCategories = signal<Set<QuestionCategory>>(
    new Set(['technical', 'behavioural', 'scenario', 'skill_gap']),
  );

  protected readonly sessions = signal<InterviewSessionSummary[]>([]);
  protected readonly activeSession = signal<InterviewSessionRead | null>(null);
  protected readonly draftAnswers = signal<Record<number, string>>({});
  protected readonly evaluatingIds = signal<Set<number>>(new Set());
  protected readonly questionErrors = signal<Record<number, string>>({});
  protected readonly loading = signal(false);
  protected readonly generating = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly statusMessage = signal<string | null>(null);

  protected readonly jobsById = computed(() => {
    const map = new Map<number, JobApplication>();
    for (const job of this.jobs()) {
      map.set(job.id, job);
    }
    return map;
  });

  protected readonly questionCountInvalid = computed(() => {
    const n = Number(this.questionCount());
    return !Number.isInteger(n) || n < 1 || n > 12;
  });

  protected readonly generateHint = computed(() => {
    if (this.generating()) {
      return null;
    }
    if (this.jdSourceMode() === 'saved' && this.selectedJobId() === null) {
      return 'Select a saved application or switch to Paste JD.';
    }
    if (this.jdSourceMode() === 'paste' && !this.pastedJd().trim()) {
      return 'Paste a job description to generate questions.';
    }
    if (this.selectedCategories().size === 0) {
      return 'Choose at least one question category.';
    }
    if (this.questionCountInvalid()) {
      return 'Enter a whole number between 1 and 12.';
    }
    return null;
  });

  ngOnInit(): void {
    this.loadSessions();
  }

  public loadSessions(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.analyzerApi.listInterviewSessions().subscribe({
      next: (list) => {
        this.sessions.set(list);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to load interview sessions.'));
        this.loading.set(false);
      },
    });
  }

  protected getJobLabel(jobId: number | null): string | null {
    if (jobId === null) {
      return null;
    }
    const job = this.jobsById().get(jobId);
    return job ? `${job.job_title} — ${job.company}` : null;
  }

  protected toggleCategory(category: QuestionCategory, checked: boolean): void {
    this.selectedCategories.update((current) => {
      const next = new Set(current);
      if (checked) {
        next.add(category);
      } else {
        next.delete(category);
      }
      return next;
    });
  }

  protected canGenerate(): boolean {
    if (this.generating() || this.selectedCategories().size === 0 || this.questionCountInvalid()) {
      return false;
    }
    return this.jdSourceMode() === 'saved'
      ? this.selectedJobId() !== null
      : this.pastedJd().trim().length > 0;
  }

  protected generateQuestions(): void {
    if (!this.canGenerate()) {
      this.errorMessage.set('Select a job source, at least one category, and 1–12 questions.');
      return;
    }
    this.generating.set(true);
    this.errorMessage.set(null);
    this.statusMessage.set(null);

    const basePayload =
      this.jdSourceMode() === 'saved'
        ? { job_application_id: this.selectedJobId() }
        : { job_description: this.pastedJd().trim() };

    this.analyzerApi
      .generateInterviewQuestions({
        ...basePayload,
        resume_id: this.selectedResumeId(),
        analysis_result_id: this.selectedAnalysisId(),
        categories: Array.from(this.selectedCategories()),
        question_count: Number(this.questionCount()),
      })
      .subscribe({
        next: (session) => {
          this.activeSession.set(session);
          this.sessions.update((list) => [
            {
              id: session.id,
              job_application_id: session.job_application_id,
              session_type: session.session_type,
              question_count: session.questions.length,
              created_at: session.created_at,
            },
            ...list,
          ]);
          this.statusMessage.set(
            `Generated ${session.questions.length} practice questions in Session #${session.id}.`,
          );
          this.generating.set(false);
          this.scrollToSession();
        },
        error: (err: unknown) => {
          this.errorMessage.set(
            this.resolveError(err, 'Failed to generate interview questions.'),
          );
          this.generating.set(false);
        },
      });
  }

  protected openSession(sessionId: number): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.analyzerApi.getInterviewSession(sessionId).subscribe({
      next: (session) => {
        this.activeSession.set(session);
        this.loading.set(false);
        this.scrollToSession();
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to load interview session.'));
        this.loading.set(false);
      },
    });
  }

  protected updateDraftAnswer(questionId: number, value: string): void {
    this.draftAnswers.update((drafts) => ({ ...drafts, [questionId]: value }));
    if (this.questionErrors()[questionId]) {
      this.questionErrors.update((errs) => {
        const next = { ...errs };
        delete next[questionId];
        return next;
      });
    }
  }

  protected getDraftAnswer(questionId: number): string {
    return this.draftAnswers()[questionId] ?? '';
  }

  protected isEvaluating(questionId: number): boolean {
    return this.evaluatingIds().has(questionId);
  }

  protected submitAnswer(questionId: number): void {
    const answer = this.getDraftAnswer(questionId).trim();
    if (!answer) {
      this.questionErrors.update((errs) => ({
        ...errs,
        [questionId]: 'Enter an answer before requesting evaluation.',
      }));
      return;
    }

    this.evaluatingIds.update((set) => new Set(set).add(questionId));
    this.questionErrors.update((errs) => {
      const next = { ...errs };
      delete next[questionId];
      return next;
    });
    this.statusMessage.set(null);

    this.analyzerApi.evaluateInterviewAnswer(questionId, answer).subscribe({
      next: (savedAnswer) => {
        this.activeSession.update((session) => {
          if (!session) {
            return session;
          }
          return {
            ...session,
            questions: session.questions.map((q) =>
              q.id === questionId ? { ...q, answers: [savedAnswer, ...q.answers] } : q,
            ),
          };
        });
        this.updateDraftAnswer(questionId, '');
        this.evaluatingIds.update((set) => {
          const next = new Set(set);
          next.delete(questionId);
          return next;
        });
        this.statusMessage.set('Answer evaluated and saved to this session.');
      },
      error: (err: unknown) => {
        this.questionErrors.update((errs) => ({
          ...errs,
          [questionId]: this.resolveError(err, 'Unable to evaluate answer.'),
        }));
        this.evaluatingIds.update((set) => {
          const next = new Set(set);
          next.delete(questionId);
          return next;
        });
      },
    });
  }

  protected getCriteriaRows(feedback: InterviewEvaluationOutput): CriterionRow[] {
    return [
      { label: 'Relevance', data: feedback.relevance },
      { label: 'Technical accuracy', data: feedback.technical_accuracy },
      { label: 'Clarity', data: feedback.clarity },
      { label: 'Completeness', data: feedback.completeness },
      { label: 'Practical knowledge', data: feedback.practical_knowledge },
    ];
  }

  protected formatCategory(category: string): string {
    return formatEnumLabel(category);
  }

  private scrollToSession(): void {
    setTimeout(() => {
      const el = this.elementRef.nativeElement.querySelector<HTMLElement>(
        '[data-testid="active-interview-session"]',
      );
      safeScrollIntoView(el, 'start');
    });
  }

  private resolveError(err: unknown, fallback: string): string {
    if (err instanceof Error && err.name === 'ApiClientError') {
      return err.message;
    }
    return extractApiErrorMessage(err) || fallback;
  }
}
