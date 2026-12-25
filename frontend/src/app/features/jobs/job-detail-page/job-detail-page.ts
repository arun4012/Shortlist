import { DatePipe } from '@angular/common';
import { Component, DestroyRef, OnInit, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import { JobApplicationDetail } from '../../../core/models/job-application.model';
import { CareerApiService } from '../../../core/services/career-api.service';
import {
  ConfirmDialog,
  ConfirmDialogData,
} from '../../../shared/confirm-dialog/confirm-dialog';
import { isSafeHttpUrl, normalizeUtcTimestamp } from '../../../shared/job-validators';
import { getStatusCssClass } from '../../../shared/status-badge.util';

@Component({
  selector: 'app-job-detail-page',
  imports: [
    DatePipe,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatDialogModule,
    MatProgressBarModule,
  ],
  templateUrl: './job-detail-page.html',
  styleUrl: './job-detail-page.scss',
})
export class JobDetailPage implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly careerApi = inject(CareerApiService);
  private readonly dialog = inject(MatDialog);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly job = signal<JobApplicationDetail | null>(null);
  protected readonly loading = signal(false);
  protected readonly deleting = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly getStatusCssClass = getStatusCssClass;
  protected readonly isSafeHttpUrl = isSafeHttpUrl;
  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;

  ngOnInit(): void {
    const rawId = this.route.snapshot.paramMap.get('id');
    const parsedId = Number(rawId);
    if (!rawId || !Number.isInteger(parsedId) || parsedId <= 0) {
      this.errorMessage.set('Invalid job application ID.');
      return;
    }
    this.loadJob(parsedId);
  }

  protected loadJob(id: number): void {
    this.loading.set(true);
    this.errorMessage.set(null);

    this.careerApi.getJob(id).subscribe({
      next: (detail) => {
        this.job.set(detail);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        const message =
          err instanceof Error
            ? err.message
            : 'Unable to load job application details.';
        this.errorMessage.set(message);
        this.loading.set(false);
      },
    });
  }

  protected confirmDelete(job: JobApplicationDetail): void {
    const dialogData: ConfirmDialogData = {
      title: 'Delete application?',
      message: `Remove "${job.job_title}" at ${job.company}? This also deletes its application history.`,
      confirmLabel: 'Delete',
      cancelLabel: 'Cancel',
    };

    this.dialog
      .open(ConfirmDialog, {
        width: '420px',
        data: dialogData,
      })
      .afterClosed()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((confirmed) => {
        if (confirmed) {
          this.deleteJob(job.id);
        }
      });
  }

  private deleteJob(jobId: number): void {
    this.deleting.set(true);
    this.errorMessage.set(null);

    this.careerApi.deleteJob(jobId).subscribe({
      next: () => {
        this.deleting.set(false);
        this.router.navigate(['/dashboard']);
      },
      error: (err: unknown) => {
        this.deleting.set(false);
        const message =
          err instanceof Error
            ? err.message
            : 'Unable to delete job application.';
        this.errorMessage.set(message);
      },
    });
  }
}
