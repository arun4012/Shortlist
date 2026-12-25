import { DatePipe } from '@angular/common';
import {
  Component,
  DestroyRef,
  ElementRef,
  OnInit,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatExpansionModule } from '@angular/material/expansion';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';
import { MatTabsModule } from '@angular/material/tabs';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { catchError, forkJoin, of } from 'rxjs';

import {
  AnalysisResultRead,
  AnalysisResultSummary,
  ResumeRead,
} from '../../core/models/analyzer.model';
import { JobApplication } from '../../core/models/job-application.model';
import { AnalyzerApiService } from '../../core/services/analyzer-api.service';
import { extractApiErrorMessage } from '../../core/services/api-error.util';
import { CareerApiService } from '../../core/services/career-api.service';
import { ConfirmDialog, ConfirmDialogData } from '../../shared/confirm-dialog/confirm-dialog';
import { FeedbackBanner } from '../../shared/feedback-banner/feedback-banner';
import { normalizeUtcTimestamp } from '../../shared/job-validators';
import {
  formatEnumLabel,
  formatEvidenceLevel,
  getEvidenceBadgeClass,
  prefersReducedMotion,
  safeScrollIntoView,
} from '../../shared/status-badge.util';
import { DocumentQaPanel } from './document-qa-panel/document-qa-panel';
import { InterviewPrepPanel } from './interview-prep-panel/interview-prep-panel';

const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
const ALLOWED_RESUME_EXTENSIONS = new Set(['pdf', 'docx']);

