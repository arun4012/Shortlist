import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', redirectTo: 'dashboard', pathMatch: 'full' },
  {
    path: 'dashboard',
    loadComponent: () =>
      import('./features/dashboard/dashboard-page').then((m) => m.DashboardPage),
  },
  {
    path: 'analyzer',
    loadComponent: () =>
      import('./features/analyzer/analyzer-page').then((m) => m.AnalyzerPage),
  },
  {
    path: 'agent',
    loadComponent: () =>
      import('./features/agent/agent-page').then((m) => m.AgentPage),
  },
  {
    path: 'jobs/new',
    loadComponent: () =>
      import('./features/jobs/job-form-page/job-form-page').then((m) => m.JobFormPage),
  },
  {
    path: 'jobs/:id',
    loadComponent: () =>
      import('./features/jobs/job-detail-page/job-detail-page').then((m) => m.JobDetailPage),
  },
  {
    path: 'jobs/:id/edit',
    loadComponent: () =>
      import('./features/jobs/job-form-page/job-form-page').then((m) => m.JobFormPage),
  },
  { path: '**', redirectTo: 'dashboard' },
];
