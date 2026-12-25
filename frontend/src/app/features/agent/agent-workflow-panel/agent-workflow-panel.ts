import { DatePipe, DecimalPipe } from '@angular/common';
import {
  Component,
  DestroyRef,
  ElementRef,
  OnInit,
  computed,
  inject,
  input,
  signal,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { MatCardModule } from '@angular/material/card';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatExpansionModule } from '@angular/material/expansion';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { catchError, forkJoin, of } from 'rxjs';

import {
  AgentWorkflowRunRead,
  AgentWorkflowRunSummary,
  LearningTaskRead,
  LearningTaskStatus,
} from '../../../core/models/agent.model';
import { ResumeRead } from '../../../core/models/analyzer.model';
import { JobApplication } from '../../../core/models/job-application.model';
import { AgentApiService } from '../../../core/services/agent-api.service';
import { AnalyzerApiService } from '../../../core/services/analyzer-api.service';
import { extractApiErrorMessage } from '../../../core/services/api-error.util';
import { CareerApiService } from '../../../core/services/career-api.service';
import { ConfirmDialog, ConfirmDialogData } from '../../../shared/confirm-dialog/confirm-dialog';
import { FeedbackBanner } from '../../../shared/feedback-banner/feedback-banner';
import { normalizeUtcTimestamp } from '../../../shared/job-validators';
import {
  formatEnumLabel,
  getEvidenceBadgeClass,
  safeScrollIntoView,
} from '../../../shared/status-badge.util';

const TOTAL_WORKFLOW_STEPS = 12;

const STEP_LABELS: Record<string, string> = {
  received_request: 'Request received',
  received_request_retry: 'Retried request',
  retrieve_job_description: 'Retrieved job description',
  retrieve_resume: 'Retrieved resume',
  analyze_job_requirements: 'Analyzed job requirements',
  identify_skill_gaps: 'Identified matching & missing skills',
  retrieve_career_notes: 'Retrieved career notes (RAG)',
  generate_interview_questions: 'Generated interview questions',
  generate_preparation_plan: 'Generated preparation plan',
  propose_learning_tasks: 'Prepared proposed learning tasks',
  approved_by_user: 'Approved by user',
  saved_learning_tasks: 'Saved approved learning tasks',
  rejected_by_user: 'Rejected by user',
};

@Component({
  selector: 'app-agent-workflow-panel',
  imports: [
    DatePipe,
    DecimalPipe,
    FormsModule,
    MatButtonModule,
    MatButtonToggleModule,
    MatCardModule,
    MatCheckboxModule,
    MatDialogModule,
    MatExpansionModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    MatSelectModule,
    MatSnackBarModule,
    FeedbackBanner,
  ],
  templateUrl: './agent-workflow-panel.html',
  styleUrl: './agent-workflow-panel.scss',
})
export class AgentWorkflowPanel implements OnInit {
  private readonly agentApi = inject(AgentApiService);
  private readonly careerApi = inject(CareerApiService);
  private readonly analyzerApi = inject(AnalyzerApiService);
  private readonly dialog = inject(MatDialog);
  private readonly snackBar = inject(MatSnackBar);
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly destroyRef = inject(DestroyRef);

  readonly initialJobId = input<number | null>(null);

  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;
  protected readonly formatEnumLabel = formatEnumLabel;
  protected readonly getEvidenceBadgeClass = getEvidenceBadgeClass;
  protected readonly totalWorkflowSteps = TOTAL_WORKFLOW_STEPS;
  protected readonly taskStatuses: readonly LearningTaskStatus[] = [
    'pending',
    'in_progress',
    'completed',
  ];

  protected readonly jobs = signal<JobApplication[]>([]);
  protected readonly jobsTotal = signal(0);
  protected readonly resumes = signal<ResumeRead[]>([]);
  protected readonly workflows = signal<AgentWorkflowRunSummary[]>([]);
  protected readonly activeWorkflow = signal<AgentWorkflowRunRead | null>(null);
  protected readonly tasks = signal<LearningTaskRead[]>([]);
  protected readonly taskStatusFilter = signal<LearningTaskStatus | ''>('');

  protected readonly jdSourceMode = signal<'saved' | 'paste'>('saved');
  protected readonly selectedJobId = signal<number | null>(null);
  protected readonly pastedJd = signal('');
  protected readonly selectedResumeId = signal<number | null>(null);
  protected readonly days = signal(7);

  protected readonly selectedTaskIndices = signal<Set<number>>(new Set());
  protected readonly decisionNote = signal('');

  protected readonly loading = signal(false);
  protected readonly running = signal(false);
  protected readonly deciding = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly statusMessage = signal<string | null>(null);

  protected readonly daysInvalid = computed(() => {
    const n = Number(this.days());
    return !Number.isInteger(n) || n < 1 || n > 14;
  });

