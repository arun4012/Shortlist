import { TestBed } from '@angular/core/testing';
import { MatDialog, MatDialogRef } from '@angular/material/dialog';
import { ActivatedRoute, Router, convertToParamMap, provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { JobApplicationDetail } from '../../../core/models/job-application.model';
import { ApiClientError, CareerApiService } from '../../../core/services/career-api.service';
import { JobDetailPage } from './job-detail-page';

describe('JobDetailPage', () => {
  const sampleDetail: JobApplicationDetail = {
    id: 7,
    company: 'Gamma Labs',
    job_title: 'Senior Python Engineer',
    status: 'Interview',
    location: 'Hybrid',
    employment_type: 'Full-time',
    experience_required: '4+ years',
    job_url: 'https://example.test/jobs/7',
    current_ctc: '14 LPA',
    expected_ctc: '20 LPA',
    offered_ctc: null,
    applied_on: '2026-12-10',
    interview_date: '2026-12-28T11:00:00Z',
    follow_up_date: '2026-12-26',
    recruiter_name: 'Jordan Patel',
    recruiter_email: 'jordan@example.test',
    job_description: 'Line 1\nLine 2 <script>alert(1)</script>',
    notes: 'Review FastAPI architecture.',
    created_at: '2026-12-10T00:00:00Z',
    updated_at: '2026-12-15T00:00:00Z',
    history_entries: [
      {
        id: 2,
        event_type: 'status_changed',
        previous_status: 'Applied',
        new_status: 'Interview',
        summary: 'Status changed from Applied to Interview',
        created_at: '2026-12-15T00:00:00Z',
      },
      {
        id: 1,
        event_type: 'created',
        previous_status: null,
        new_status: 'Applied',
        summary: 'Application created with status Applied',
        created_at: '2026-12-10T00:00:00Z',
      },
    ],
  };

  function setup(detail$ = of(sampleDetail), routeId = '7') {
    const apiMock = {
      getJob: vi.fn(() => detail$),
      deleteJob: vi.fn(() => of(undefined)),
    };
    const dialogRefMock = { afterClosed: vi.fn(() => of(false)) } as unknown as MatDialogRef<unknown>;
    const dialogMock = {
      open: vi.fn(() => dialogRefMock),
    };

    TestBed.configureTestingModule({
      imports: [JobDetailPage],
      providers: [
        provideRouter([]),
        { provide: CareerApiService, useValue: apiMock },
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: convertToParamMap({ id: routeId }) } },
        },
      ],
    }).overrideComponent(JobDetailPage, {
      add: { providers: [{ provide: MatDialog, useValue: dialogMock }] },
    });

    const router = TestBed.inject(Router);
    const navigateSpy = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    const fixture = TestBed.createComponent(JobDetailPage);
    fixture.detectChanges();
    return { fixture, apiMock, dialogMock, dialogRefMock, navigateSpy };
  }

  it('renders full application details, safe JD text, and history entries', () => {
    const { fixture } = setup();
    const el = fixture.nativeElement as HTMLElement;

    expect(el.textContent).toContain('Senior Python Engineer');
    expect(el.textContent).toContain('Gamma Labs');
    expect(el.textContent).toContain('4+ years');
    expect(el.textContent).toContain('Jordan Patel');
    expect(el.textContent).toContain('jordan@example.test');
    expect(el.querySelector('[data-testid="detail-job-description"]')?.textContent).toContain(
      '<script>alert(1)</script>',
    );
    expect(el.querySelector('[data-testid="detail-job-description"] script')).toBeNull();
    expect(el.querySelectorAll('[data-testid="history-list"] li').length).toBe(2);
    expect(el.querySelector('[data-testid="edit-job-link"]')?.getAttribute('href')).toBe(
      '/jobs/7/edit',
    );
  });

  it('requires confirmation before deleting and navigates back to dashboard', () => {
    const { fixture, apiMock, dialogMock, dialogRefMock, navigateSpy } = setup();
    const deleteBtn = fixture.nativeElement.querySelector('[data-testid="delete-detail-btn"]') as HTMLButtonElement;

    (dialogRefMock.afterClosed as ReturnType<typeof vi.fn>).mockReturnValue(of(false));
    deleteBtn.click();
    expect(dialogMock.open).toHaveBeenCalledTimes(1);
    expect(apiMock.deleteJob).not.toHaveBeenCalled();

    (dialogRefMock.afterClosed as ReturnType<typeof vi.fn>).mockReturnValue(of(true));
    deleteBtn.click();
    expect(apiMock.deleteJob).toHaveBeenCalledWith(7);
    expect(navigateSpy).toHaveBeenCalledWith(['/dashboard']);
  });

  it('handles invalid ID and missing record errors cleanly', () => {
    const invalid = setup(of(sampleDetail), 'abc');
    expect(invalid.apiMock.getJob).not.toHaveBeenCalled();
    expect(invalid.fixture.nativeElement.querySelector('[role="alert"]')?.textContent).toContain(
      'Invalid job application ID',
    );

    TestBed.resetTestingModule();
    const notFound = setup(
      throwError(() => new ApiClientError('Job application not found', 404)),
      '999',
    );
    expect(notFound.fixture.nativeElement.querySelector('[role="alert"]')?.textContent).toContain(
      'Job application not found',
    );
  });
});
