export type ApiFailureKind = "unavailable" | "unauthorized" | "server" | "client";

export class ApiRequestError extends Error {
  readonly kind: ApiFailureKind;
  readonly status: number | null;
  readonly path: string;

  constructor(path: string, status: number | null, message?: string) {
    super(message || (status == null ? `API ${path} is unavailable` : `API ${path} failed: ${status}`));
    this.name = "ApiRequestError";
    this.path = path;
    this.status = status;
    if (status == null) this.kind = "unavailable";
    else if (status === 401 || status === 403) this.kind = "unauthorized";
    else if (status >= 500) this.kind = "server";
    else this.kind = "client";
  }
}

export function apiFailureKind(error: unknown): ApiFailureKind {
  if (error instanceof ApiRequestError) return error.kind;
  return "unavailable";
}
