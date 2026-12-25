import { AbstractControl, ValidationErrors, ValidatorFn } from '@angular/forms';

const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export const MIN_DATE_YEAR = 2000;
export const MAX_DATE_YEAR = new Date().getFullYear() + 5;

export function dateYearRangeValidator(
  minYear = MIN_DATE_YEAR,
  maxYear = MAX_DATE_YEAR,
): ValidatorFn {
  return (control: AbstractControl): ValidationErrors | null => {
    const value = control.value;
    if (typeof value !== 'string' || !value.trim()) {
      return null;
    }
    const match = /^(\d+)-\d{2}-\d{2}/.exec(value.trim());
    if (!match) {
      return { invalidDateYear: { minYear, maxYear } };
    }
    const year = Number(match[1]);
    if (!Number.isInteger(year) || match[1].length !== 4 || year < minYear || year > maxYear) {
      return { invalidDateYear: { minYear, maxYear } };
    }
    return null;
  };
}

export function nonBlankValidator(): ValidatorFn {
  return (control: AbstractControl): ValidationErrors | null => {
    const value = control.value;
    if (typeof value !== 'string' || !value.trim()) {
      return { required: true };
    }
    return null;
  };
}

export function isSafeHttpUrl(value: string | null | undefined): boolean {
  if (!value) {
    return false;
  }
  try {
    const parsed = new URL(value.trim());
    return (parsed.protocol === 'http:' || parsed.protocol === 'https:') && Boolean(parsed.host);
  } catch {
    return false;
  }
}

export function httpUrlValidator(): ValidatorFn {
  return (control: AbstractControl): ValidationErrors | null => {
    const value = control.value;
    if (typeof value !== 'string' || !value.trim()) {
      return null;
    }
    return isSafeHttpUrl(value) ? null : { invalidUrl: true };
  };
}

export function optionalEmailValidator(): ValidatorFn {
  return (control: AbstractControl): ValidationErrors | null => {
    const value = control.value;
    if (typeof value !== 'string' || !value.trim()) {
      return null;
    }
    return EMAIL_PATTERN.test(value.trim()) ? null : { invalidEmail: true };
  };
}

export function toNullableString(value: string | null | undefined): string | null {
  if (typeof value !== 'string') {
    return null;
  }
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

export function toDatetimeLocalValue(isoValue: string | null | undefined): string {
  if (!isoValue) {
    return '';
  }
  const date = new Date(isoValue);
  if (Number.isNaN(date.getTime())) {
    return '';
  }
  const pad = (n: number) => String(n).padStart(2, '0');
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

export function toIsoUtcOrNull(localValue: string | null | undefined): string | null {
  if (!localValue || !localValue.trim()) {
    return null;
  }
  const date = new Date(localValue);
  if (Number.isNaN(date.getTime())) {
    return null;
  }
  return date.toISOString();
}

export function normalizeUtcTimestamp(isoValue: string | null | undefined): string | null {
  if (!isoValue) {
    return null;
  }
  const trimmed = isoValue.trim();
  if (!trimmed) {
    return null;
  }
  const hasOffset = /(?:Z|[+-]\d{2}:\d{2})$/i.test(trimmed);
  return hasOffset ? trimmed : `${trimmed}Z`;
}
