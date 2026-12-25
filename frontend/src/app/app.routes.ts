import { Routes } from '@angular/router';

import { authGuard } from './core/auth/auth.guard';

export const routes: Routes = [
  { path: '', redirectTo: 'dashboard', pathMatch: 'full' },
  {
    path: 'login',
    loadComponent: () =>
      import('./features/auth/login-page').then((m) => m.LoginPage),
  },
  {
    path: 'dashboard',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/dashboard/dashboard-page').then((m) => m.DashboardPage),
  },
  {
    path: 'analyzer',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/analyzer/analyzer-page').then((m) => m.AnalyzerPage),
  },
  {
    path: 'agent',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/agent/agent-page').then((m) => m.AgentPage),
  },
  {
    path: 'jobs/new',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/jobs/job-form-page/job-form-page').then((m) => m.JobFormPage),
  },
  {
    path: 'jobs/:id',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/jobs/job-detail-page/job-detail-page').then((m) => m.JobDetailPage),
  },
  {
    path: 'jobs/:id/edit',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./features/jobs/job-form-page/job-form-page').then((m) => m.JobFormPage),
  },
  { path: '**', redirectTo: 'dashboard' },
];
