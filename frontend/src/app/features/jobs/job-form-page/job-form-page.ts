import { Component, DestroyRef, ElementRef, OnInit, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import {
  APPLICATION_STATUSES,
  ApplicationStatus,
  JobApplicationCreate,
} from '../../../core/models/job-application.model';
import { extractApiErrorMessage } from '../../../core/services/api-error.util';
import { CareerApiService } from '../../../core/services/career-api.service';
import {
  ConfirmDialog,
  ConfirmDialogData,
} from '../../../shared/confirm-dialog/confirm-dialog';
import { FeedbackBanner } from '../../../shared/feedback-banner/feedback-banner';
import {
  MAX_DATE_YEAR,
  MIN_DATE_YEAR,
  dateYearRangeValidator,
  httpUrlValidator,
  nonBlankValidator,
  optionalEmailValidator,
  toDatetimeLocalValue,
  toIsoUtcOrNull,
  toNullableString,
} from '../../../shared/job-validators';
import { safeScrollIntoView } from '../../../shared/status-badge.util';

@Component({
  selector: 'app-job-form-page',
  imports: [
    ReactiveFormsModule,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    MatSelectModule,
    MatSnackBarModule,
    FeedbackBanner,
  ],
  templateUrl: './job-form-page.html',
  styleUrl: './job-form-page.scss',
})
export class JobFormPage implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly careerApi = inject(CareerApiService);
  private readonly dialog = inject(MatDialog);
  private readonly snackBar = inject(MatSnackBar);
  private readonly elementRef = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly statuses = APPLICATION_STATUSES;
  protected readonly minDateYear = MIN_DATE_YEAR;
  protected readonly maxDateYear = MAX_DATE_YEAR;
  protected readonly minDateValue = `${MIN_DATE_YEAR}-01-01`;
  protected readonly maxDateValue = `${MAX_DATE_YEAR}-12-31`;
  protected readonly minDateTimeValue = `${MIN_DATE_YEAR}-01-01T00:00`;
  protected readonly maxDateTimeValue = `${MAX_DATE_YEAR}-12-31T23:59`;
  protected readonly isEditMode = signal(false);
  protected readonly jobId = signal<number | null>(null);
  protected readonly loading = signal(false);
  protected readonly saving = signal(false);
  protected readonly loadFailed = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  protected readonly form = this.fb.nonNullable.group({
    company: ['', [Validators.required, nonBlankValidator(), Validators.maxLength(200)]],
    job_title: ['', [Validators.required, nonBlankValidator(), Validators.maxLength(200)]],
    status: ['Saved' as ApplicationStatus, [Validators.required]],
    location: ['', [Validators.maxLength(200)]],
    employment_type: ['', [Validators.maxLength(100)]],
    experience_required: ['', [Validators.maxLength(100)]],
    job_url: ['', [httpUrlValidator(), Validators.maxLength(500)]],
    current_ctc: ['', [Validators.maxLength(100)]],
    expected_ctc: ['', [Validators.maxLength(100)]],
    offered_ctc: ['', [Validators.maxLength(100)]],
    applied_on: ['', [dateYearRangeValidator()]],
    interview_date: ['', [dateYearRangeValidator()]],
    follow_up_date: ['', [dateYearRangeValidator()]],
    recruiter_name: ['', [Validators.maxLength(200)]],
    recruiter_email: ['', [optionalEmailValidator(), Validators.maxLength(254)]],
    job_description: ['', [Validators.maxLength(50000)]],
    notes: ['', [Validators.maxLength(20000)]],
  });

  ngOnInit(): void {
    const rawId = this.route.snapshot.paramMap.get('id');
    if (rawId !== null) {
      const parsedId = Number(rawId);
      if (!Number.isInteger(parsedId) || parsedId <= 0) {
        this.loadFailed.set(true);
        this.errorMessage.set('Invalid job application ID.');
        return;
      }
      this.isEditMode.set(true);
      this.jobId.set(parsedId);
      this.loadJob(parsedId);
    }
  }

  protected loadJob(id: number): void {
    this.loading.set(true);
    this.loadFailed.set(false);
    this.errorMessage.set(null);

    this.careerApi.getJob(id).subscribe({
      next: (job) => {
        this.form.patchValue({
          company: job.company,
          job_title: job.job_title,
          status: job.status,
          location: job.location ?? '',
          employment_type: job.employment_type ?? '',
          experience_required: job.experience_required ?? '',
          job_url: job.job_url ?? '',
          current_ctc: job.current_ctc ?? '',
          expected_ctc: job.expected_ctc ?? '',
          offered_ctc: job.offered_ctc ?? '',
          applied_on: job.applied_on ?? '',
          interview_date: toDatetimeLocalValue(job.interview_date),
          follow_up_date: job.follow_up_date ?? '',
          recruiter_name: job.recruiter_name ?? '',
          recruiter_email: job.recruiter_email ?? '',
          job_description: job.job_description ?? '',
          notes: job.notes ?? '',
        });
        this.form.markAsPristine();
        this.loading.set(false);
      },
      error: (err: unknown) => {
        const message =
          err instanceof Error && err.name === 'ApiClientError'
            ? err.message
            : extractApiErrorMessage(err);
        this.loadFailed.set(true);
        this.errorMessage.set(message);
        this.loading.set(false);
      },
    });
  }

  protected cancel(): void {
    const target = this.isEditMode() && this.jobId() ? ['/jobs', this.jobId()] : ['/dashboard'];
    if (!this.form.dirty || this.loadFailed()) {
      void this.router.navigate(target);
      return;
    }

    const dialogData: ConfirmDialogData = {
      title: 'Discard unsaved changes?',
      message: 'You have unsaved edits in this application form. Leave without saving?',
      confirmLabel: 'Discard changes',
      cancelLabel: 'Keep editing',
      confirmVariant: 'danger',
    };

    this.dialog
      .open(ConfirmDialog, {
        width: '420px',
        role: 'alertdialog',
        data: dialogData,
      })
      .afterClosed()
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((discard) => {
        if (discard) {
          void this.router.navigate(target);
        }
      });
  }

  protected onSubmit(): void {
    this.form.markAllAsTouched();
    if (this.form.invalid || this.saving() || this.loadFailed()) {
      this.focusFirstInvalidField();
      return;
    }

    const raw = this.form.getRawValue();
    const payload: JobApplicationCreate = {
      company: raw.company.trim(),
      job_title: raw.job_title.trim(),
      status: raw.status,
      location: toNullableString(raw.location),
      employment_type: toNullableString(raw.employment_type),
      experience_required: toNullableString(raw.experience_required),
      job_url: toNullableString(raw.job_url),
      current_ctc: toNullableString(raw.current_ctc),
      expected_ctc: toNullableString(raw.expected_ctc),
      offered_ctc: toNullableString(raw.offered_ctc),
      applied_on: toNullableString(raw.applied_on),
      interview_date: toIsoUtcOrNull(raw.interview_date),
      follow_up_date: toNullableString(raw.follow_up_date),
      recruiter_name: toNullableString(raw.recruiter_name),
      recruiter_email: toNullableString(raw.recruiter_email),
      job_description: toNullableString(raw.job_description),
      notes: toNullableString(raw.notes),
    };

    this.saving.set(true);
    this.errorMessage.set(null);
    this.form.disable({ emitEvent: false });

    const id = this.jobId();
    const isEdit = this.isEditMode() && id !== null;
    const request$ = isEdit
      ? this.careerApi.updateJob(id, payload)
      : this.careerApi.createJob(payload);

    request$.subscribe({
      next: (saved) => {
        this.form.enable({ emitEvent: false });
        this.form.markAsPristine();
        this.saving.set(false);
        this.snackBar.open(
          isEdit ? 'Application updated.' : 'Application saved.',
          'Dismiss',
          { duration: 3000 },
        );
        void this.router.navigate(['/jobs', saved.id]);
      },
      error: (err: unknown) => {
        this.form.enable({ emitEvent: false });
        const message =
          err instanceof Error && err.name === 'ApiClientError'
            ? err.message
            : extractApiErrorMessage(err);
        this.errorMessage.set(message);
        this.saving.set(false);
        this.scrollErrorIntoView();
      },
    });
  }

  private focusFirstInvalidField(): void {
    setTimeout(() => {
      const firstInvalid = this.elementRef.nativeElement.querySelector<HTMLElement>(
        '.ng-invalid[formControlName], .mat-mdc-form-field-invalid input, .mat-mdc-form-field-invalid textarea',
      );
      if (firstInvalid) {
        safeScrollIntoView(firstInvalid, 'center');
        firstInvalid.focus();
      }
    });
  }

  private scrollErrorIntoView(): void {
    setTimeout(() => {
      const alertEl = this.elementRef.nativeElement.querySelector<HTMLElement>('[role="alert"]');
      safeScrollIntoView(alertEl, 'center');
    });
  }
}
