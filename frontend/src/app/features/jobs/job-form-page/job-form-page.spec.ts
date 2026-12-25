import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, Router, convertToParamMap, provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { JobApplicationDetail } from '../../../core/models/job-application.model';
import { ApiClientError, CareerApiService } from '../../../core/services/career-api.service';
import { JobFormPage } from './job-form-page';

describe('JobFormPage', () => {
  const sampleDetail: JobApplicationDetail = {
    id: 42,
    company: 'Example Corp',
    job_title: 'AI Engineer',
    status: 'Interview',
    location: 'Remote',
    employment_type: 'Full-time',
    experience_required: '2-4 years',
    job_url: 'https://example.test/jobs/42',
    current_ctc: '10 LPA',
    expected_ctc: '16 LPA',
    offered_ctc: null,
    applied_on: '2026-12-20',
    interview_date: '2026-12-30T10:00:00Z',
    follow_up_date: '2026-12-27',
    recruiter_name: 'Alex Doe',
    recruiter_email: 'alex@example.test',
    job_description: 'Build reliable AI systems.',
    notes: 'Focus on system design.',
    created_at: '2026-12-20T00:00:00Z',
    updated_at: '2026-12-21T00:00:00Z',
    history_entries: [],
  };

  function setup(routeId: string | null = null) {
    const apiMock = {
      createJob: vi.fn(() => of(sampleDetail)),
      getJob: vi.fn(() => of(sampleDetail)),
      updateJob: vi.fn(() => of(sampleDetail)),
    };

    TestBed.configureTestingModule({
      imports: [JobFormPage],
      providers: [
        provideRouter([]),
        { provide: CareerApiService, useValue: apiMock },
        {
          provide: ActivatedRoute,
          useValue: {
            snapshot: { paramMap: convertToParamMap(routeId ? { id: routeId } : {}) },
          },
        },
      ],
    });

    const router = TestBed.inject(Router);
    const navigateSpy = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    const fixture = TestBed.createComponent(JobFormPage);
    fixture.detectChanges();
    return { fixture, apiMock, navigateSpy };
  }

  it('validates required fields, job URL, and recruiter email before submitting', () => {
    const { fixture, apiMock } = setup();
    const comp = fixture.componentInstance as unknown as {
      form: {
        patchValue(v: Record<string, unknown>): void;
        controls: {
          company: { invalid: boolean };
          job_title: { invalid: boolean };
          job_url: { invalid: boolean };
          recruiter_email: { invalid: boolean };
        };
      };
      onSubmit(): void;
    };

    comp.form.patchValue({
      company: '   ',
      job_title: '',
      job_url: 'javascript:alert(1)',
      recruiter_email: 'not-an-email',
    });
    comp.onSubmit();
    fixture.detectChanges();

    expect(comp.form.controls.company.invalid).toBe(true);
    expect(comp.form.controls.job_title.invalid).toBe(true);
    expect(comp.form.controls.job_url.invalid).toBe(true);
    expect(comp.form.controls.recruiter_email.invalid).toBe(true);
    expect(apiMock.createJob).not.toHaveBeenCalled();
  });

  it('creates a new application with trimmed fields and navigates to detail view', () => {
    const { fixture, apiMock, navigateSpy } = setup();
    const comp = fixture.componentInstance as unknown as {
      form: { patchValue(v: Record<string, unknown>): void };
      onSubmit(): void;
    };

    comp.form.patchValue({
      company: '  Example Corp  ',
      job_title: '  AI Engineer  ',
      status: 'Applied',
      job_url: 'https://example.test/jobs/42',
      recruiter_email: 'alex@example.test',
      notes: '   ',
    });
    comp.onSubmit();

    expect(apiMock.createJob).toHaveBeenCalledWith(
      expect.objectContaining({
        company: 'Example Corp',
        job_title: 'AI Engineer',
        status: 'Applied',
        job_url: 'https://example.test/jobs/42',
        recruiter_email: 'alex@example.test',
        notes: null,
      }),
    );
    expect(navigateSpy).toHaveBeenCalledWith(['/jobs', 42]);
  });

  it('loads an existing record in edit mode and submits updates', () => {
    const { fixture, apiMock, navigateSpy } = setup('42');
    const comp = fixture.componentInstance as unknown as {
      form: { patchValue(v: Record<string, unknown>): void; getRawValue(): { company: string } };
      onSubmit(): void;
    };

    expect(apiMock.getJob).toHaveBeenCalledWith(42);
    expect(comp.form.getRawValue().company).toBe('Example Corp');

    comp.form.patchValue({ status: 'Offer', offered_ctc: '20 LPA' });
    comp.onSubmit();

    expect(apiMock.updateJob).toHaveBeenCalledWith(
      42,
      expect.objectContaining({ status: 'Offer', offered_ctc: '20 LPA' }),
    );
    expect(navigateSpy).toHaveBeenCalledWith(['/jobs', 42]);
  });

  it('shows API errors in an alert without navigating away', () => {
    const { fixture, apiMock, navigateSpy } = setup();
    apiMock.createJob.mockReturnValue(throwError(() => new ApiClientError('Validation failed', 422)));

    const comp = fixture.componentInstance as unknown as {
      form: { patchValue(v: Record<string, unknown>): void };
      onSubmit(): void;
    };
    comp.form.patchValue({ company: 'Acme', job_title: 'Dev' });
    comp.onSubmit();
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('[role="alert"]')?.textContent).toContain(
      'Validation failed',
    );
    expect(navigateSpy).not.toHaveBeenCalled();
  });

  it('rejects out-of-range years in applied, interview, and follow-up dates', () => {
    const { fixture, apiMock } = setup();
    const comp = fixture.componentInstance as unknown as {
      form: {
        patchValue(v: Record<string, unknown>): void;
        controls: {
          applied_on: { invalid: boolean };
          interview_date: { invalid: boolean };
          follow_up_date: { invalid: boolean };
        };
      };
      onSubmit(): void;
    };

    comp.form.patchValue({
      company: 'Example Corp',
      job_title: 'Engineer',
      applied_on: '2723-04-23',
      interview_date: '9922-03-12T10:00',
      follow_up_date: '1999-12-31',
    });
    comp.onSubmit();
    fixture.detectChanges();

    expect(comp.form.controls.applied_on.invalid).toBe(true);
    expect(comp.form.controls.interview_date.invalid).toBe(true);
    expect(comp.form.controls.follow_up_date.invalid).toBe(true);
    expect(fixture.nativeElement.textContent).toContain('Enter a year between 2000');
    expect(apiMock.createJob).not.toHaveBeenCalled();

    comp.form.patchValue({
      applied_on: '2026-12-20',
      interview_date: '2026-12-30T10:00',
      follow_up_date: '2026-12-27',
    });
    comp.onSubmit();
    expect(apiMock.createJob).toHaveBeenCalledTimes(1);
  });
});
