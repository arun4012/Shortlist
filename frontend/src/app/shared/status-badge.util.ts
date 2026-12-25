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

const EVIDENCE_LABEL_MAP: Record<string, string> = {
  demonstrated_experience: 'Demonstrated',
  self_reported: 'Self-reported',
  currently_learning: 'Learning',
  insufficiently_evidenced: 'Insufficiently evidenced',
  not_evidenced: 'Not evidenced',
};

const EVIDENCE_CLASS_MAP: Record<string, string> = {
  demonstrated_experience: 'evidence-demonstrated',
  self_reported: 'evidence-self-reported',
  currently_learning: 'evidence-learning',
  insufficiently_evidenced: 'evidence-insufficient',
  not_evidenced: 'evidence-missing',
};

const ENUM_LABEL_MAP: Record<string, string> = {
  resume_match: 'Resume & JD Match',
  resume_jd_match: 'Resume & JD Match',
  jd_extraction: 'JD Extraction',
  job_preparation: 'Job Preparation',
  interview_prep: 'Interview Prep',
  technical: 'Technical',
  behavioural: 'Behavioural',
  behavioral: 'Behavioural',
  scenario: 'Scenario',
  skill_gap: 'Skill Gap',
  mixed: 'Mixed',
  awaiting_approval: 'Awaiting Approval',
  in_progress: 'In Progress',
  completed: 'Completed',
  rejected: 'Rejected',
  failed: 'Failed',
  running: 'Running',
  pending: 'Pending',
  approved: 'Approved',
};

const TOOL_LABEL_MAP: Record<string, string> = {
  list_job_applications: 'Applications lookup',
  get_job_application: 'Job details lookup',
  get_follow_ups: 'Follow-ups lookup',
  get_dashboard_stats: 'Dashboard summary',
  list_analysis_results: 'Analysis history',
  get_analysis_result: 'Match report lookup',
  search_career_documents: 'Career notes search',
  list_resumes: 'Resumes lookup',
  get_resume: 'Resume lookup',
  list_learning_tasks: 'Learning tasks lookup',
};

export function getStatusCssClass(status: string): string {
  return STATUS_CLASS_MAP[status as ApplicationStatus] ?? 'status-saved';
}

export function formatEvidenceLevel(level: string): string {
  return EVIDENCE_LABEL_MAP[level] ?? formatEnumLabel(level);
}

export function getEvidenceBadgeClass(level: string): string {
  return EVIDENCE_CLASS_MAP[level] ?? 'status-saved';
}

export function getScoreBadgeClass(score: number): string {
  if (score >= 4) {
    return 'score-strong';
  }
  if (score >= 3) {
    return 'score-solid';
  }
  return 'score-developing';
}

export function formatEnumLabel(value: string | null | undefined): string {
  if (!value) {
    return 'General';
  }
  const normalized = value.trim().toLowerCase();
  if (ENUM_LABEL_MAP[normalized]) {
    return ENUM_LABEL_MAP[normalized];
  }
  return normalized
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function formatToolName(toolName: string): string {
  if (TOOL_LABEL_MAP[toolName]) {
    return TOOL_LABEL_MAP[toolName];
  }
  return formatEnumLabel(toolName);
}

export function isSafeMailtoEmail(email: string | null | undefined): boolean {
  if (!email) {
    return false;
  }
  return /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim());
}

export function getUrlHostname(url: string | null | undefined): string | null {
  if (!url) {
    return null;
  }
  try {
    return new URL(url.trim()).hostname.replace(/^www\./i, '');
  } catch {
    return null;
  }
}

export function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false;
  }
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

export function safeScrollIntoView(
  element: HTMLElement | null | undefined,
  block: ScrollLogicalPosition = 'start',
): void {
  if (element && typeof element.scrollIntoView === 'function') {
    element.scrollIntoView({
      behavior: prefersReducedMotion() ? 'auto' : 'smooth',
      block,
    });
  }
}