  protected readonly startPrerequisiteHint = computed(() => {
    if (this.running()) {
      return null;
    }
    if (this.jdSourceMode() === 'saved' && this.selectedJobId() === null) {
      return 'Select a saved application or switch to Paste JD.';
    }
    if (this.jdSourceMode() === 'paste' && !this.pastedJd().trim()) {
      return 'Paste a job description to start the workflow.';
    }
    if (this.daysInvalid()) {
      return 'Enter a whole number of days between 1 and 14.';
    }
    return null;
  });

  ngOnInit(): void {
    const initialId = this.initialJobId();
    if (initialId !== null && initialId > 0) {
      this.jdSourceMode.set('saved');
      this.selectedJobId.set(initialId);
    }
    this.loadAll();
  }

  public loadAll(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    const errors: string[] = [];

    forkJoin({
      jobs: this.careerApi.listJobs({ page: 1, page_size: 100 }).pipe(
        catchError((err: unknown) => {
          errors.push(this.resolveError(err, 'Unable to load saved applications.'));
          return of(null);
        }),
      ),
      resumes: this.analyzerApi.listResumes().pipe(
        catchError((err: unknown) => {
          errors.push(this.resolveError(err, 'Unable to load resumes.'));
          return of(null);
        }),
      ),
      workflows: this.agentApi.listWorkflows().pipe(
        catchError((err: unknown) => {
          errors.push(this.resolveError(err, 'Unable to load workflow history.'));
          return of(null);
        }),
      ),
      tasks: this.agentApi.listTasks(this.taskStatusFilter() || undefined).pipe(
        catchError((err: unknown) => {
          errors.push(this.resolveError(err, 'Unable to load learning tasks.'));
          return of(null);
        }),
      ),
    }).subscribe(({ jobs, resumes, workflows, tasks }) => {
      if (jobs !== null) {
        this.jobs.set(jobs.items);
        this.jobsTotal.set(jobs.total);
      }
      if (resumes !== null) {
        this.resumes.set(resumes);
        if (resumes.length > 0 && this.selectedResumeId() === null) {
          this.selectedResumeId.set(resumes[0].id);
        }
      }
      if (workflows !== null) {
        this.workflows.set(workflows);
      }
      if (tasks !== null) {
        this.tasks.set(tasks);
      }
      if (errors.length > 0) {
        this.errorMessage.set(errors[0]);
      }
      this.loading.set(false);
    });
  }

  protected canStart(): boolean {
    if (this.running() || this.daysInvalid()) {
      return false;
    }
    return this.jdSourceMode() === 'saved'
      ? this.selectedJobId() !== null
      : this.pastedJd().trim().length > 0;
  }

  protected startWorkflow(): void {
    if (!this.canStart()) {
      this.errorMessage.set('Select a saved job or paste a job description first (1–14 days).');
      return;
    }
    this.running.set(true);
    this.errorMessage.set(null);
    this.statusMessage.set(null);

    const source =
      this.jdSourceMode() === 'saved'
        ? { job_application_id: this.selectedJobId() }
        : { job_description: this.pastedJd().trim() };

    this.agentApi
      .startWorkflow({
        ...source,
        resume_id: this.selectedResumeId(),
        days: Number(this.days()),
      })
      .subscribe({
        next: (run) => {
          this.setActiveWorkflow(run);
          this.workflows.update((list) => [
            {
              id: run.id,
              workflow_type: run.workflow_type,
              workflow_status: run.workflow_status,
              created_at: run.created_at,
              completed_at: run.completed_at,
            },
            ...list,
          ]);
          this.running.set(false);
          this.scrollToWorkflow();
        },
        error: (err: unknown) => {
          this.errorMessage.set(
            this.resolveError(err, 'Unable to start preparation workflow.'),
          );
          this.running.set(false);
        },
      });
  }

