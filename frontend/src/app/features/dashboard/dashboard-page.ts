import { DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { RouterLink } from '@angular/router';
import { forkJoin } from 'rxjs';

import {
  APPLICATION_STATUSES,
  ApplicationStatus,
  DashboardStats,
  FollowUpItem,
} from '../../core/models/job-application.model';
import { CareerApiService } from '../../core/services/career-api.service';
import { normalizeUtcTimestamp } from '../../shared/job-validators';
import { getStatusCssClass } from '../../shared/status-badge.util';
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
    ApplicationsList,
  ],
  templateUrl: './dashboard-page.html',
  styleUrl: './dashboard-page.scss',
})
export class DashboardPage implements OnInit {
  private readonly careerApi = inject(CareerApiService);

  protected readonly loading = signal(false);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly stats = signal<DashboardStats | null>(null);
  protected readonly followUps = signal<FollowUpItem[]>([]);
  protected readonly getStatusCssClass = getStatusCssClass;
  protected readonly normalizeUtcTimestamp = normalizeUtcTimestamp;

  protected readonly statusBreakdown = computed<StatusSummaryItem[]>(() => {
    const counts = this.stats()?.applications_by_status ?? {};
    return APPLICATION_STATUSES.map((status) => ({
      status,
      count: counts[status] ?? 0,
    }));
  });

  ngOnInit(): void {
    this.loadDashboard();
  }

  protected loadDashboard(): void {
    this.loading.set(true);
    this.errorMessage.set(null);

    forkJoin({
      stats: this.careerApi.getDashboardStats(),
      followUps: this.careerApi.getFollowUps(),
    }).subscribe({
      next: ({ stats, followUps }) => {
        this.stats.set(stats);
        this.followUps.set(followUps.items);
        this.loading.set(false);
      },
      error: (err: unknown) => {
        const message =
          err instanceof Error
            ? err.message
            : 'Unable to load dashboard data. Please try again.';
        this.errorMessage.set(message);
        this.loading.set(false);
      },
    });
  }
}
