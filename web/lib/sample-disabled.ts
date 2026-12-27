export async function handleSampleRequest(
  _method: string,
  _path: string,
  _body?: unknown
): Promise<unknown> {
  throw new Error("Sample mode is disabled in this build.");
}
