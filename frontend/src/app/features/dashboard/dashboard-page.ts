import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { RouterLink } from '@angular/router';
import { catchError, forkJoin, of } from 'rxjs';

import {
  APPLICATION_STATUSES,
  ApplicationStatus,
  DashboardStats,
  FollowUpItem,
} from '../../core/models/job-application.model';
import { extractApiErrorMessage } from '../../core/services/api-error.util';
import { CareerApiService } from '../../core/services/career-api.service';
import { FeedbackBanner } from '../../shared/feedback-banner/feedback-banner';
import { normalizeUtcTimestamp } from '../../shared/job-validators';
import {
  formatEnumLabel,
  getStatusCssClass,
  isSafeMailtoEmail,
} from '../../shared/status-badge.util';
import { ApplicationsList } from './applications-list/applications-list';

interface StatusSummaryItem {
  status: ApplicationStatus;
  count: number;
}

@Component({
  selector: 'app-dashboard-page',
  imports: [
    DatePipe,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatProgressBarModule,
    FeedbackBanner,
    ApplicationsList,
  ],
  templateUrl: './dashboard-page.html',
  styleUrl: './dashboard-page.scss',
})
export class DashboardPage implements OnInit {
  private readonly careerApi = inject(CareerApiService);

  protected readonly loading = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly followUpsError = signal<string | null>(null);
  protected readonly stats = signal<DashboardStats | null>(null);
  protected readonly followUps = signal<FollowUpItem[]>([]);
  protected readonly lastUpdated = signal<Date | null>(null);
  protected readonly selectedStatus = signal<ApplicationStatus | ''>('');

  protected readonly getStatusCssClass = getStatusCssClass;
  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;
  protected readonly formatEnumLabel = formatEnumLabel;
  protected readonly isSafeMailtoEmail = isSafeMailtoEmail;

  protected readonly statusBreakdown = computed<StatusSummaryItem[]>(() => {
    const counts = this.stats()?.applications_by_status ?? {};
    return APPLICATION_STATUSES.map((status) => ({
      status,
      count: counts[status] ?? 0,
    }));
  });

  protected readonly overdueFollowUpsCount = computed(
    () => this.followUps().filter((item) => item.is_overdue).length,
  );

  ngOnInit(): void {
    this.loadDashboard();
  }

  protected toggleStatusFilter(status: ApplicationStatus): void {
    this.selectedStatus.update((current) => (current === status ? '' : status));
  }

  protected loadDashboard(): void {
    this.loading.set(true);
    this.errorMessage.set(null);
    this.followUpsError.set(null);

    forkJoin({
      stats: this.careerApi.getDashboardStats().pipe(
        catchError((err: unknown) => {
          this.errorMessage.set(this.resolveError(err, 'Unable to load dashboard summary.'));
          return of(null);
        }),
      ),
      followUps: this.careerApi.getFollowUps().pipe(
        catchError((err: unknown) => {
          this.followUpsError.set(this.resolveError(err, 'Unable to load pending follow-ups.'));
          return of(null);
        }),
      ),
    }).subscribe(({ stats, followUps }) => {
      if (stats !== null) {
        this.stats.set(stats);
      }
      if (followUps !== null) {
        this.followUps.set(followUps.items);
      }
      if (stats !== null || followUps !== null) {
        this.lastUpdated.set(new Date());
      }
      this.loading.set(false);
    });
  }

  private resolveError(err: unknown, fallback: string): string {
    if (err instanceof Error && err.message && !(err as { status?: number }).status && err.name === 'ApiClientError') {
      return err.message;
    }
    if (err instanceof Error && err.name === 'ApiClientError') {
      return err.message;
    }
    return extractApiErrorMessage(err) || fallback;
  }
}
