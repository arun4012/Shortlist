import { DatePipe } from '@angular/common';
import {
  Component,
  DestroyRef,
  OnInit,
  computed,
  effect,
  inject,
  model,
  output,
  signal,
  untracked,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormControl, ReactiveFormsModule } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatPaginatorModule, PageEvent } from '@angular/material/paginator';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatTableModule } from '@angular/material/table';
import { RouterLink } from '@angular/router';
import {
  Subject,
  catchError,
  debounceTime,
  distinctUntilChanged,
  of,
  switchMap,
} from 'rxjs';

import {
  APPLICATION_STATUSES,
  ApplicationStatus,
  JobApplication,
} from '../../../core/models/job-application.model';
import { extractApiErrorMessage } from '../../../core/services/api-error.util';
import { CareerApiService } from '../../../core/services/career-api.service';
import {
  ConfirmDialog,
  ConfirmDialogData,
} from '../../../shared/confirm-dialog/confirm-dialog';
import { FeedbackBanner } from '../../../shared/feedback-banner/feedback-banner';
import { getStatusCssClass } from '../../../shared/status-badge.util';

@Component({
  selector: 'app-applications-list',
  imports: [
    DatePipe,
    ReactiveFormsModule,
    RouterLink,
    MatButtonModule,
    MatCardModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatPaginatorModule,
    MatProgressBarModule,
    MatSelectModule,
    MatSnackBarModule,
    MatTableModule,
    FeedbackBanner,
  ],
  templateUrl: './applications-list.html',
  styleUrl: './applications-list.scss',
})
export class ApplicationsList implements OnInit {
  private readonly careerApi = inject(CareerApiService);
  private readonly dialog = inject(MatDialog);
  private readonly snackBar = inject(MatSnackBar);
  private readonly destroyRef = inject(DestroyRef);
  private readonly loadTrigger$ = new Subject<void>();
  private initialized = false;
  private lastLoadedStatus: ApplicationStatus | '' = '';

  readonly statusFilter = model<ApplicationStatus | ''>('');
  readonly applicationsChanged = output<void>();

  protected readonly statuses = APPLICATION_STATUSES;
  protected readonly displayedColumns = [
    'company',
    'job_title',
    'status',
    'applied_on',
    'follow_up_date',
    'actions',
  ];
  protected readonly pageSizeOptions = [5, 10, 20, 50];
  protected readonly getStatusCssClass = getStatusCssClass;

  protected readonly searchControl = new FormControl('', { nonNullable: true });
  protected readonly sortOrder = signal<'asc' | 'desc'>('desc');
  protected readonly page = signal(1);
  protected readonly pageSize = signal(10);

  protected readonly items = signal<JobApplication[]>([]);
  protected readonly total = signal(0);
  protected readonly loading = signal(false);
  protected readonly deletingId = signal<number | null>(null);
  protected readonly errorMessage = signal<string | null>(null);
  protected readonly hasSearchOrStatus = signal(false);
  protected readonly canClearFilters = computed(
    () => this.hasSearchOrStatus() || Boolean(this.statusFilter()),
  );

  constructor() {
    effect(() => {
      const nextStatus = this.statusFilter();
      if (!this.initialized || nextStatus === this.lastLoadedStatus) {
        return;
      }
      untracked(() => {
        this.page.set(1);
        this.loadApplications();
      });
    });
  }

  ngOnInit(): void {
    this.initialized = true;

    this.loadTrigger$
      .pipe(
        switchMap(() => {
          const currentStatus = this.statusFilter();
          this.lastLoadedStatus = currentStatus;
          this.loading.set(true);
          this.errorMessage.set(null);
          return this.careerApi
            .listJobs({
              search: this.searchControl.value,
              status: currentStatus,
              sort_order: this.sortOrder(),
              page: this.page(),
              page_size: this.pageSize(),
            })
            .pipe(
              catchError((err: unknown) => {
                const message =
                  err instanceof Error && err.name === 'ApiClientError'
                    ? err.message
                    : extractApiErrorMessage(err);
                this.errorMessage.set(message);
                this.loading.set(false);
                return of(null);
              }),
            );
        }),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((response) => {
        if (!response) {
          return;
        }
        this.items.set(response.items);
        this.total.set(response.total);
        this.loading.set(false);
      });

    this.searchControl.valueChanges
      .pipe(
        debounceTime(300),
        distinctUntilChanged(),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((value) => {
        this.hasSearchOrStatus.set(Boolean(value.trim()) || Boolean(this.statusFilter()));
        this.page.set(1);
        this.loadApplications();
      });

    this.loadApplications();
  }

  protected loadApplications(): void {
    this.loadTrigger$.next();
  }

  protected onStatusFilterChange(status: ApplicationStatus | ''): void {
    this.statusFilter.set(status);
    this.lastLoadedStatus = status;
    this.hasSearchOrStatus.set(Boolean(this.searchControl.value.trim()) || Boolean(status));
    this.page.set(1);
    this.loadApplications();
  }

  protected onSortOrderChange(order: 'asc' | 'desc'): void {
    this.sortOrder.set(order);
    this.page.set(1);
    this.loadApplications();
  }

  protected onPageChange(event: PageEvent): void {
    this.page.set(event.pageIndex + 1);
    this.pageSize.set(event.pageSize);
    this.loadApplications();
  }

  protected clearFilters(): void {
    this.searchControl.setValue('', { emitEvent: false });
    this.statusFilter.set('');
    this.lastLoadedStatus = '';
    this.hasSearchOrStatus.set(false);
    this.page.set(1);
    this.loadApplications();
  }

  protected confirmDelete(job: JobApplication): void {
    const dialogData: ConfirmDialogData = {
      title: 'Delete application?',
      message: `Remove "${job.job_title}" at ${job.company}? This also deletes its application history. This action cannot be undone.`,
      confirmLabel: 'Delete',
      cancelLabel: 'Cancel',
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
      .subscribe((confirmed) => {
        if (confirmed) {
          this.deleteApplication(job.id);
        }
      });
  }

  private deleteApplication(jobId: number): void {
    this.deletingId.set(jobId);
    this.errorMessage.set(null);

    this.careerApi.deleteJob(jobId).subscribe({
      next: () => {
        this.deletingId.set(null);
        // Step back one page if the last remaining item on a later page was deleted.
        if (this.items().length === 1 && this.page() > 1) {
          this.page.update((current) => current - 1);
        }
        this.snackBar.open('Application deleted.', 'Dismiss', { duration: 3000 });
        this.loadApplications();
        this.applicationsChanged.emit();
      },
      error: (err: unknown) => {
        this.deletingId.set(null);
        const message =
          err instanceof Error && err.name === 'ApiClientError'
            ? err.message
            : extractApiErrorMessage(err);
        this.errorMessage.set(message);
      },
    });
  }
}
