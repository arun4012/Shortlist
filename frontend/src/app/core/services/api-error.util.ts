import { HttpErrorResponse } from '@angular/common/http';

interface FastApiValidationIssue {
  loc?: Array<string | number>;
  msg?: string;
}

function looksLikeHtmlOrMarkup(text: string): boolean {
  const trimmed = text.trimStart().toLowerCase();
  return (
    trimmed.startsWith('<!doctype') ||
    trimmed.startsWith('<html') ||
    trimmed.startsWith('<head') ||
    trimmed.startsWith('<body') ||
    /<html[\s>]/i.test(trimmed)
  );
}

export function extractApiErrorMessage(error: unknown): string {
  if (!(error instanceof HttpErrorResponse)) {
    return 'An unexpected error occurred. Please try again.';
  }

  if (error.status === 0) {
    return 'Unable to reach the server. Wait a moment and retry, or confirm the API is running.';
  }

  const payload = error.error;

  if (payload && typeof payload === 'object' && 'error' in payload) {
    const inner = (payload as { error: unknown }).error;
    if (inner instanceof SyntaxError) {
      return 'Received an unexpected non-JSON response from the server. Check the API URL configuration and retry.';
    }
  }

  if (typeof payload === 'string' && payload.trim()) {
    if (looksLikeHtmlOrMarkup(payload)) {
      return 'Received an unexpected response from the server. Check the API URL configuration and retry.';
    }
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

  if (error.message && /http failure during parsing/i.test(error.message)) {
    return 'Received an unexpected non-JSON response from the server. Check the API URL configuration and retry.';
  }

  return error.message || `Request failed with status ${error.status}.`;
}
