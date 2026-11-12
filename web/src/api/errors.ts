/** An error body from the system, or a failure to reach it. The system's message is shown to people unchanged. */
export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
    public detail: Record<string, unknown> = {},
    public status = 0,
  ) {
    super(message);
  }
}

interface Result<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Await a generated-client call; return its data or throw an ApiError (never a stack trace for people to read). */
export async function call<T>(p: Promise<Result<T>>): Promise<T> {
  let r: Result<T>;
  try {
    r = await p;
  } catch {
    throw new ApiError("NETWORK", "We could not reach the system. Please try again in a moment.");
  }
  if (r.error !== undefined || !r.response.ok) {
    const body = (r.error ?? {}) as { error?: { code?: string; message?: string; detail?: Record<string, unknown> } };
    const e = body.error ?? {};
    throw new ApiError(
      e.code ?? "UNEXPECTED",
      e.message ?? "Something went wrong on our side.",
      e.detail ?? {},
      r.response.status,
    );
  }
  return r.data as T;
}
