import { DatePipe } from '@angular/common';
import { Component, OnInit, inject, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatCheckboxModule } from '@angular/material/checkbox';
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
import { normalizeUtcTimestamp } from '../../../shared/job-validators';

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
    MatCardModule,
    MatCheckboxModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    MatSelectModule,
  ],
  templateUrl: './interview-prep-panel.html',
  styleUrl: './interview-prep-panel.scss',
})
export class InterviewPrepPanel implements OnInit {
  private readonly analyzerApi = inject(AnalyzerApiService);

  readonly resumes = input<ResumeRead[]>([]);
  readonly jobs = input<JobApplication[]>([]);
  readonly analysisHistory = input<AnalysisResultSummary[]>([]);

  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;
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
  protected readonly evaluatingQuestionId = signal<number | null>(null);
  protected readonly loading = signal(false);
  protected readonly generating = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadSessions();
  }

  protected loadSessions(): void {
    this.loading.set(true);
    this.analyzerApi.listInterviewSessions().subscribe({
      next: (list) => {
        this.sessions.set(list);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to load interview sessions.',
        );
        this.loading.set(false);
      },
    });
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
    if (this.generating() || this.selectedCategories().size === 0) {
      return false;
    }
    return this.jdSourceMode() === 'saved'
      ? this.selectedJobId() !== null
      : this.pastedJd().trim().length > 0;
  }

  protected generateQuestions(): void {
    if (!this.canGenerate()) {
      this.errorMessage.set('Select a job source and at least one question category.');
      return;
    }
    this.generating.set(true);
    this.errorMessage.set(null);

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
        question_count: Math.min(Math.max(Number(this.questionCount()) || 6, 1), 12),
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
          this.generating.set(false);
        },
        error: (err: unknown) => {
          this.errorMessage.set(
            err instanceof Error ? err.message : 'Failed to generate interview questions.',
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
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to load interview session.',
        );
        this.loading.set(false);
      },
    });
  }

  protected updateDraftAnswer(questionId: number, value: string): void {
    this.draftAnswers.update((drafts) => ({ ...drafts, [questionId]: value }));
  }

  protected getDraftAnswer(questionId: number): string {
    return this.draftAnswers()[questionId] ?? '';
  }

  protected submitAnswer(questionId: number): void {
    const answer = this.getDraftAnswer(questionId).trim();
    if (!answer) {
      this.errorMessage.set('Enter an answer before requesting evaluation.');
      return;
    }

    this.evaluatingQuestionId.set(questionId);
    this.errorMessage.set(null);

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
        this.evaluatingQuestionId.set(null);
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to evaluate answer.',
        );
        this.evaluatingQuestionId.set(null);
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
    return category === 'skill_gap' ? 'Skill gap' : category.charAt(0).toUpperCase() + category.slice(1);
  }
}
