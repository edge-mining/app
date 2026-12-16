/**
 * The message to show for a failed API call: the `detail` the backend sent
 * when it is a plain message, otherwise the given fallback.
 */
export function apiErrorMessage(error: unknown, fallback: string): string {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  return fallback;
}
