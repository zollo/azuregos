export type UserRole = "super_admin" | "admin" | "portal_admin" | "end_user";
export type AuthProvider = "local" | "oidc" | "saml";

export interface User {
  id: string;
  email: string;
  display_name: string;
  role: UserRole;
  provider: AuthProvider;
  is_active: boolean;
  created_at: string;
  /** Portals a portal admin may edit (empty for other roles). */
  portal_ids: string[];
}

export interface Token {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Category {
  id: string;
  name: string;
  slug: string;
  description: string;
  icon: string;
  sort_order: number;
  portal_count?: number;
  created_at: string;
}

export type FieldType =
  | "text"
  | "textarea"
  | "number"
  | "select"
  | "multiselect"
  | "date"
  | "checkbox"
  | "email";

export interface FieldDefinition {
  name: string;
  label: string;
  type: FieldType;
  required: boolean;
  placeholder: string;
  help_text: string;
  options: string[];
  default: string | null;
  ado_field_ref: string | null;
}

export interface Portal {
  id: string;
  slug: string;
  name: string;
  description: string;
  icon: string;
  category_id: string | null;
  category_name: string | null;
  ado_project: string | null;
  work_item_type: string;
  area_path: string | null;
  effective_icon: string;
  fields: FieldDefinition[];
  is_active: boolean;
  created_at: string;
}

export interface PortalSummary {
  id: string;
  slug: string;
  name: string;
  description: string;
  icon: string;
  category_name: string | null;
}

export interface CatalogGroup {
  category: string;
  icon: string;
  description: string;
  sort_order: number;
  portals: PortalSummary[];
}

export type SyncStatus = "pending" | "syncing" | "synced" | "failed";

export interface Ticket {
  id: string;
  portal_id: string;
  title: string;
  description: string;
  field_values: Record<string, unknown>;
  submitter_email: string;
  ado_work_item_id: number | null;
  ado_url: string | null;
  ado_state: string | null;
  sync_status: SyncStatus;
  sync_attempts: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface TicketComment {
  id: number;
  text: string;
  author: string;
  author_email: string | null;
  created_at: string;
}

export interface TicketListItem {
  id: string;
  title: string;
  portal_id: string;
  submitter_email: string;
  ado_work_item_id: number | null;
  ado_url: string | null;
  ado_state: string | null;
  sync_status: SyncStatus;
  created_at: string;
}

export interface AuthProviders {
  local: boolean;
  oidc: boolean;
  saml: boolean;
  oidc_label?: string;
  saml_label?: string;
}

// ── Single sign-on settings (super admins) ───────────────────────────────
export type SsoSource = "database" | "environment" | "none";

export interface OidcSettingsValues {
  enabled: boolean;
  discovery_url: string;
  client_id: string;
  client_secret_set: boolean;
  redirect_uri: string;
  scopes: string;
  button_label: string;
}

export interface OidcStoredSettings extends OidcSettingsValues {
  updated_at: string;
  updated_by: string | null;
}

export interface OidcSettingsStatus {
  source: SsoSource;
  enabled: boolean;
  configured: boolean;
  stored: OidcStoredSettings | null;
  environment: OidcSettingsValues;
  effective_redirect_uri: string;
  default_redirect_uri: string;
  error: string | null;
}

export interface OidcTestResult {
  ok: boolean;
  issuer: string | null;
  authorization_endpoint: string | null;
  error: string | null;
}

export interface SamlSettingsValues {
  enabled: boolean;
  metadata_url: string;
  metadata_xml: string;
  sp_entity_id: string;
  acs_url: string;
  sp_x509_cert: string;
  sp_private_key_set: boolean;
  email_attribute: string;
  name_attribute: string;
  button_label: string;
}

export interface SamlStoredSettings extends SamlSettingsValues {
  updated_at: string;
  updated_by: string | null;
}

export interface SamlSettingsStatus {
  source: SsoSource;
  enabled: boolean;
  configured: boolean;
  stored: SamlStoredSettings | null;
  environment: SamlSettingsValues;
  effective_acs_url: string;
  effective_sp_entity_id: string;
  default_acs_url: string;
  error: string | null;
}

export interface SamlTestResult {
  ok: boolean;
  idp_entity_id: string | null;
  sso_url: string | null;
  error: string | null;
}

export interface AdoProject {
  id: string;
  name: string;
}

export interface AdoProjectsResponse {
  configured: boolean;
  default_project?: string | null;
  projects: AdoProject[];
  error: string | null;
}

export interface AdoWorkItemType {
  name: string;
  reference_name: string;
}

export interface AdoWorkItemTypesResponse {
  configured: boolean;
  work_item_types: AdoWorkItemType[];
  error: string | null;
}

export interface AdoAreaPathsResponse {
  configured: boolean;
  area_paths: string[];
  error: string | null;
}

export type AdoConnectionSource = "database" | "environment" | "none";

export interface AdoConnectionValues {
  org_url: string;
  default_project: string;
  pat_set: boolean;
}

export interface AdoStoredConnection extends AdoConnectionValues {
  updated_at: string;
  updated_by: string | null;
}

export interface AdoConnectionStatus {
  source: AdoConnectionSource;
  configured: boolean;
  stored: AdoStoredConnection | null;
  environment: AdoConnectionValues;
  error: string | null;
}

export interface AdoConnectionTestResult {
  ok: boolean;
  project_count: number;
  error: string | null;
}

export interface BuildInfo {
  name: string;
  version: string;
  git_commit: string;
  build_time: string;
  environment: string;
  ado_configured: boolean;
  ado_source?: AdoConnectionSource;
}

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  created_at: string;
  last_used_at: string | null;
  // Only in the response that creates the key.
  key?: string;
}
