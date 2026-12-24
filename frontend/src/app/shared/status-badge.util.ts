import { ApplicationStatus } from '../core/models/job-application.model';

const STATUS_CLASS_MAP: Record<ApplicationStatus, string> = {
  Saved: 'status-saved',
  Applied: 'status-applied',
  Assessment: 'status-assessment',
  Interview: 'status-interview',
  'HR Discussion': 'status-hr',
  Offer: 'status-offer',
  Rejected: 'status-rejected',
  Withdrawn: 'status-withdrawn',
};

export function getStatusCssClass(status: string): string {
  return STATUS_CLASS_MAP[status as ApplicationStatus] ?? 'status-saved';
}
