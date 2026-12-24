import { HttpErrorResponse } from '@angular/common/http';

interface FastApiValidationIssue {
  loc?: Array<string | number>;
  msg?: string;
}

export function extractApiErrorMessage(error: unknown): string {
  if (!(error instanceof HttpErrorResponse)) {
    return 'An unexpected error occurred. Please try again.';
  }

  if (error.status === 0) {
    return 'Unable to reach the backend server. Ensure the API is running.';
  }

  const payload = error.error;
  if (typeof payload === 'string' && payload.trim()) {
    return payload.trim();
  }

  if (payload && typeof payload === 'object' && 'detail' in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === 'string' && detail.trim()) {
      return detail.trim();
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const messages = detail
        .map((issue: FastApiValidationIssue) => {
          const field = issue.loc?.[issue.loc.length - 1];
          if (field && issue.msg) {
            return `${String(field)}: ${issue.msg}`;
          }
          return issue.msg ?? '';
        })
        .filter(Boolean);
      if (messages.length > 0) {
        return messages.join('; ');
      }
    }
  }

  return error.message || `Request failed with status ${error.status}.`;
}
