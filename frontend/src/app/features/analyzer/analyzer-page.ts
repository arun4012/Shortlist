import { DatePipe } from '@angular/common';
import { Component, DestroyRef, OnInit, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';
import { MatTabsModule } from '@angular/material/tabs';
import { forkJoin } from 'rxjs';

import {
  AnalysisResultRead,
  AnalysisResultSummary,
  ResumeRead,
} from '../../core/models/analyzer.model';
import { JobApplication } from '../../core/models/job-application.model';
import { AnalyzerApiService } from '../../core/services/analyzer-api.service';
import { CareerApiService } from '../../core/services/career-api.service';
import { ConfirmDialog, ConfirmDialogData } from '../../shared/confirm-dialog/confirm-dialog';
import { normalizeUtcTimestamp } from '../../shared/job-validators';
import { DocumentQaPanel } from './document-qa-panel/document-qa-panel';
import { InterviewPrepPanel } from './interview-prep-panel/interview-prep-panel';

const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
const ALLOWED_RESUME_EXTENSIONS = new Set(['pdf', 'docx']);

@Component({
  selector: 'app-analyzer-page',
  imports: [
    DatePipe,
    FormsModule,
    MatButtonModule,
    MatCardModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    MatSelectModule,
    MatTabsModule,
    InterviewPrepPanel,
    DocumentQaPanel,
  ],
  templateUrl: './analyzer-page.html',
  styleUrl: './analyzer-page.scss',
})
export class AnalyzerPage implements OnInit {
  private readonly analyzerApi = inject(AnalyzerApiService);
  private readonly careerApi = inject(CareerApiService);
  private readonly dialog = inject(MatDialog);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;

  protected readonly resumes = signal<ResumeRead[]>([]);
  protected readonly jobs = signal<JobApplication[]>([]);
  protected readonly analysisHistory = signal<AnalysisResultSummary[]>([]);
  protected readonly activeReport = signal<AnalysisResultRead | null>(null);

  protected readonly selectedResumeId = signal<number | null>(null);
  protected readonly jdSourceMode = signal<'saved' | 'paste'>('saved');
  protected readonly selectedJobId = signal<number | null>(null);
  protected readonly pastedJd = signal('');

  protected readonly loading = signal(false);
  protected readonly uploadingResume = signal(false);
  protected readonly analyzing = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly statusMessage = signal<string | null>(null);

  ngOnInit(): void {
    this.loadWorkspace();
  }

  protected loadWorkspace(): void {
    this.loading.set(true);
    this.errorMessage.set(null);

    forkJoin({
      resumes: this.analyzerApi.listResumes(),
      jobs: this.careerApi.listJobs({ page: 1, page_size: 100 }),
      history: this.analyzerApi.listAnalysisResults(),
    }).subscribe({
      next: ({ resumes, jobs, history }) => {
        this.resumes.set(resumes);
        if (resumes.length > 0 && this.selectedResumeId() === null) {
          this.selectedResumeId.set(resumes[0].id);
        }
        this.jobs.set(jobs.items);
        this.analysisHistory.set(history);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to load analyzer workspace.',
        );
        this.loading.set(false);
      },
    });
  }

  protected onResumeFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) {
      return;
    }

    const extension = file.name.split('.').pop()?.toLowerCase() ?? '';
    if (!ALLOWED_RESUME_EXTENSIONS.has(extension)) {
      this.errorMessage.set('Unsupported resume format. Upload a PDF or DOCX file.');
      return;
    }
    if (file.size === 0) {
      this.errorMessage.set('Selected file is empty.');
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      this.errorMessage.set('Resume file exceeds the 5 MB limit.');
      return;
    }

    this.uploadingResume.set(true);
    this.errorMessage.set(null);
    this.statusMessage.set(null);

    this.analyzerApi.uploadResume(file).subscribe({
      next: (created) => {
        this.resumes.update((list) => [created, ...list]);
        this.selectedResumeId.set(created.id);
        this.statusMessage.set(`Uploaded ${created.file_name} (v${created.version}).`);
        this.uploadingResume.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to upload resume.',
        );
        this.uploadingResume.set(false);
      },
    });
  }

  protected confirmDeleteResume(): void {
    const id = this.selectedResumeId();
    const resume = this.resumes().find((item) => item.id === id);
    if (!resume) {
      return;
    }

    const data: ConfirmDialogData = {
      title: 'Delete resume?',
      message: `Remove "${resume.file_name}" (v${resume.version}) and its stored file? Past analysis history will be kept.`,
      confirmLabel: 'Delete',
      cancelLabel: 'Cancel',
    };

    this.dialog
      .open(ConfirmDialog, { width: '420px', data })
      .afterClosed()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((confirmed) => {
        if (confirmed) {
          this.deleteResume(resume.id);
        }
      });
  }

  protected canRunMatch(): boolean {
    if (this.selectedResumeId() === null || this.analyzing()) {
      return false;
    }
    if (this.jdSourceMode() === 'saved') {
      return this.selectedJobId() !== null;
    }
    return this.pastedJd().trim().length > 0;
  }

  protected runMatch(): void {
    const resumeId = this.selectedResumeId();
    if (resumeId === null || !this.canRunMatch()) {
      this.errorMessage.set('Select a resume and either a saved job or pasted job description.');
      return;
    }

    this.analyzing.set(true);
    this.errorMessage.set(null);
    this.statusMessage.set(null);

    const payload =
      this.jdSourceMode() === 'saved'
        ? { resume_id: resumeId, job_application_id: this.selectedJobId() }
        : { resume_id: resumeId, job_description: this.pastedJd().trim() };

    this.analyzerApi.runResumeMatch(payload).subscribe({
      next: (report) => {
        this.activeReport.set(report);
        this.analysisHistory.update((history) => [
          {
            id: report.id,
            resume_id: report.resume_id,
            job_application_id: report.job_application_id,
            analysis_type: report.analysis_type,
            created_at: report.created_at,
          },
          ...history,
        ]);
        this.analyzing.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Resume match analysis failed.',
        );
        this.analyzing.set(false);
      },
    });
  }

  protected openHistoryResult(resultId: number): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.analyzerApi.getAnalysisResult(resultId).subscribe({
      next: (report) => {
        this.activeReport.set(report);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to load analysis report.',
        );
        this.loading.set(false);
      },
    });
  }

  protected formatEvidenceLevel(level: string): string {
    switch (level) {
      case 'demonstrated_experience':
        return 'Demonstrated';
      case 'self_reported':
        return 'Self-reported';
      case 'currently_learning':
        return 'Learning';
      case 'not_evidenced':
        return 'Not evidenced';
      case 'insufficiently_evidenced':
        return 'Insufficiently evidenced';
      default:
        return level;
    }
  }

  private deleteResume(resumeId: number): void {
    this.errorMessage.set(null);
    this.analyzerApi.deleteResume(resumeId).subscribe({
      next: () => {
        const remaining = this.resumes().filter((item) => item.id !== resumeId);
        this.resumes.set(remaining);
        this.selectedResumeId.set(remaining.length > 0 ? remaining[0].id : null);
        this.statusMessage.set('Resume deleted.');
      },
      error: (err: unknown) => {
        this.errorMessage.set(
          err instanceof Error ? err.message : 'Unable to delete resume.',
        );
      },
    });
  }
}
