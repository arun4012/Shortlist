import { Component, OnInit, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import {
  APPLICATION_STATUSES,
  ApplicationStatus,
  JobApplicationCreate,
} from '../../../core/models/job-application.model';
import { CareerApiService } from '../../../core/services/career-api.service';
import {
  httpUrlValidator,
  nonBlankValidator,
  optionalEmailValidator,
  toDatetimeLocalValue,
  toIsoUtcOrNull,
  toNullableString,
} from '../../../shared/job-validators';

@Component({
  selector: 'app-job-form-page',
  imports: [
    ReactiveFormsModule,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    MatSelectModule,
  ],
  templateUrl: './job-form-page.html',
  styleUrl: './job-form-page.scss',
})
export class JobFormPage implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly careerApi = inject(CareerApiService);

  protected readonly statuses = APPLICATION_STATUSES;
  protected readonly isEditMode = signal(false);
  protected readonly jobId = signal<number | null>(null);
  protected readonly loading = signal(false);
  protected readonly saving = signal(false);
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
    applied_on: [''],
    interview_date: [''],
    follow_up_date: [''],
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

  protected onSubmit(): void {
    this.form.markAllAsTouched();
    if (this.form.invalid || this.saving()) {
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

    const id = this.jobId();
    const request$ =
      this.isEditMode() && id !== null
        ? this.careerApi.updateJob(id, payload)
        : this.careerApi.createJob(payload);

    request$.subscribe({
      next: (saved) => {
        this.saving.set(false);
        this.router.navigate(['/jobs', saved.id]);
      },
      error: (err: unknown) => {
        const message =
          err instanceof Error
            ? err.message
            : 'Unable to save job application. Please try again.';
        this.errorMessage.set(message);
        this.saving.set(false);
      },
    });
  }
}
