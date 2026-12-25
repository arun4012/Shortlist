import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { DashboardStats, FollowUpsResponse } from '../../core/models/job-application.model';
import { ApiClientError, CareerApiService } from '../../core/services/career-api.service';
import { DashboardPage } from './dashboard-page';

describe('DashboardPage', () => {
  const emptyStats: DashboardStats = {
    total_applications: 0,
    applications_by_status: {
      Saved: 0,
      Applied: 0,
      Assessment: 0,
      Interview: 0,
      'HR Discussion': 0,
      Offer: 0,
      Rejected: 0,
      Withdrawn: 0,
    },
    upcoming_interviews: [],
    pending_follow_ups_count: 0,
    recently_added: [],
    recent_ai_activity: [],
  };

  const emptyFollowUps: FollowUpsResponse = { items: [], total: 0 };

  function setup(stats$ = of(emptyStats), followUps$ = of(emptyFollowUps)) {
    const apiMock = {
      getDashboardStats: vi.fn(() => stats$),
      getFollowUps: vi.fn(() => followUps$),
      listJobs: vi.fn(() => of({ items: [], total: 0, page: 1, page_size: 10 })),
      deleteJob: vi.fn(() => of(undefined)),
    };

    TestBed.configureTestingModule({
      imports: [DashboardPage],
      providers: [provideRouter([]), { provide: CareerApiService, useValue: apiMock }],
    });

    const fixture = TestBed.createComponent(DashboardPage);
    fixture.detectChanges();
    return { fixture, apiMock };
  }

  it('renders empty states when there are no applications or follow-ups', () => {
    const { fixture } = setup();
    const el = fixture.nativeElement as HTMLElement;

    expect(el.querySelector('[data-testid="total-applications"]')?.textContent?.trim()).toBe('0');
    expect(el.querySelector('.onboarding-card')).not.toBeNull();
    expect(el.textContent).toContain('No upcoming interviews scheduled.');
    expect(el.textContent).toContain('No pending follow-ups.');
    expect(el.textContent).toContain('No job applications saved yet.');
    expect(el.querySelector('[data-testid="ai-activity-empty"]')?.textContent).toContain(
      'resume match',
    );
    expect(el.querySelector('[data-testid="ai-activity-empty"]')?.textContent).not.toContain(
      'Module 2',
    );
  });

  it('renders populated stats, interviews, overdue follow-ups, and recent applications', () => {
    const populatedStats: DashboardStats = {
      total_applications: 3,
      applications_by_status: {
        ...emptyStats.applications_by_status,
        Applied: 1,
        Interview: 1,
        Offer: 1,
      },
      upcoming_interviews: [
        {
          id: 1,
          company: 'Alpha Corp',
          job_title: 'Backend Engineer',
          status: 'Interview',
          interview_date: '2026-12-30T10:00:00Z',
          created_at: '2026-12-20T00:00:00Z',
          updated_at: '2026-12-20T00:00:00Z',
        },
      ],
      pending_follow_ups_count: 1,
      recently_added: [
        {
          id: 2,
          company: 'Beta AI',
          job_title: 'ML Engineer',
          status: 'Applied',
          applied_on: '2026-12-22',
          created_at: '2026-12-22T00:00:00Z',
          updated_at: '2026-12-22T00:00:00Z',
        },
      ],
      recent_ai_activity: [],
    };

    const populatedFollowUps: FollowUpsResponse = {
      total: 1,
      items: [
        {
          id: 1,
          company: 'Alpha Corp',
          job_title: 'Backend Engineer',
          status: 'Interview',
          follow_up_date: '2026-12-21',
          recruiter_name: 'Sam Lee',
          recruiter_email: 'sam@example.test',
          is_overdue: true,
        },
      ],
    };

    const { fixture } = setup(of(populatedStats), of(populatedFollowUps));
    const el = fixture.nativeElement as HTMLElement;

    expect(el.querySelector('[data-testid="total-applications"]')?.textContent?.trim()).toBe('3');
    expect(el.querySelectorAll('.status-chip').length).toBe(8);
    expect(el.querySelector('[data-testid="upcoming-interviews-count"]')?.textContent?.trim()).toBe('1');
    expect(el.querySelector('[data-testid="pending-follow-ups-count"]')?.textContent?.trim()).toBe('1');
    expect(el.textContent).toContain('1 overdue');

    const interviewText = el.querySelector('[data-testid="upcoming-interviews-list"]')?.textContent ?? '';
    expect(interviewText).toContain('Backend Engineer');
    expect(interviewText).toContain('Alpha Corp');

    const followUpText = el.querySelector('[data-testid="follow-ups-list"]')?.textContent ?? '';
    expect(followUpText).toContain('Sam Lee');
    expect(followUpText).toContain('sam@example.test');
    expect(followUpText).toContain('Overdue');

    const recentText = el.querySelector('[data-testid="recently-added-list"]')?.textContent ?? '';
    expect(recentText).toContain('ML Engineer');
    expect(recentText).toContain('Beta AI');
  });

  it('shows error alert when loading fails and retries on click', () => {
    const { fixture, apiMock } = setup(
      throwError(() => new ApiClientError('Backend unavailable', 0)),
      of(emptyFollowUps),
    );
    const el = fixture.nativeElement as HTMLElement;

    expect(el.querySelector('[role="alert"]')?.textContent).toContain('Backend unavailable');

    apiMock.getDashboardStats.mockReturnValue(of(emptyStats));
    const retryButton = el.querySelector('[role="alert"] button') as HTMLButtonElement;
    retryButton.click();
    fixture.detectChanges();

    expect(apiMock.getDashboardStats).toHaveBeenCalledTimes(2);
    expect(el.querySelector('[role="alert"]')).toBeNull();
    expect(el.querySelector('[data-testid="total-applications"]')?.textContent?.trim()).toBe('0');
  });
});
