export const APPLICATION_STATUSES = [
  'Saved',
  'Applied',
  'Assessment',
  'Interview',
  'HR Discussion',
  'Offer',
  'Rejected',
  'Withdrawn',
] as const;

export type ApplicationStatus = (typeof APPLICATION_STATUSES)[number];

export interface ApplicationHistoryEntry {
  id: number;
  event_type: string;
  previous_status: ApplicationStatus | null;
  new_status: ApplicationStatus | null;
  summary: string;
  created_at: string;
}

export interface JobApplicationFields {
  job_description?: string | null;
  location?: string | null;
  job_url?: string | null;
  employment_type?: string | null;
  experience_required?: string | null;
  current_ctc?: string | null;
  expected_ctc?: string | null;
  offered_ctc?: string | null;
  applied_on?: string | null;
  recruiter_name?: string | null;
  recruiter_email?: string | null;
  interview_date?: string | null;
  follow_up_date?: string | null;
  notes?: string | null;
}

export interface JobApplication extends JobApplicationFields {
  id: number;
  company: string;
  job_title: string;
  status: ApplicationStatus;
  created_at: string;
  updated_at: string;
}

export interface JobApplicationDetail extends JobApplication {
  history_entries: ApplicationHistoryEntry[];
}

export interface JobApplicationCreate extends JobApplicationFields {
  company: string;
  job_title: string;
  status?: ApplicationStatus;
}

export interface JobApplicationUpdate extends JobApplicationFields {
  company?: string;
  job_title?: string;
  status?: ApplicationStatus;
}

export interface JobApplicationListResponse {
  items: JobApplication[];
  total: number;
  page: number;
  page_size: number;
}

export interface JobListQuery {
  search?: string;
  status?: ApplicationStatus | '';
  sort_order?: 'asc' | 'desc';
  page?: number;
  page_size?: number;
}

export interface RecentAiActivityItem {
  id: number;
  analysis_type: string;
  job_application_id: number | null;
  created_at: string;
}

export interface DashboardStats {
  total_applications: number;
  applications_by_status: Record<string, number>;
  upcoming_interviews: JobApplication[];
  pending_follow_ups_count: number;
  recently_added: JobApplication[];
  recent_ai_activity: RecentAiActivityItem[];
}

export interface FollowUpItem {
  id: number;
  company: string;
  job_title: string;
  status: ApplicationStatus;
  follow_up_date: string;
  recruiter_name: string | null;
  recruiter_email: string | null;
  is_overdue: boolean;
}

export interface FollowUpsResponse {
  items: FollowUpItem[];
  total: number;
}
