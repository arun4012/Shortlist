import { environment } from '../../../environments/environment';

export interface AppSettings {
  readonly displayName: string;
  readonly apiBaseUrl: string;
}

/**
 * Single frontend location for the application display name and API base URL.
 */
export const APP_SETTINGS: AppSettings = {
  displayName: 'Shortlist',
  apiBaseUrl: environment.apiBaseUrl,
};
