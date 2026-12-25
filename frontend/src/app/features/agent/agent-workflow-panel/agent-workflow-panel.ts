import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';
import { forkJoin } from 'rxjs';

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
import { CareerApiService } from '../../../core/services/career-api.service';
import { normalizeUtcTimestamp } from '../../../shared/job-validators';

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
    MatCardModule,
    MatCheckboxModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    MatSelectModule,
  ],
  templateUrl: './agent-workflow-panel.html',
  styleUrl: './agent-workflow-panel.scss',
})
export class AgentWorkflowPanel implements OnInit {
  private readonly agentApi = inject(AgentApiService);
  private readonly careerApi = inject(CareerApiService);
  private readonly analyzerApi = inject(AnalyzerApiService);

  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;
  protected readonly taskStatuses: readonly LearningTaskStatus[] = [
    'pending',
    'in_progress',
    'completed',
  ];

  protected readonly jobs = signal<JobApplication[]>([]);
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

  ngOnInit(): void {
    this.loadAll();
  }

  protected loadAll(): void {
    this.loading.set(true);
    this.errorMessage.set(null);

    forkJoin({
      jobs: this.careerApi.listJobs({ page: 1, page_size: 100 }),
      resumes: this.analyzerApi.listResumes(),
      workflows: this.agentApi.listWorkflows(),
      tasks: this.agentApi.listTasks(this.taskStatusFilter() || undefined),
    }).subscribe({
      next: ({ jobs, resumes, workflows, tasks }) => {
        this.jobs.set(jobs.items);
        this.resumes.set(resumes);
        if (resumes.length > 0 && this.selectedResumeId() === null) {
          this.selectedResumeId.set(resumes[0].id);
        }
        this.workflows.set(workflows);
        this.tasks.set(tasks);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to load workflows and tasks.',
        );
        this.loading.set(false);
      },
    });
  }

  protected canStart(): boolean {
    if (this.running()) {
      return false;
    }
    return this.jdSourceMode() === 'saved'
      ? this.selectedJobId() !== null
      : this.pastedJd().trim().length > 0;
  }

  protected startWorkflow(): void {
    if (!this.canStart()) {
      this.errorMessage.set('Select a saved job or paste a job description first.');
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
        days: Math.min(Math.max(Number(this.days()) || 7, 1), 14),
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
        },
        error: (err: unknown) => {
          this.errorMessage.set(
            err instanceof Error ? err.message : 'Unable to start preparation workflow.',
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
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to load workflow run.',
        );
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
          this.statusMessage.set('Approved learning tasks saved.');
          this.deciding.set(false);
        },
        error: (err: unknown) => {
          this.errorMessage.set(
            err instanceof Error ? err.message : 'Failed to approve workflow.',
          );
          this.deciding.set(false);
        },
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
          this.errorMessage.set(
            err instanceof Error ? err.message : 'Failed to reject workflow.',
          );
          this.deciding.set(false);
        },
      });
  }

  protected onTaskStatusFilterChange(status: LearningTaskStatus | ''): void {
    this.taskStatusFilter.set(status);
    this.refreshTasks();
  }

  protected updateTaskStatus(taskId: number, status: LearningTaskStatus): void {
    this.agentApi.updateTaskStatus(taskId, status).subscribe({
      next: (updated) => {
        this.tasks.update((list) => list.map((item) => (item.id === taskId ? updated : item)));
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to update task status.',
        );
      },
    });
  }

  protected formatStep(step: string): string {
    return STEP_LABELS[step] ?? step.replaceAll('_', ' ');
  }

  protected formatWorkflowStatus(status: string): string {
    return status.replaceAll('_', ' ');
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
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to load learning tasks.',
        );
      },
    });
  }
}