@Component({
  selector: 'app-analyzer-page',
  imports: [
    DatePipe,
    FormsModule,
    RouterLink,
    MatButtonModule,
    MatButtonToggleModule,
    MatCardModule,
    MatDialogModule,
    MatExpansionModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    MatSelectModule,
    MatTabsModule,
    FeedbackBanner,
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
  private readonly route = inject(ActivatedRoute, { optional: true });
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly destroyRef = inject(DestroyRef);

  private readonly interviewPanel = viewChild(InterviewPrepPanel);
  private readonly docQaPanel = viewChild(DocumentQaPanel);

  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;
  protected readonly formatEvidenceLevel = formatEvidenceLevel;
  protected readonly getEvidenceBadgeClass = getEvidenceBadgeClass;
  protected readonly formatEnumLabel = formatEnumLabel;
  protected readonly tabAnimationDuration = prefersReducedMotion() ? '0ms' : '150ms';

  protected readonly activeTabIndex = signal(0);
  protected readonly resumes = signal<ResumeRead[]>([]);
  protected readonly jobs = signal<JobApplication[]>([]);
  protected readonly jobsTotal = signal(0);
  protected readonly analysisHistory = signal<AnalysisResultSummary[]>([]);
  protected readonly activeReport = signal<AnalysisResultRead | null>(null);

  protected readonly selectedResumeId = signal<number | null>(null);
  protected readonly jdSourceMode = signal<'saved' | 'paste'>('saved');
  protected readonly selectedJobId = signal<number | null>(null);
  protected readonly pastedJd = signal('');

  protected readonly loading = signal(false);
  protected readonly uploadingResume = signal(false);
  protected readonly deletingResume = signal(false);
  protected readonly analyzing = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly statusMessage = signal<string | null>(null);

  protected readonly jobsById = computed(() => {
    const map = new Map<number, JobApplication>();
    for (const job of this.jobs()) {
      map.set(job.id, job);
    }
    return map;
  });

  protected readonly matchPrerequisiteHint = computed(() => {
    if (this.analyzing()) {
      return null;
    }
    if (this.selectedResumeId() === null) {
      return 'Upload or select a resume to run a match.';
    }
    if (this.jdSourceMode() === 'saved' && this.selectedJobId() === null) {
      return 'Select a saved job application or switch to Paste JD.';
    }
    if (this.jdSourceMode() === 'paste' && !this.pastedJd().trim()) {
      return 'Paste a job description to analyze.';
    }
    return null;
  });

  ngOnInit(): void {
    const queryJobId = Number(this.route?.snapshot.queryParamMap.get('jobId'));
    if (Number.isInteger(queryJobId) && queryJobId > 0) {
      this.jdSourceMode.set('saved');
      this.selectedJobId.set(queryJobId);
    }
    this.loadWorkspace();
  }

  protected onTabIndexChange(index: number): void {
    this.activeTabIndex.set(index);
    this.statusMessage.set(null);
  }

  protected refreshActiveView(): void {
    const tab = this.activeTabIndex();
    if (tab === 1) {
      this.interviewPanel()?.loadSessions();
      return;
    }
    if (tab === 2) {
      this.docQaPanel()?.loadDocuments();
      return;
    }
    this.loadWorkspace();
  }

  protected loadWorkspace(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    const errors: string[] = [];

    forkJoin({
      resumes: this.analyzerApi.listResumes().pipe(
        catchError((err: unknown) => {
          errors.push(this.resolveError(err, 'resumes'));
          return of(null);
        }),
      ),
      jobs: this.careerApi.listJobs({ page: 1, page_size: 100 }).pipe(
        catchError((err: unknown) => {
          errors.push(this.resolveError(err, 'saved applications'));
          return of(null);
        }),
      ),
      history: this.analyzerApi.listAnalysisResults().pipe(
        catchError((err: unknown) => {
          errors.push(this.resolveError(err, 'analysis history'));
          return of(null);
        }),
      ),
    }).subscribe(({ resumes, jobs, history }) => {
      if (resumes !== null) {
        this.resumes.set(resumes);
        if (resumes.length > 0 && this.selectedResumeId() === null) {
          this.selectedResumeId.set(resumes[0].id);
        }
      }
      if (jobs !== null) {
        this.jobs.set(jobs.items);
        this.jobsTotal.set(jobs.total);
      }
      if (history !== null) {
        this.analysisHistory.set(history);
      }
      if (errors.length > 0) {
        this.errorMessage.set(errors[0]);
      }
      this.loading.set(false);
    });
  }

  protected getJobLabel(jobId: number | null): string | null {
    if (jobId === null) {
      return null;
    }
    const job = this.jobsById().get(jobId);
    return job ? `${job.job_title} — ${job.company}` : null;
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
        this.errorMessage.set(this.resolveError(err, 'Unable to upload resume.'));
        this.uploadingResume.set(false);
      },
    });
  }

  protected confirmDeleteResume(): void {
    const id = this.selectedResumeId();
    const resume = this.resumes().find((item) => item.id === id);
    if (!resume || this.deletingResume()) {
      return;
    }

    const data: ConfirmDialogData = {
      title: 'Delete resume?',
      message: `Remove "${resume.file_name}" (v${resume.version}) and its stored file? Past analysis history will be kept. This action cannot be undone.`,
      confirmLabel: 'Delete',
      cancelLabel: 'Cancel',
      confirmVariant: 'danger',
    };

    this.dialog
      .open(ConfirmDialog, { width: '420px', role: 'alertdialog', data })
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
        this.statusMessage.set(`Match Report #${report.id} is ready.`);
        this.analyzing.set(false);
        this.scrollToReport();
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Resume match analysis failed.'));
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
        this.scrollToReport();
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to load analysis report.'));
        this.loading.set(false);
      },
    });
  }

  private deleteResume(resumeId: number): void {
    this.deletingResume.set(true);
    this.errorMessage.set(null);
    this.analyzerApi.deleteResume(resumeId).subscribe({
      next: () => {
        const remaining = this.resumes().filter((item) => item.id !== resumeId);
        this.resumes.set(remaining);
        this.selectedResumeId.set(remaining.length > 0 ? remaining[0].id : null);
        this.statusMessage.set('Resume deleted.');
        this.deletingResume.set(false);
      },
      error: (err: unknown) => {
        this.errorMessage.set(this.resolveError(err, 'Unable to delete resume.'));
        this.deletingResume.set(false);
      },
    });
  }

  private scrollToReport(): void {
    setTimeout(() => {
      const reportEl = this.elementRef.nativeElement.querySelector<HTMLElement>(
        '[data-testid="match-report"]',
      );
      safeScrollIntoView(reportEl, 'start');
    });
  }

  private resolveError(err: unknown, fallback: string): string {
    if (err instanceof Error && err.name === 'ApiClientError') {
      return err.message;
    }
    return extractApiErrorMessage(err) || fallback;
  }
}
