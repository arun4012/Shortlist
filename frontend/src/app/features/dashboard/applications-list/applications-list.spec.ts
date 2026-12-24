import { TestBed } from '@angular/core/testing';
import { MatDialog, MatDialogRef } from '@angular/material/dialog';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import {
  JobApplication,
  JobApplicationListResponse,
} from '../../../core/models/job-application.model';
import { ApiClientError, CareerApiService } from '../../../core/services/career-api.service';
import { ApplicationsList } from './applications-list';

describe('ApplicationsList', () => {
  const sampleJob: JobApplication = {
    id: 1,
    company: 'Alpha Corp',
    job_title: 'Backend Engineer',
    status: 'Interview',
    applied_on: '2026-12-15',
    follow_up_date: '2026-12-27',
    created_at: '2026-12-15T00:00:00Z',
    updated_at: '2026-12-16T00:00:00Z',
  };

  function setup(listResponse: JobApplicationListResponse = { items: [sampleJob], total: 1, page: 1, page_size: 10 }) {
    const apiMock = {
      listJobs: vi.fn(() => of(listResponse)),
      deleteJob: vi.fn(() => of(undefined)),
    };
    const dialogRefMock = { afterClosed: vi.fn(() => of(false)) } as unknown as MatDialogRef<unknown>;
    const dialogMock = {
      open: vi.fn(() => dialogRefMock),
    };

    TestBed.configureTestingModule({
      imports: [ApplicationsList],
      providers: [provideRouter([]), { provide: CareerApiService, useValue: apiMock }],
    }).overrideComponent(ApplicationsList, {
      add: { providers: [{ provide: MatDialog, useValue: dialogMock }] },
    });

    const fixture = TestBed.createComponent(ApplicationsList);
    fixture.detectChanges();
    return { fixture, apiMock, dialogMock, dialogRefMock };
  }

  afterEach(() => {
    vi.useRealTimers();
  });

  it('loads and displays saved applications', () => {
    const { fixture, apiMock } = setup();
    const el = fixture.nativeElement as HTMLElement;

    expect(apiMock.listJobs).toHaveBeenCalledWith({
      search: '',
      status: '',
      sort_order: 'desc',
      page: 1,
      page_size: 10,
    });
    expect(el.textContent).toContain('Alpha Corp');
    expect(el.textContent).toContain('Backend Engineer');
    expect(el.textContent).toContain('Interview');
  });

  it('combines debounced search, status filter, sort order, and resets page to 1', () => {
    vi.useFakeTimers();
    const { fixture, apiMock } = setup({
      items: [sampleJob],
      total: 25,
      page: 1,
      page_size: 10,
    });

    const comp = fixture.componentInstance as unknown as {
      page: { set(v: number): void };
      onStatusFilterChange(status: string): void;
      onSortOrderChange(order: 'asc' | 'desc'): void;
      searchControl: { setValue(v: string): void };
      onPageChange(event: { pageIndex: number; pageSize: number; length: number }): void;
    };

    comp.onPageChange({ pageIndex: 2, pageSize: 10, length: 25 });
    expect(apiMock.listJobs).toHaveBeenLastCalledWith(
      expect.objectContaining({ page: 3, page_size: 10 }),
    );

    comp.searchControl.setValue('alpha');
    vi.advanceTimersByTime(300);
    expect(apiMock.listJobs).toHaveBeenLastCalledWith(
      expect.objectContaining({ search: 'alpha', page: 1 }),
    );

    comp.onStatusFilterChange('Interview');
    comp.onSortOrderChange('asc');
    expect(apiMock.listJobs).toHaveBeenLastCalledWith({
      search: 'alpha',
      status: 'Interview',
      sort_order: 'asc',
      page: 1,
      page_size: 10,
    });
  });

  it('does not delete when confirmation dialog is cancelled', () => {
    const { fixture, apiMock, dialogMock, dialogRefMock } = setup();
    (dialogRefMock.afterClosed as ReturnType<typeof vi.fn>).mockReturnValue(of(false));

    const deleteBtn = fixture.nativeElement.querySelector('[data-testid="delete-job-1"]') as HTMLButtonElement;
    deleteBtn.click();

    expect(dialogMock.open).toHaveBeenCalledTimes(1);
    expect(apiMock.deleteJob).not.toHaveBeenCalled();
  });

  it('deletes, emits applicationsChanged, and steps back a page when deleting last item on page > 1', () => {
    const { fixture, apiMock, dialogMock, dialogRefMock } = setup({
      items: [sampleJob],
      total: 11,
      page: 2,
      page_size: 10,
    });
    const comp = fixture.componentInstance as unknown as {
      page: { set(v: number): void; (): number };
      applicationsChanged: { subscribe(fn: () => void): void };
    };
    const changedSpy = vi.fn();
    comp.applicationsChanged.subscribe(changedSpy);

    comp.page.set(2);
    (dialogRefMock.afterClosed as ReturnType<typeof vi.fn>).mockReturnValue(of(true));

    const deleteBtn = fixture.nativeElement.querySelector('[data-testid="delete-job-1"]') as HTMLButtonElement;
    deleteBtn.click();

    expect(dialogMock.open).toHaveBeenCalledTimes(1);
    expect(apiMock.deleteJob).toHaveBeenCalledWith(1);
    expect(changedSpy).toHaveBeenCalledTimes(1);
    expect(comp.page()).toBe(1);
  });

  it('shows empty and error states with working retry', () => {
    const { fixture, apiMock } = setup({ items: [], total: 0, page: 1, page_size: 10 });
    expect(fixture.nativeElement.querySelector('[data-testid="applications-empty"]')?.textContent).toContain(
      'No job applications saved yet.',
    );

    apiMock.listJobs.mockReturnValue(throwError(() => new ApiClientError('Server error', 500)));
    (fixture.componentInstance as unknown as { loadApplications(): void }).loadApplications();
    fixture.detectChanges();

    const alert = fixture.nativeElement.querySelector('[role="alert"]');
    expect(alert?.textContent).toContain('Server error');

    apiMock.listJobs.mockReturnValue(of({ items: [sampleJob], total: 1, page: 1, page_size: 10 }));
    (alert.querySelector('button') as HTMLButtonElement).click();
    fixture.detectChanges();

    expect(fixture.nativeElement.querySelector('[role="alert"]')).toBeNull();
    expect(fixture.nativeElement.textContent).toContain('Alpha Corp');
  });
});