  protected openWorkflow(workflowId: number): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.agentApi.getWorkflow(workflowId).subscribe({
      next: (run) => {
        this.setActiveWorkflow(run);
        this.loading.set(false);
        this.scrollToWorkflow();
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to load workflow run.'));
        this.loading.set(false);
      },
    });
  }

  protected toggleProposedTask(index: number, checked: boolean): void {
    this.selectedTaskIndices.update((current) => {
      const next = new Set(current);
      if (checked) {
        next.add(index);
      } else {
        next.delete(index);
      }
      return next;
    });
  }

  protected selectAllProposedTasks(): void {
    const count = this.activeWorkflow()?.result_data?.proposed_tasks?.length ?? 0;
    this.selectedTaskIndices.set(new Set(Array.from({ length: count }, (_, idx) => idx)));
  }

  protected clearProposedTasks(): void {
    this.selectedTaskIndices.set(new Set());
  }

  protected scrollToApprovalPanel(): void {
    const el = this.elementRef.nativeElement.querySelector<HTMLElement>(
      '[data-testid="approval-panel"]',
    );
    safeScrollIntoView(el, 'center');
  }

  protected approveActiveWorkflow(): void {
    const run = this.activeWorkflow();
    if (!run || run.workflow_status !== 'awaiting_approval') {
      return;
    }

    this.deciding.set(true);
    this.errorMessage.set(null);

    const indices = Array.from(this.selectedTaskIndices()).sort((a, b) => a - b);
    this.agentApi
      .approveWorkflow(run.id, {
        approved_task_indices: indices,
        decision_note: this.decisionNote().trim() || null,
      })
      .subscribe({
        next: (updated) => {
          this.setActiveWorkflow(updated);
          this.updateWorkflowSummary(updated);
          this.refreshTasks();
          this.statusMessage.set(
            `Saved ${indices.length} approved learning task${indices.length === 1 ? '' : 's'}.`,
          );
          this.deciding.set(false);
        },
        error: (err: unknown) => {
          this.errorMessage.set(this.resolveError(err, 'Failed to approve workflow.'));
          this.deciding.set(false);
        },
      });
  }

  protected confirmRejectActiveWorkflow(): void {
    const run = this.activeWorkflow();
    if (!run || run.workflow_status !== 'awaiting_approval' || this.deciding()) {
      return;
    }

    const data: ConfirmDialogData = {
      title: 'Reject proposed tasks?',
      message: 'Rejecting ends this workflow run without saving any learning tasks to your records.',
      confirmLabel: 'Reject tasks',
      cancelLabel: 'Go back',
      confirmVariant: 'danger',
    };

    this.dialog
      .open(ConfirmDialog, { width: '420px', role: 'alertdialog', data })
      .afterClosed()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((confirmed) => {
        if (confirmed) {
          this.rejectActiveWorkflow();
        }
      });
  }

  protected rejectActiveWorkflow(): void {
    const run = this.activeWorkflow();
    if (!run || run.workflow_status !== 'awaiting_approval') {
      return;
    }

    this.deciding.set(true);
    this.errorMessage.set(null);

    this.agentApi
      .rejectWorkflow(run.id, {
        decision_note: this.decisionNote().trim() || null,
      })
      .subscribe({
        next: (updated) => {
          this.setActiveWorkflow(updated);
          this.updateWorkflowSummary(updated);
          this.statusMessage.set('Proposed tasks rejected; no tasks were saved.');
          this.deciding.set(false);
        },
        error: (err: unknown) => {
          this.errorMessage.set(this.resolveError(err, 'Failed to reject workflow.'));
          this.deciding.set(false);
        },
      });
  }

  protected onTaskStatusFilterChange(status: LearningTaskStatus | ''): void {
    this.taskStatusFilter.set(status);
    this.refreshTasks();
  }

  protected updateTaskStatus(taskId: number, status: LearningTaskStatus): void {
    this.errorMessage.set(null);
    this.agentApi.updateTaskStatus(taskId, status).subscribe({
      next: (updated) => {
        const activeFilter = this.taskStatusFilter();
        this.tasks.update((list) => {
          const next = list.map((item) => (item.id === taskId ? updated : item));
          return activeFilter ? next.filter((item) => item.status === activeFilter) : next;
        });
        this.snackBar.open(`Task moved to ${formatEnumLabel(updated.status)}.`, 'Dismiss', {
          duration: 2800,
        });
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to update task status.'));
        // Re-sync task select controls with server truth after a failed update.
        this.refreshTasks();
      },
    });
  }

  protected formatStep(step: string): string {
    return STEP_LABELS[step] ?? formatEnumLabel(step);
  }

  protected formatWorkflowStatus(status: string): string {
    return formatEnumLabel(status);
  }

  protected getStatusBadgeClass(status: string): string {
    switch (status) {
      case 'awaiting_approval':
        return 'status-interview';
      case 'completed':
      case 'approved':
        return 'status-offer';
      case 'rejected':
      case 'failed':
        return 'status-rejected';
      case 'in_progress':
        return 'status-applied';
      default:
        return 'status-saved';
    }
  }

  private setActiveWorkflow(run: AgentWorkflowRunRead): void {
    this.activeWorkflow.set(run);
    const count = run.result_data?.proposed_tasks?.length ?? 0;
    this.selectedTaskIndices.set(new Set(Array.from({ length: count }, (_, idx) => idx)));
    this.decisionNote.set('');
  }

  private updateWorkflowSummary(updated: AgentWorkflowRunRead): void {
    this.workflows.update((list) =>
      list.map((item) =>
        item.id === updated.id
          ? {
              ...item,
              workflow_status: updated.workflow_status,
              completed_at: updated.completed_at,
            }
          : item,
      ),
    );
  }

  private refreshTasks(): void {
    this.agentApi.listTasks(this.taskStatusFilter() || undefined).subscribe({
      next: (list) => this.tasks.set(list),
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to load learning tasks.'));
      },
    });
  }

  private scrollToWorkflow(): void {
    setTimeout(() => {
      const el = this.elementRef.nativeElement.querySelector<HTMLElement>(
        '[data-testid="active-workflow-card"]',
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
